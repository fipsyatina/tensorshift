# Operations fixture reconciliation

This synthetic cohort uses `fixed-v1`, model `mock-b-v1`, price `mock-v1` and
`orders-v1` with `exact-v1`. Every job has one attempt. Reproduce in a fresh
local PostgreSQL cluster after the private PostgreSQL setup in
[the ledger runbook](../../../docs/ledger-run.md).

```sh
.venv/bin/python scripts/postgres.py run -- .venv/bin/python scripts/dashboard-seed.py --output .tools/dashboard-validation
.venv/bin/python scripts/postgres.py run -- .venv/bin/pytest -q tests/test_dashboard_data.py
```

The runner destroys its temporary database on exit. Each run assigns new IDs
and timestamps. The seeder starts no HTTP services and calls only the mock
adapter. For a live lookup, use the dashboard run in the same disposable
cluster before shutdown.

## What to compare

Use the UTC epoch millisecond bounds `[from_ms, to_ms)` in
[summary.json](summary.json) to select jobs by creation time. The export and
SQL aggregate share one read-only, repeatable-read snapshot. The lower bound
is one minute before the first job, rounded down to a millisecond. The upper
bound follows the last job by at least one millisecond.

| Metric | Value | How to check [jobs.csv](jobs.csv) |
|---|---:|---|
| Jobs | 6 | Count data rows |
| Attempts | 6 | Sum `attempts` |
| Verified | 4 | Count `pass` |
| Label coverage | 5 / 6 | Count nonempty outcomes over jobs |
| p95 across all jobs | 35 ms | Sort `elapsed_ms` and take discrete rank 6 of 6 |
| Known synthetic spend | 50,000,000 nUSD | Sum `mock_nusd` |
| Outstanding hold | 10,000,000 nUSD | Sum `held_nusd` |
| Unknown attempts | 1 | Sum `unknowns` |

The seeder compares both money columns against independent ledger
reconciliation. The job identified by `request_ids.wrong` was delivered and
charged despite failing verification. The job identified by
`request_ids.unknown` contributes no settled mock spend. Its attempt cost
remains SQL NULL in `ops_routes`, and its receipt is absent in the protected
lookup. The hold stays open. No invoice or local estimate is involved.

The four passing jobs link to the matched peak, missed peak, diverted load
and false memory alarm. Their forecasts use a controlled clock from
2026-01-01 12:00 to 12:05 UTC. The jobs use the current database clock.
An expired forecast can therefore appear while the collector is live.

## Access checks

`reader_restricted` records successful reads of the five dashboard views by
`ts_reader`, no INSERT, UPDATE or DELETE grants on them, and denied SELECT
attempts on the underlying tables. The API test also checks that anonymous
lookups return HTTP 401 and matches all six authenticated lookups to the
receipt or hold and any linked forecast. The seeder refuses a nonempty
ledger and rejects an application role supplied as a dashboard reader.
