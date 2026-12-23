import asyncio
import logging

from healthgps.pipelines import tasks
from healthgps.pipelines.app import app
from healthgps.pipelines.settings import pipelines_settings

logger = logging.getLogger(__name__)

FINISHED = {"succeeded", "failed", "cancelled", "aborted"}


QUEUE_TABLES_EXIST = "SELECT to_regclass('procrastinate_jobs') IS NOT NULL AS installed"


async def _ensure_queue_tables() -> None:
    """Create the job queue's own tables on first use.

    Procrastinate keeps these outside Alembic, and its setup script can only run once.
    Only the worker calls this: two processes running the script at the same time fail.
    """
    row = await app.connector.execute_query_one_async(QUEUE_TABLES_EXIST)
    if not row["installed"]:
        logger.info("Creating job queue tables")
        await app.schema_manager.apply_schema_async()


async def _wait_for_queue_tables(timeout: float = 60) -> bool:
    """Wait for the worker to have created the job queue's tables, which it does when it
    first starts on a new database. Returns False if they have not appeared in time."""
    elapsed = 0.0
    while elapsed < timeout:
        row = await app.connector.execute_query_one_async(QUEUE_TABLES_EXIST)
        if row["installed"]:
            return True
        await asyncio.sleep(1)
        elapsed += 1
    return False


async def run() -> None:
    """Run the worker: picks up triggered tasks and runs scheduled ones."""
    async with app.open_async():
        await _ensure_queue_tables()
        # Run the startup pipeline once per worker start.
        await tasks.startup.defer_async()
        logger.info(
            "Pipelines worker started, running up to %d jobs at once; startup task queued",
            pipelines_settings.worker_concurrency,
        )
        await app.run_worker_async(concurrency=pipelines_settings.worker_concurrency)


async def trigger(task_name: str, arguments: dict, wait: bool, timeout: float = 900) -> bool:
    """Queue a task for the worker. With wait=True, block until it finishes.

    Returns True if the job succeeded (or was queued, when not waiting).
    """
    task = tasks.TRIGGERABLE[task_name]
    async with app.open_async():
        if not await _wait_for_queue_tables():
            print("the job queue's tables do not exist yet; is the worker up?")
            return False
        job_id = await task.defer_async(**arguments)
        target = "".join(f" for {key} {value}" for key, value in arguments.items())
        print(f"queued {task_name} (job {job_id}){target}")
        if not wait:
            return True

        elapsed = 0.0
        while elapsed < timeout:
            row = await app.connector.execute_query_one_async(
                "SELECT status::text AS status FROM procrastinate_jobs WHERE id = %(id)s",
                id=job_id,
            )
            if row["status"] in FINISHED:
                print(f"{task_name} (job {job_id}) {row['status']}")
                return row["status"] == "succeeded"
            await asyncio.sleep(1)
            elapsed += 1
        print(f"{task_name} (job {job_id}) still running after {timeout:.0f}s; is the worker up?")
        return False
