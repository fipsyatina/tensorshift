"""Write six public fixtures in a fresh test database, then reconcile reader CSV."""

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.evaluation import verify
from tensorshift.forecasting.demo import demonstration
from tensorshift.services.dispatcher import dispatch
from tensorshift.services.workspace import Workspace

SCENARIOS = ("matched", "missed", "diverted", "false_alarm")
HEADERS = (
    "created_at",
    "request_id",
    "status",
    "strategy",
    "policy_version",
    "price_version",
    "stratum",
    "outcome",
    "elapsed_ms",
    "attempts",
    "mock_nusd",
    "held_nusd",
    "unknowns",
)
BASE = (
    "requests",
    "attempts",
    "budgets",
    "settlements",
    "forecasts",
    "forecast_decisions",
    "forecast_outcomes",
    "hardware_leases",
)
WINDOW = (
    " WHERE created_at>=to_timestamp(%s/1000.0) AND created_at<to_timestamp(%s/1000.0)"
)


def _reader_only(db):
    if db.execute("SELECT current_user").fetchone() != ("ts_reader",):
        raise ValueError("Unexpected reader")
    for relation in (*BASE, "study_totals", "collector_health", "alembic_version"):
        if db.execute(
            "SELECT has_any_column_privilege(current_user,%s,'SELECT,INSERT,UPDATE') "
            "OR has_table_privilege(current_user,%s,'DELETE,TRUNCATE')",
            (relation, relation),
        ).fetchone()[0]:
            raise RuntimeError("Base table exposed")
        try:
            with db.transaction():
                db.execute(
                    sql.SQL("SELECT * FROM {} LIMIT 0").format(sql.Identifier(relation))
                )
        except psycopg.errors.InsufficientPrivilege:
            continue
        raise RuntimeError("Base table exposed")
    for view in ("ops_jobs", "ops_forecasts", "ops_routes", "ops_study", "ops_source"):
        writable = db.execute(
            "SELECT has_any_column_privilege(current_user,%s,'INSERT,UPDATE') "
            "OR has_table_privilege(current_user,%s,'DELETE')",
            (view, view),
        ).fetchone()[0]
        if writable:
            raise RuntimeError("Writable dashboard")
        db.execute(sql.SQL("SELECT * FROM {} LIMIT 0").format(sql.Identifier(view)))


def _special(ledger, scenario):
    claim = ledger.claim(
        str(uuid4()),
        {"synthetic_fixture": scenario},
        snapshot={"stratum": "single", "experiment": "clock-v1"},
    )
    request = Request(
        "Order TS-101 contains one notebook. Total USD 12.50.",
        request_id=claim.request_id,
    )
    model = Mock("mock-b", "lost" if scenario == "unknown" else "wrong_total")
    result = dispatch(request, (model,), ledger=ledger, fallback=False)
    if not claim.owner or model.calls != 1:
        raise RuntimeError("Fixture admission failed")
    if scenario == "unknown":
        if result.cost_nusd is not None or result.status != "outcome_unknown":
            raise RuntimeError("Missing open hold")
    else:
        expected = {"order_id": "TS-101", "currency": "USD", "total_cents": 1250}
        if not result.content or verify(result.content, expected) is not False:
            raise RuntimeError("Expected wrong total")
        ledger.verify(
            result.request_id,
            result.attempts[0].attempt_id,
            "orders-v1",
            "exact-v1",
            "fail",
        )
    return claim.request_id


def _summarize(path):
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f, strict=True)
        if tuple(reader.fieldnames or ()) != HEADERS:
            raise ValueError("Unexpected CSV header")
        rows = list(reader)
    if not rows or any(None in row or None in row.values() for row in rows):
        raise ValueError("Broken CSV")
    times = sorted(int(r["elapsed_ms"]) for r in rows)
    return {
        "jobs": len(rows),
        "attempts": sum(int(r["attempts"]) for r in rows),
        "verified": sum(r["outcome"] == "pass" for r in rows),
        "labeled": sum(bool(r["outcome"]) for r in rows),
        "unknowns": sum(int(r["unknowns"]) for r in rows),
        "held_nusd": sum(int(r["held_nusd"]) for r in rows),
        "mock_nusd": sum(int(r["mock_nusd"]) for r in rows),
        "p95_ms": times[(19 * len(times) - 1) // 20],
    }


def seed(output):
    dsn = os.environ["TS_TEST_DATABASE_URL"]
    cfg = Workspace.load()
    if not dsn or dsn != cfg.dsn:
        raise ValueError("Requires disposable test scope")
    reader_dsn = os.environ["TS_READER_URL"]
    app, reader = conninfo_to_dict(dsn), conninfo_to_dict(reader_dsn)
    if (
        app.get("user") != "ts_app"
        or reader.get("user") != "ts_reader"
        or not str(app.get("host", "")).startswith("/")
        or any(k in reader for k in ("service", "hostaddr"))
        or any(app.get(k) != reader.get(k) for k in ("host", "port", "dbname"))
    ):
        raise ValueError("Requires test roles on the same local socket")
    with (
        psycopg.connect(dsn) as source,
        psycopg.connect(reader_dsn) as db,
    ):
        if any(
            source.execute(
                sql.SQL("SELECT 1 FROM {} LIMIT 1").format(sql.Identifier(name))
            ).fetchone()
            for name in BASE
        ):
            raise ValueError("Expected an empty ledger")
        _reader_only(db)
        db.commit()
        ledger = cfg.ledger()
        try:
            ids = {scenario: demonstration(ledger, scenario) for scenario in SCENARIOS}
            ids.update({name: _special(ledger, name) for name in ("unknown", "wrong")})
            report = ledger.reconcile()
            if not report["balanced"]:
                raise RuntimeError("Receipts diverged")
            spent = sum(d["spent_nusd"] for d in report["days"])
            held = sum(d["held_nusd"] for d in report["days"])
        finally:
            ledger.close()
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        db.execute("SET LOCAL TIME ZONE 'UTC'")
        window = db.execute("""
           SELECT floor(extract(epoch FROM min(created_at))*1000)::bigint-60000,
                  ceil(extract(epoch FROM max(created_at))*1000)::bigint+1
           FROM ops_jobs
        """).fetchone()
        rows = db.execute(
            "SELECT "
            + ",".join(HEADERS)
            + " FROM ops_jobs"
            + WINDOW
            + " ORDER BY created_at, request_id",
            window,
        ).fetchall()
        if len(rows) != 6 or {"req_" + str(r[1]) for r in rows} != set(ids.values()):
            raise RuntimeError("Wrong demonstration window")
        totals = db.execute(
            """
            SELECT count(*),sum(attempts),count(*) FILTER(WHERE outcome='pass'),
                   count(outcome),sum(unknowns),sum(held_nusd),sum(mock_nusd),
                   percentile_disc(.95) WITHIN GROUP (ORDER BY elapsed_ms)
            FROM ops_jobs
        """
            + WINDOW,
            window,
        ).fetchone()
        if db.execute("SELECT count(*) FROM ops_forecasts").fetchone() != (4,):
            raise RuntimeError("Missing forecast rows")
        for scenario, expected in {
            "unknown": ("unknown", None, None),
            "wrong": ("resolved", 10_000_000, "fail"),
        }.items():
            route = db.execute(
                "SELECT state,cost_nusd,outcome FROM ops_routes WHERE request_id=%s",
                (ids[scenario].removeprefix("req_"),),
            ).fetchall()
            if route != [expected]:
                raise RuntimeError("Attempt projection diverged")
    output.mkdir(parents=True, exist_ok=True)
    jobs = output / "jobs.csv"
    with jobs.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n", strict=True)
        writer.writerow(HEADERS)
        writer.writerows(rows)
    summary = _summarize(jobs)
    if (
        tuple(summary.values()) != totals
        or totals[:-1] != (6, 6, 4, 5, 1, 10_000_000, 50_000_000)
        or (spent, held) != (summary["mock_nusd"], summary["held_nusd"])
    ):
        raise RuntimeError("CSV, journal and dashboard totals diverged")
    summary.update(
        from_ms=window[0], to_ms=window[1], request_ids=ids, reader_restricted=True
    )
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path("reports/operations/ledger")
    )
    args = parser.parse_args()
    try:
        print(json.dumps(seed(args.output)))
    except Exception as exc:
        print(json.dumps({"error": type(exc).__name__}), file=sys.stderr)
        sys.exit(1)
