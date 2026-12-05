import asyncio
import logging

from healthgps.pipelines import tasks
from healthgps.pipelines.app import app

logger = logging.getLogger(__name__)

FINISHED = {"succeeded", "failed", "cancelled", "aborted"}


async def _ensure_queue_tables() -> None:
    """Create the job queue's own tables on first use.

    Procrastinate keeps these outside Alembic, and its setup script can only run once.
    """
    row = await app.connector.execute_query_one_async(
        "SELECT to_regclass('procrastinate_jobs') IS NOT NULL AS installed"
    )
    if not row["installed"]:
        logger.info("Creating job queue tables")
        await app.schema_manager.apply_schema_async()


async def run() -> None:
    """Run the worker: picks up triggered tasks and runs scheduled ones."""
    async with app.open_async():
        await _ensure_queue_tables()
        # Run the startup pipeline once per worker start.
        await tasks.startup.defer_async()
        logger.info("Pipelines worker started; startup task queued")
        await app.run_worker_async()


async def trigger(task_name: str, arguments: dict, wait: bool, timeout: float = 900) -> bool:
    """Queue a task for the worker. With wait=True, block until it finishes.

    Returns True if the job succeeded (or was queued, when not waiting).
    """
    task = tasks.TRIGGERABLE[task_name]
    async with app.open_async():
        await _ensure_queue_tables()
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
