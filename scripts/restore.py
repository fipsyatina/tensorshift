"""Rehearse recovery on two disposable, Unix-socket-only PostgreSQL clusters."""

import hashlib
import json
import os
import runpy
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import cryptography
import psycopg
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet, InvalidToken
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from tensorshift.adapters.mock import Mock
from tensorshift.api import create_app
from tensorshift.domain import Request
from tensorshift.forecasting.demo import demonstration
from tensorshift.forecasting.pins import Pin, pin, preview, read, rollback
from tensorshift.routing.hybrid import decide, example
from tensorshift.services.dispatcher import dispatch
from tensorshift.services.workspace import Workspace
from tensorshift.storage import LedgerError

UNIT = 10_000_000
ROOT = Path(__file__).resolve().parents[1]
PG = runpy.run_path(str(ROOT / "scripts/postgres.py"))
SEED = runpy.run_path(str(ROOT / "scripts/dashboard-seed.py"))
HEAD = "0004_dashboard"


class DrillError(RuntimeError):
    """Only explicit, non-sensitive check names are safe for the console."""


def check(ok, step):
    if not ok:
        raise DrillError(step)


def unix_only(name, args):
    if name == "socket.connect" and args[0].family != socket.AF_UNIX:
        raise PermissionError("Network disabled in restore drill")


def isolated_source():
    check(os.getenv("TS_TEST_DATABASE_URL"), "Expected scripts/postgres.py run")
    app = Workspace.load()
    params = conninfo_to_dict(app.dsn)
    owner = os.environ["TS_MIGRATION_URL"]
    migration = conninfo_to_dict(owner)
    folder = Path(params["host"])
    check(
        app.dsn == os.environ.get("TS_TEST_DATABASE_URL")
        and params["user"] == "ts_app"
        and params["dbname"] == "tensorshift"
        and folder.parent == Path("/tmp")
        and folder.name.startswith("tspg-")
        and not folder.is_symlink()
        and folder.stat().st_mode & 0o077 == 0
        and migration["user"] == "ts_owner"
        and all(migration[k] == params[k] for k in ("dbname", "host", "port"))
        and "hostaddr" not in migration
        and "service" not in migration,
        "Expected scripts/postgres.py run",
    )
    with psycopg.connect(owner) as db:
        check(db.execute("SHOW listen_addresses").fetchone() == ("",), "Socket only")
        check(
            db.execute("SELECT version_num FROM alembic_version").fetchone() == (HEAD,),
            "Revision",
        )
        for relation in SEED["BASE"]:
            check(
                not db.execute(
                    sql.SQL("SELECT 1 FROM {} LIMIT 1").format(sql.Identifier(relation))
                ).fetchone(),
                "Source is occupied",
            )
    return app, owner


def pg_tool(folder, dsn, tool, *options, data=None):
    """Use a short-lived private password file outside the project. Suppress utility logs."""
    p = conninfo_to_dict(dsn)
    with tempfile.NamedTemporaryFile(dir=folder, mode="w") as password:
        password.write("*:*:*:ts_owner:" + p["password"] + "\n")
        password.flush()
        result = subprocess.run(
            [PG["PG"] / tool, "--no-password", *options],
            env={
                "PGHOST": p["host"],
                "PGPORT": p["port"],
                "PGDATABASE": p["dbname"],
                "PGUSER": p["user"],
                "PGPASSFILE": password.name,
            },
            input=data,
            capture_output=True,
            timeout=30,
        )
    check(result.returncode == 0, tool)
    return result.stdout


def image(db):
    """Keep row images in memory only. Compare exact records, keys and constraint definitions."""
    rows = {
        table: db.execute(
            sql.SQL("SELECT to_jsonb(r) FROM {} r ORDER BY 1").format(
                sql.Identifier(table)
            )
        ).fetchall()
        for table in SEED["BASE"]
    }
    constraints = db.execute("""
        SELECT conrelid::regclass::text,conname,pg_get_constraintdef(oid),convalidated
          FROM pg_constraint WHERE connamespace='public'::regnamespace ORDER BY 1,2
    """).fetchall()
    indexes = db.execute("""
        SELECT indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY indexdef
    """).fetchall()
    check(constraints and indexes and all(r[3] for r in constraints), "Invalid schema")
    return rows, constraints, indexes


def synthetic(ledger, key, lost):
    claim = ledger.claim(key, {}, task="chat")
    backend = Mock("mock-b", "lost" if lost else "valid")
    outcome = dispatch(
        Request("Test", task="chat", request_id=claim.request_id),
        (backend,),
        ledger=ledger,
        fallback=False,
    )
    check(claim.owner and backend.calls == 1, "Source fixture")
    check(outcome.cost_nusd == (None if lost else UNIT), "Fixture charge")
    return claim.request_id


def backup(folder, owner, cipher, filename, inject=None):
    path = folder / filename
    with psycopg.connect(owner) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        snapshot, at = db.execute("SELECT pg_export_snapshot(),now()").fetchone()
        expected = image(db)
        if inject:
            inject()
        raw = pg_tool(
            folder, owner, "pg_dump", "--format=custom", "--snapshot=" + snapshot
        )
    check(raw.startswith(b"PGDMP"), "Custom format")
    with path.open("xb") as f:
        f.write(cipher.encrypt(raw))
        f.flush()
        os.fsync(f.fileno())
    try:
        cipher.decrypt(path.read_bytes()[:100])
    except InvalidToken:
        return path, at, expected
    raise DrillError("Truncated archive accepted")


def fresh_target(env, source, name):
    """This connection belongs exclusively to a newly initialized second cluster."""
    with psycopg.connect(env["TS_ADMIN_URL"], autocommit=True) as db:
        check(
            db.execute("SHOW listen_addresses").fetchone() == ("",), "Network listener"
        )
        ident = sql.Identifier(name)
        db.execute(
            sql.SQL("CREATE DATABASE {} OWNER ts_owner TEMPLATE template0").format(
                ident
            )
        )
        db.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(ident))
        db.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO ts_app,ts_reader").format(ident)
        )

    def url(key):
        return make_conninfo(env[key], dbname=name)

    # Recreate every credential except the independent duplicate-detection secret.
    cfg = replace(
        source,
        dsn=url("TS_DATABASE_URL"),
        client=env["TS_CLIENT_TOKEN"],
        verifier=env["TS_VERIFIER_TOKEN"],
    )
    owner, reader = url("TS_MIGRATION_URL"), url("TS_READER_URL")
    with psycopg.connect(owner) as db:
        check(db.info.dbname == name and db.info.user == "ts_owner", "Target mismatch")
        check(
            not db.execute(
                "SELECT 1 FROM pg_tables WHERE schemaname='public'"
            ).fetchone(),
            "Target already initialized",
        )
    return cfg, owner, reader


def verify(cfg, owner, reader, expected):
    with psycopg.connect(owner) as db:
        check(image(db) == expected, "Restore changed data, constraints or indexes")
        check(
            db.execute("SELECT version_num FROM alembic_version").fetchone() == (HEAD,),
            "Restore revision",
        )
        try:
            with db.transaction():
                db.execute("UPDATE budgets SET held_nusd=-1")
        except psycopg.errors.CheckViolation:
            pass
        else:
            raise DrillError("Negative hold accepted")
    with psycopg.connect(reader) as db:
        SEED["_reader_only"](db)
    with psycopg.connect(cfg.dsn) as db:
        check(
            db.execute(
                "SELECT NOT has_table_privilege(current_user,'settlements','DELETE') "
                "AND NOT has_any_column_privilege(current_user,'settlements','UPDATE')"
            ).fetchone()
            == (True,),
            "Mutable application receipts",
        )


def reconcile(cfg):
    with closing(cfg.ledger()) as ledger:
        report = ledger.reconcile()
        check(ledger.ready() and report["balanced"], "Unbalanced restore")
    with psycopg.connect(cfg.dsn) as db:
        jobs, attempts, receipts = db.execute(
            "SELECT (SELECT count(*) FROM requests),(SELECT count(*) FROM attempts),"
            "(SELECT count(*) FROM settlements)"
        ).fetchone()
    return dict(
        jobs=jobs,
        attempts=attempts,
        receipts=receipts,
        **{
            key: sum(day[key] for day in report["days"])
            for key in (
                "spent_nusd",
                "receipts_nusd",
                "held_nusd",
                "open_nusd",
                "unknown",
            )
        },
    )


def recover(folder, env, source, name, cipher, archive):
    path, at, expected = archive
    cfg, owner, reader = fresh_target(env, source, name)
    start = time.monotonic()
    pg_tool(
        folder,
        owner,
        "pg_restore",
        "--exit-on-error",
        "--single-transaction",
        "--no-owner",
        "--dbname=" + name,
        data=cipher.decrypt(path.read_bytes()),
    )
    elapsed = time.monotonic() - start
    with psycopg.connect(owner) as db:
        age = db.execute("SELECT clock_timestamp()-%s", (at,)).fetchone()[0]
    verify(cfg, owner, reader, expected)
    return (
        cfg,
        owner,
        reader,
        {
            "snapshot_utc": at.isoformat(),
            "archive_bytes": path.stat().st_size,
            "restore_ms": round(elapsed * 1000, 3),
            "snapshot_age_ms": round(age.total_seconds() * 1000, 3),
            "constraints": len(expected[1]),
            "indexes": len(expected[2]),
            **reconcile(cfg),
        },
    )


def lookup(cfg, request_id, expected, duplicate):
    with TestClient(create_app(cfg, adapters=())) as api:
        url = "/v1/requests/" + request_id
        check(api.get(url).status_code == 401, "Unprotected forecast")
        content = api.get(url, headers={"Authorization": "Bearer " + cfg.client}).json()
        check(content == expected, "Protected request changed")
        (entry,) = content["forecasts"]
        check(
            entry["observation"]["status"] == "mature"
            and entry["forecast"]["forecast_id"] == entry["observation"]["forecast_id"]
            and entry["decision"]["attempt_id"] == content["attempts"][0]["attempt_id"],
            "Broken forecast link",
        )
    with closing(cfg.ledger()) as ledger:
        attempt = expected["attempts"][0]
        check(
            not ledger.dispatch(request_id, attempt["attempt_id"])
            and not ledger.settle(
                request_id,
                attempt["attempt_id"],
                attempt["cost_nusd"],
                reason=attempt["receipt"]["resolution"],
                source=attempt["receipt"]["source"],
                elapsed_ms=attempt["elapsed_ms"],
                schema_ok=attempt["schema_ok"],
                delivered=True,
            ),
            "Completed attempt reopened",
        )
        for key, rid in duplicate.items():
            previous = ledger.claim(key, {}, task="chat")
            check(
                previous.request_id == rid and not previous.owner,
                "Duplicate was admitted",
            )
            try:
                ledger.claim(key, {"different": True}, task="chat")
            except LedgerError as exc:
                check(exc.code == "conflict", "Wrong duplicate status")
            else:
                raise DrillError("Payload conflict accepted")


def migration(cfg, owner, reader, expected):
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["dsn"] = owner
    command.downgrade(config, "0003_forecast")
    with psycopg.connect(owner) as db, closing(cfg.ledger()) as ledger:
        check(
            db.execute("SELECT version_num FROM alembic_version").fetchone()
            == ("0003_forecast",)
            and not ledger.ready(),
            "Revision mismatch accepted",
        )
        check(image(db)[0] == expected[0], "Core data lost on downgrade")
    command.upgrade(config, HEAD)
    verify(cfg, owner, reader, expected)


def race(cfg):
    with psycopg.connect(cfg.dsn) as db:
        used = db.execute(
            "SELECT coalesce(sum(spent_nusd + held_nusd),0) FROM budgets WHERE budget_day=current_date"
        ).fetchone()[0]
    constrained = replace(cfg, daily_cap=int(used) + UNIT)
    gate = Barrier(2, timeout=5)

    def contender(_):
        with closing(constrained.ledger()) as ledger:
            rid = ledger.claim(str(uuid4()), {}, task="chat").request_id
            backend = Mock("mock-b")
            gate.wait()
            result = dispatch(
                Request("Test", task="chat", request_id=rid),
                (backend,),
                ledger=ledger,
                fallback=False,
            )
            return result.status, backend.calls

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = sorted(pool.map(contender, range(2), timeout=12))
    check(result == [("budget", 0), ("succeeded", 1)], "Last credit race")
    return reconcile(cfg)


def rollback_pins(folder):
    results = {}
    candidate = Pin("predictive", "trend-v1")
    check(preview(candidate)["allowed"] == "gpu", "Expected experimental redirect")
    for label, base in {
        "policy": Pin("reactive", "trend-v1"),
        "estimator": Pin("predictive", "persistence-v1"),
        "both": Pin("reactive", "persistence-v1"),
    }.items():
        path, copy = folder / label, folder / (label + ".copy")
        pin(path, base)
        pin(path, candidate)
        copy.write_bytes(path.read_bytes())
        restored = rollback(copy)
        check(
            restored == read(copy) == base and read(path) == candidate, "Pin rollback"
        )
        decision = preview(restored)
        check(
            decision["private"] == decision["stale"] == decision["allowed"] == "mac"
            and decision["no_credit"] is None,
            "Rollback changed permissions",
        )
        targets, samples, forecast, calibration = example()
        samples.pop("mac")
        denial = decide(
            restored.policy,
            targets,
            samples,
            None,
            now=forecast.issued_at,
            privacy="local_only",
            budget_nusd=20_000_000,
            stratum="single",
            calibration=calibration,
        )
        check(denial.target_id is None, "Sensor loss enabled an external route")
        results[label] = dict(
            policy=base.policy,
            estimator=base.estimator,
            missing_local_sensor=denial.reason,
            **decision,
        )
    return results


def drill(folder, cluster):
    source, owner = isolated_source()
    cipher = Fernet(Fernet.generate_key())
    with closing(source.ledger()) as ledger:
        rid = demonstration(ledger, "missed")
        expected = ledger.explain(rid)
        keys = {"before": synthetic(ledger, "before", True)}

        def later():
            keys["later"] = synthetic(ledger, "later", False)
            keys["missing"] = synthetic(ledger, "missing", True)

        first = backup(folder, owner, cipher, "snapshot.fernet", inject=later)
    with psycopg.connect(owner) as db:
        cutoff = db.execute("SELECT max(finished_at) FROM requests").fetchone()[0]
        version = db.execute("SHOW server_version").fetchone()[0]
    frozen = reconcile(source)
    t0 = time.monotonic()
    env = PG["start"](cluster)
    startup = round(1000 * (time.monotonic() - t0), 3)
    check(
        conninfo_to_dict(owner)["host"]
        != conninfo_to_dict(env["TS_MIGRATION_URL"])["host"],
        "Source and copy share a cluster",
    )
    cfg, migration_url, reader, initial = recover(
        folder, env, source, "restore_first", cipher, first
    )
    lookup(cfg, rid, expected, {"before": keys["before"]})
    migration(cfg, migration_url, reader, first[2])
    lookup(cfg, rid, expected, {"before": keys["before"]})
    verify(cfg, migration_url, reader, first[2])
    gap = {k: frozen[k] - initial[k] for k in frozen}
    check(
        gap["attempts"] == gap["jobs"] == 2
        and gap["unknown"] == gap["receipts"] == 1
        and gap["spent_nusd"] == gap["held_nusd"] == UNIT,
        "Snapshot not isolated",
    )

    # The original is still available and now quiescent. Never replay requests.
    latest = backup(folder, owner, cipher, "quiescent.fernet")
    refreshed, migration_url, reader, final = recover(
        folder, env, source, "restore_final", cipher, latest
    )
    check(
        all(final[k] == v for k, v in frozen.items()), "Post-snapshot activity absent"
    )
    lookup(refreshed, rid, expected, keys)
    pins = rollback_pins(folder)
    verify(refreshed, migration_url, reader, latest[2])
    after = race(refreshed)
    check(
        after["jobs"] == frozen["jobs"] + 2
        and after["receipts"] == frozen["receipts"] + 1
        and after["attempts"] == frozen["attempts"] + 1
        and after["spent_nusd"] == frozen["spent_nusd"] + UNIT
        and after["held_nusd"] == frozen["held_nusd"],
        "Race accounting",
    )
    check(reconcile(source) == frozen, "Source mutated")
    return {
        "scope": "disposable synthetic fixtures, no provider access",
        "drill_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "postgres": version,
        "cryptography": cryptography.__version__,
        "cluster_start_ms": startup,
        "encryption": "Fernet",
        "truncated_archive": "rejected",
        "snapshot": initial,
        "gap": {
            **gap,
            "to_last_finish_ms": round((cutoff - first[1]).total_seconds() * 1000, 3),
        },
        "quiescent_source": frozen,
        "fresh_full_restore": final,
        "post_refresh_gap_jobs": 0,
        "migration_copy": [HEAD, "0003_forecast", HEAD],
        "reader_base_tables": "denied",
        "negative_hold": "rejected",
        "mature_forecast_link": "unchanged",
        "anonymous_lookup": 401,
        "duplicate_keys": len(keys),
        "conflicting_payloads_rejected": len(keys),
        "recovery_dispatches": 0,
        "repeated_receipt": "ignored",
        "offline_rollback": pins,
        "last_credit": {"contenders": 2, "mock_calls": 1, "denied": 1, **after},
    }


def main():
    sys.addaudithook(unix_only)
    os.environ.pop("TS_OTLP_PORT", None)
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="tsdr-", dir="/tmp") as workdir:
        folder = Path(workdir)
        cluster = folder / "target"
        try:
            result = drill(folder, cluster)
        finally:
            PG["stop"](cluster)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except DrillError as exc:
        sys.exit(f"Restore drill failed ({exc})")
    except Exception as exc:
        # Never echo driver errors, connection strings or provider response bodies.
        line = exc.__traceback__
        while line.tb_next and line.tb_next.tb_frame.f_code.co_filename == __file__:
            line = line.tb_next
        sys.exit(f"Restore drill failed at {line.tb_lineno} ({type(exc).__name__})")
