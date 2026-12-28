"""Explicit validation and final commands, never called during serving."""

import argparse
import json
from pathlib import Path

from .study import final, validate


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline R04 simulations only")
    parser.add_argument("phase", choices=("validation", "final"))
    parser.add_argument(
        "--output", type=Path, required=True, help="Fresh directory under runs/"
    )
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(Path("runs").resolve()) or output.exists():
        parser.error("Choose a new directory under runs/")
    action = validate if args.phase == "validation" else final
    print(json.dumps(action(output), indent=2))


if __name__ == "__main__":
    main()
