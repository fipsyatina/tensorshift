"""Execute a single phase, never auto-promote a development selection."""

import argparse
from pathlib import Path

from .overhead import benchmark
from .study import final, inventory, recheck, validate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    for name in ("validate", "final", "reproduce", "audit", "overhead"):
        commands.add_parser(name).add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    match args.command:
        case "check":
            inventory()
        case "validate":
            validate(args.output)
        case "audit":
            recheck(args.output)
        case "overhead":
            benchmark(args.output)
        case _:
            final(args.output, reproduce=args.command == "reproduce")
    print(f"R07 {args.command} complete")


if __name__ == "__main__":
    main()
