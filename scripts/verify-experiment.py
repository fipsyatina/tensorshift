"""Independently replay synthetic accounting into a fresh migrated database.

No call is made. Refuse an ordinary workspace or existing history. Compare
per-case totals with journal receipts without consulting policy internals.
"""

import json
import os
import sys
from contextlib import closing
from pathlib import Path

from tensorshift.storage import Ledger

PRICES = {"mock-a": 3_000_000, "mock-b": 10_000_000}


def verify(directory: Path) -> dict[str, int]:
    report = json.loads((directory / "report.json").read_text())
    expected_jobs = 0
    expected_spend = 0
    expected_attempts = 0
    expected_pass = 0
    with closing(
        Ledger(os.environ["TS_TEST_DATABASE_URL"], os.urandom(32), 100_000_000_000)
    ) as ledger:
        with ledger.pool.connection() as conn:
            assert not conn.execute("select 1 from requests limit 1").fetchone()
        for stage, groups in report["results"].items():
            assert stage in {"calibration", "validation", "test"}
            lines = (directory / (stage + ".jsonl")).read_text().splitlines()
            assert len(lines) == sum(v["all"]["submitted"] for v in groups.values())
            assert len(lines) == len(groups) * (100 if stage == "validation" else 200)
            for line in lines:
                job = json.loads(line)
                pre = job["before"]
                assert pre["privacy"] == "local_only" and job["stage"] == stage
                claim = ledger.claim(
                    job["key"],
                    {"fixture": job["case_id"]},
                    strategy=pre["policy"],
                    cap_nusd=pre["budget"],
                )
                assert claim.owner
                rid = claim.request_id
                expected_jobs += 1
                cost = 0
                for attempt in job["attempts"]:
                    backend = attempt["backend"]
                    price = PRICES[backend]
                    assert (
                        attempt["source"] == "synthetic"
                        and price == attempt["cost_nusd"]
                    )
                    aid = ledger.reserve(rid, backend, attempt["revision"], price)
                    assert ledger.dispatch(rid, aid)
                    delivered = attempt["reason"] == "succeeded"
                    assert ledger.settle(
                        rid,
                        aid,
                        price,
                        reason=attempt["reason"],
                        elapsed_ms=attempt["elapsed_ms"],
                        schema_ok=attempt["schema_ok"],
                        delivered=delivered,
                    )
                    cost += price
                    expected_attempts += 1
                    if delivered:
                        assert job["verified"] is not None
                        expected_pass += job["verified"]
                        assert ledger.verify(
                            rid,
                            aid,
                            "orders-v1",
                            "exact-v1",
                            "pass" if job["verified"] else "fail",
                        )
                ledger.finish(rid, job["status"])
                assert ledger.explain(rid)["cost_nusd"] == job["cost_nusd"] == cost
                expected_spend += cost
        assert (
            report["spent_nusd"] == expected_spend
            and report["synthetic_receipts"] == expected_attempts
        )
        journal = ledger.reconcile()
        assert journal["balanced"] and not sum(
            day["held_nusd"] for day in journal["days"]
        )
        with ledger.pool.connection() as db:
            totals = db.execute("""
             SELECT count(*) jobs,count(*) FILTER(WHERE outcome='pass') verified,
              (SELECT count(*) FROM settlements) receipts,
              (SELECT sum(cost_nusd)::bigint FROM settlements) spent_nusd FROM requests
             """).fetchone()
        assert totals == dict(
            jobs=expected_jobs,
            verified=expected_pass,
            receipts=expected_attempts,
            spent_nusd=expected_spend,
        )
        return totals


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
