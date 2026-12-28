"""Fresh fault run with explicit ownership checks on both sides of shutdown."""

import os
import socket
import sys
import tempfile
from importlib import import_module
from pathlib import Path

import psutil

from .common import BASE, ROOT, Row, check, clean, r06_imports, same


def probe() -> Row:
    # Called from a dedicated CLI process only. Do not select any persistent DSN.
    sys.path.insert(0, str(ROOT / "scripts"))
    r06_imports()
    postgres = import_module("postgres")
    setattr(postgres, "PG", BASE / "pg16/bin")
    harness = import_module("harness")
    with tempfile.TemporaryDirectory(dir="/tmp") as name:
        folder = Path(name)
        parent = folder / "cluster"
        old_mask = os.umask(0o077)
        try:
            bridge = os.environ["TS_R06_BRIDGE"]
            os.environ.clear()
            os.environ.update(clean(folder))
            environment = postgres.start(parent)
            pid = int((parent / "data/postmaster.pid").read_text().splitlines()[0])
            pg = psutil.Process(pid)
            check(pg.is_running() and (parent / ".s.PGSQL.5432").is_socket())
            os.environ.update(environment | dict(TS_R06_BRIDGE=bridge))
            mock = harness.Controlled()
            with harness.gateway(mock) as (port, http, logs):
                with harness.grant(port, cap=0) as (scope, config):
                    endpoint = Path(scope.state).parent / "grant.sock"
                    check(endpoint.is_socket())
                    with harness.connected(scope, config) as child:
                        check(child.process.poll() is None)
                    check(child.process.returncode == 0)
                check(not endpoint.exists())
                harness.demo(mock, port, http, logs)
                results = harness.recovery(mock, port, http, logs)
                same(
                    results["ledger"],
                    dict(
                        orders=12,
                        attempts=12,
                        paid_receipts=9,
                        passed=2,
                        failed=1,
                        unverified=9,
                        simulated_nusd=None,
                        known_nusd=90_000_000,
                        held_nusd=30_000_000,
                    ),
                )
                check(
                    results["concurrent_duplicate"] == 202
                    and results["expired"] == "blocked"
                )
                for name in ("disconnect", "cancel", "timeout"):
                    same(
                        results[name],
                        dict(
                            delivery="metadata",
                            settlements=1,
                            status="succeeded",
                            verification="unverified",
                        ),
                    )
                check(results["lost"]["simulated_nusd"] is None)
            with socket.socket() as test:
                test.settimeout(1)
                check(test.connect_ex(("127.0.0.1", port)) != 0)
        finally:
            postgres.stop(parent)
            os.umask(old_mask)
        check(
            postgres.control(parent, "status", check=False) != 0 and not pg.is_running()
        )
        check(not (parent / ".s.PGSQL.5432").exists())
    check(not folder.exists())
    return dict(
        layer="offline_recovery",
        faults=results,
        child_exit=0,
        grant_socket_removed=True,
        listener_closed=True,
        postgres_stopped=True,
        postgres_socket_removed=True,
        cluster_removed=True,
    )
