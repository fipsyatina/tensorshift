"""Command line entry point. Never echo untrusted arguments or provider errors."""

import argparse
import json
import os
import sys
import tomllib
from contextlib import closing
from importlib.metadata import version
from pathlib import Path
from typing import Never

OFFLINE = dict(
    host="127.0.0.1",
    port=8787,
    privacy="local_only",
    external=False,
    policy="fixed",
    backend="mock-b",
)


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        self.exit(2, "Invalid arguments. See tensorshift --help.\n")


def doctor(profile: Path | None) -> None:
    if profile:
        supplied = tomllib.loads(profile.read_text(encoding="utf-8"))
        if supplied != OFFLINE or any(
            type(v) is not type(OFFLINE[k]) for k, v in supplied.items()
        ):
            raise ValueError
    if not profile and os.getenv("TS_DATABASE_URL"):
        from tensorshift.services.workspace import Workspace

        config = Workspace.load()
        import socket

        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", config.port))
        with closing(config.ledger()) as ledger:
            if not ledger.ready():
                raise RuntimeError("Database is unavailable")
        print(
            f"OK PostgreSQL | {config.policy} {config.baseline} | local_only | 127.0.0.1:{config.port}"
        )
        return
    print("OK offline | fixed mock-b | local_only | 127.0.0.1:8787")


def main() -> int:
    parser = Parser(prog="tensorshift", allow_abbrev=False)
    parser.add_argument(
        "--version", action="version", version="%(prog)s " + version("tensorshift")
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("reconcile", help="Review the journal without releasing holds")
    commands.add_parser("demo", help="Ten temporary synthetic jobs")
    commands.add_parser(
        "doctor", help="Validate the offline configuration"
    ).add_argument("--profile", type=Path)
    commands.add_parser("serve", help="Run the loopback API")
    commands.add_parser("explain", help="Read protected request metadata").add_argument(
        "request_id"
    )
    bench = commands.add_parser("bench", help="Run the independent synthetic benchmark")
    bench.add_argument("--suite", choices=["mock", "predictive"], default="mock")
    bench.add_argument(
        "--validation", action="store_true", help="Use only calibration and validation"
    )
    bench.add_argument(
        "--output", type=Path, help="Directory for synthetic observations"
    )
    replay_cmd = commands.add_parser(
        "replay", help="Reconstruct synthetic decisions offline"
    )
    replay_cmd.add_argument(
        "--output",
        type=Path,
        default=Path("runs/mock-v1"),
        help="Directory written by bench",
    )
    args = parser.parse_args()
    try:
        if args.command == "doctor":
            doctor(args.profile)
        elif args.command == "reconcile":
            from tensorshift.services.workspace import Workspace

            with closing(Workspace.load().ledger()) as ledger:
                print(json.dumps(ledger.reconcile(), default=str))
        elif args.command == "serve":
            from tensorshift.api.client import serve

            serve()
        elif args.command == "explain":
            from tensorshift.api.client import explain

            explain(args.request_id)
        elif args.command == "bench":
            if args.suite == "predictive":
                if args.validation:
                    parser.error("Use a separate protocol for this study")
                from tensorshift.evaluation.predictive import run as predictive

                print(
                    json.dumps(
                        predictive(args.output or Path("runs/predictive-v1")),
                        indent=2,
                        allow_nan=False,
                    )
                )
                return 0
            from tensorshift.evaluation.bench import run

            output = args.output or Path(
                "runs/validation" if args.validation else "runs/mock-v1"
            )
            print(
                json.dumps(
                    run(output, validation=args.validation), indent=2, allow_nan=False
                )
            )
        elif args.command == "replay":
            from tensorshift.evaluation.replay import replay

            print(json.dumps(replay(args.output), indent=2, allow_nan=False))
        elif args.command == "demo":
            from tensorshift.evaluation.demo import demo

            for row in demo():
                print(json.dumps(row))
        return 0
    except Exception:
        print(
            "Operation failed. Check the local configuration and prerequisites.",
            file=sys.stderr,
        )
        return 1
