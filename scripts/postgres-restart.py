"""Stop PostgreSQL across three durable states in a temporary private HOME."""

import os
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from postgres import PG

from tensorshift.storage import Ledger


def main():
    with tempfile.TemporaryDirectory(prefix="ts", dir="/tmp") as home:
        env = {**os.environ, "TS_PGBIN": str(PG), "HOME": home}

        def service(action):
            return subprocess.check_output(
                [sys.executable, "scripts/postgres.py", action], env=env, text=True
            ).strip()

        def open_ledger():
            service("start")
            file = Path(service("env"))
            assert file.stat().st_mode & 0o077 == 0
            values = dict(
                shlex.split(line)[1].split("=", 1)
                for line in file.read_text().splitlines()
            )
            return Ledger(
                values["TS_DATABASE_URL"], values["TS_HMAC_SECRET"].encode(), 30_000_000
            )

        try:
            ledger = open_ledger()
            try:
                work = []
                for phase in ("reserved", "dispatching", "ack_lost"):
                    rid = ledger.claim(phase, {}).request_id
                    aid = ledger.reserve(rid, "mock-b", "mock-b-v1", 10_000_000)
                    if phase != "reserved":
                        assert ledger.dispatch(rid, aid)
                    if phase == "ack_lost":
                        ledger.settle(
                            rid,
                            aid,
                            10_000_000,
                            reason="succeeded",
                            schema_ok=True,
                            elapsed_ms=50,
                            delivered=True,
                        )
                    work.append((phase, rid, aid))
            finally:
                ledger.close()
            service("stop")
            time.sleep(10)
            ledger = open_ledger()
            try:
                assert ledger.recover() == 2
                for (phase, rid, aid), state, cost in zip(
                    work,
                    ("deadline", "outcome_unknown", "succeeded"),
                    (0, None, 10_000_000),
                    strict=True,
                ):
                    duplicate = ledger.claim(phase, {})
                    assert (
                        not duplicate.owner
                        and duplicate.request_id == rid
                        and duplicate.status == state
                    )
                    assert not ledger.dispatch(rid, aid)
                    assert ledger.explain(rid)["cost_nusd"] == cost
                report = ledger.reconcile()
                assert report["balanced"]
                assert sum(day["held_nusd"] for day in report["days"]) == 10_000_000
                assert sum(day["spent_nusd"] for day in report["days"]) == 10_000_000
                print(
                    "Restart passed. Three duplicate keys, no new send, one unresolved hold."
                )
            finally:
                ledger.close()
        finally:
            service("stop")


if __name__ == "__main__":
    main()
