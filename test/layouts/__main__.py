"""Print the development seeds for one task or suite, without starting Isaac Sim."""

import argparse
import json

from tasks.registry import SUITES, list_tasks
from test.layouts.bank import DEVELOPMENT_ROUNDS, development_layouts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", help=f"Task ID or suite ({', '.join(SUITES)})")
    parser.add_argument("--seed", type=int, default=0, help="Development experiment seed")
    size = parser.add_mutually_exclusive_group()
    size.add_argument("--rounds", type=int, default=DEVELOPMENT_ROUNDS)
    size.add_argument("--all-layouts", action="store_true", help="Include every layout in the bank")
    args = parser.parse_args()
    names = list_tasks(args.task) if args.task in SUITES else [args.task]
    rounds = None if args.all_layouts else args.rounds
    try:
        plan = {name: development_layouts(name, args.seed, rounds) for name in names}
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(plan, indent=2))


if __name__ == "__main__":
    main()
