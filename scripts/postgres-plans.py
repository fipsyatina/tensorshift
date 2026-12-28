"""Measure the synthetic journal in an empty disposable database only."""

import json
import os
from collections import defaultdict
from datetime import UTC, datetime
from math import ceil
from time import perf_counter_ns

import psycopg

from tensorshift.storage import Ledger


def summary(node):
    # Avoid recording constants, fingerprints, identifiers or query text.
    return {
        "operator": node["Node Type"],
        "index": node.get("Index Name"),
        "rows": node["Actual Rows"],
        "buffer_hits": node["Shared Hit Blocks"],
        "children": [summary(child) for child in node.get("Plans", [])],
    }


def main():
    timings = defaultdict(list)

    def measured(operation, *args, **kwargs):
        start = perf_counter_ns()
        result = operation(*args, **kwargs)
        timings[operation.__name__].append((perf_counter_ns() - start) / 1_000_000)
        return result

    ledger = Ledger(
        os.environ["TS_TEST_DATABASE_URL"],
        os.environ["TS_HMAC_SECRET"].encode(),
        1_000_000_000,
    )
    with psycopg.connect(os.environ["TS_MIGRATION_URL"], autocommit=True) as db:
        if db.execute("SELECT COUNT(*) FROM requests").fetchone() != (0,):
            raise SystemExit("Use a fresh disposable cluster")
        if not ledger.ready():
            raise SystemExit("Missing schema")
        for i in range(300):
            rid = measured(
                ledger.claim,
                f"plan-{i}",
                {},
                strategy="cheapest",
                policy_version="cheapest-v1",
            ).request_id
            aid = measured(ledger.reserve, rid, "mock-a", "mock-a-v1", 3_000_000)
            if not measured(ledger.dispatch, rid, aid):
                raise SystemExit("Unexpected admission failure")
            measured(
                ledger.settle,
                rid,
                aid,
                3_000_000,
                reason="succeeded",
                schema_ok=True,
                elapsed_ms=20,
                delivered=True,
            )
        for table in ("requests", "attempts", "budgets", "settlements"):
            db.execute(
                psycopg.sql.SQL("ANALYZE {}").format(psycopg.sql.Identifier(table))
            )
        queries = {
            "request": ("SELECT * FROM requests WHERE request_id=%s", (rid[4:],)),
            "attempts": (
                "SELECT * FROM attempts WHERE request_id=%s ORDER BY ordinal",
                (rid[4:],),
            ),
            "duplicate": ("SELECT * FROM requests WHERE key_hmac=%s", (bytes(32),)),
            "recovery": (
                "SELECT * FROM requests WHERE finished_at IS NULL AND deadline_at<=now()",
                (),
            ),
            "budget": ("SELECT * FROM budgets WHERE budget_day=current_date", ()),
            "receipt": ("SELECT * FROM settlements WHERE attempt_id=%s", (aid[4:],)),
        }
        plans = {}
        for name, (query, params) in queries.items():
            (plan,) = db.execute(
                "EXPLAIN (ANALYZE,BUFFERS,FORMAT JSON) " + query, params
            ).fetchone()[0]
            plans[name] = {"server_ms": plan["Execution Time"], **summary(plan["Plan"])}
        report = {
            "postgres": db.info.server_version,
            "utc": datetime.now(UTC).isoformat(),
            "scenario": "300 sequential synthetic first-attempt deliveries with no labels",
            "plans": plans,
            "wall_ms_including_pool_checkout_commit": {
                name: {
                    f"p{q}": sorted(samples)[ceil(len(samples) * q / 100) - 1]
                    for q in (50, 95)
                }
                for name, samples in timings.items()
            },
            "totals": ledger.reconcile(),
        }
        print(json.dumps(report, indent=2))
    ledger.close()


if __name__ == "__main__":
    main()
