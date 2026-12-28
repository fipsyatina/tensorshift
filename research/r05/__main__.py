"""The final and reproduction commands have no variable model or sample options."""

import argparse
import json
from importlib import import_module
from pathlib import Path

from .study import STUDIES, digest, final, frozen, read, validate, verify


def main() -> None:
    parser = argparse.ArgumentParser(description="Frozen R05 simulations only")
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("validate", "final", "audit", "reproduce"):
        command = commands.add_parser(name)
        if name != "reproduce":
            command.add_argument("study", choices=STUDIES)
        command.add_argument(
            "--output", type=Path, required=True, help="Directory under runs/"
        )
    args = parser.parse_args()
    base = args.output.resolve()
    runs = Path("runs").resolve()
    if (
        not base.is_relative_to(runs)
        or base == runs
        or (base.exists() and args.action != "audit")
    ):
        parser.error("Choose a fresh path under runs/ (audit requires an existing run)")
    for study in STUDIES if args.action == "reproduce" else (args.study,):
        output = base / study if args.action == "reproduce" else base
        if args.action == "validate":
            validate(study, output)
            print(study, "validation freeze", digest(output / "freeze.json"))
            continue
        if args.action == "audit":
            module = import_module(f"research.r05.{study}")
            frozen(study, module.config())
            verify(study, output, reproduce=True)
            if module.audit(output) != read(output / "audit.json"):
                raise ValueError("Independent audit mismatch")
        else:
            final(study, output, reproduce=args.action == "reproduce")
        print(json.dumps(read(output / "export.json"), indent=2))


if __name__ == "__main__":
    main()
