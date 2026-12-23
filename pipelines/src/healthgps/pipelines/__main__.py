"""Command line entry point: `python -m healthgps.pipelines <command>`.

worker                          run the worker
trigger <task> [--layer NAME] [--source ID] [--year YEAR]
                                queue a task for the worker and wait for it
"""

import argparse
import asyncio
import logging
import sys

from healthgps.pipelines import tasks, worker


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    parser = argparse.ArgumentParser(prog="healthgps.pipelines")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("worker", help="Run the background worker")

    trigger = commands.add_parser("trigger", help="Queue a task for the worker")
    trigger.add_argument("task", choices=sorted(tasks.TRIGGERABLE))
    trigger.add_argument("--layer", help="Layer name (default: all layers)")
    trigger.add_argument(
        "--source", type=int, help="Source id, from the managed_layer_sources table"
    )
    trigger.add_argument("--year", type=int, help="TIGER/Line year, e.g. 2026")
    trigger.add_argument("--no-wait", action="store_true", help="Return without waiting")

    args = parser.parse_args()
    if args.command == "trigger" and args.task in tasks.NEED_A_LAYER and not args.layer:
        parser.error(f"{args.task} needs --layer NAME")
    if args.command == "trigger" and args.task in tasks.NEED_A_SOURCE and not args.source:
        parser.error(f"{args.task} needs --source ID")
    if args.command == "trigger" and args.task in tasks.NEED_A_YEAR and not args.year:
        parser.error(f"{args.task} needs --year YEAR")
    if args.command == "worker":
        asyncio.run(worker.run())
    elif args.command == "trigger":
        logging.getLogger().setLevel(logging.WARNING)
        if args.task in tasks.NEED_A_SOURCE:
            arguments = {"source": args.source}
        elif args.task in tasks.NEED_A_YEAR:
            arguments = {"year": args.year}
        elif args.task == "startup":
            arguments = {}
        else:
            arguments = {"layer": args.layer or None}
        ok = asyncio.run(worker.trigger(args.task, arguments, wait=not args.no_wait))
        if not ok:
            sys.exit("Task did not succeed. See the worker's log: make logs s=pipelines")


if __name__ == "__main__":
    main()
