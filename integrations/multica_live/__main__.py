"""Local R08 checks. No transcript ingestion, remote mode or installation."""

import argparse
import json
from pathlib import Path

from . import model, operator, recovery, renderer, turn
from .common import Row


def run() -> tuple[Row, int]:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("model", "turn", "recovery"):
        actions.add_parser(name)
    actions.add_parser("renderer").add_argument("--build", type=Path, required=True)
    for name in ("preflight", "smoke"):
        command = actions.add_parser(name, allow_abbrev=False)
        command.add_argument("--control", type=Path)
        if name == "smoke":
            command.add_argument("--isolated-local", action="store_true", required=True)
    args = parser.parse_args()
    try:
        if args.action == "renderer":
            return renderer.probe(args.build), 0
        if args.action == "model":
            return model.probe(), 0
        if args.action == "turn":
            return turn.probe(), 0
        if args.action == "recovery":
            return recovery.probe(), 0
        return operator.operate(args.control, args.action == "smoke")
    except (Exception, KeyboardInterrupt) as exc:
        # Never echo controller payloads, private paths, DB errors or model output.
        return dict(
            status="FAIL",
            layer=args.action,
            reason=type(exc).__name__,
            reconcile_before_retry=args.action == "smoke",
        ), 1


if __name__ == "__main__":
    result, code = run()
    print(json.dumps(result, sort_keys=True, indent=2))
    raise SystemExit(code)
