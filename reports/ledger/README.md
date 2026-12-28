# M02 journal checks

2026-12-28 UTC. Working basis `b41e656`, runner and redaction corrections in
`7a95352`, plus `scripts/postgres-restart.py`. PostgreSQL 16.16 compiled locally
for arm64 macOS. CPython 3.13.18. Instructions and commands appear in
[Local PostgreSQL operations](../../docs/ledger-run.md).

| Tasks | Command or check | Observation |
|---|---|---|
| TS-011 | `.venv/bin/python scripts/postgres-build.py` | Exit 0. SHA-256 checked. Private server compiled and installed without changing system services. Each runner creates a new database from Alembic. |
| TS-011–015 | `.venv/bin/python scripts/postgres.py run -- .venv/bin/pytest -q tests/test_ledger.py tests/test_dispatch_db.py --tb=short` | Exit 0. Eleven passed. Includes role isolation, sole pool connection available while the provider runs, duplicate and conflict races, unknown billing, exact price bounds, overcharge, simulated UTC rollover, rollback of partially executed SQL and repeated feedback. |
| TS-012, TS-014, TS-015 | `.venv/bin/python scripts/postgres.py run -- .venv/bin/python scripts/check-cap.py` | Exit 0. Two clients contested 10,000,000 nUSD. One admission, one denial, one receipt after replay, zero held. |
| TS-014, TS-015 | `.venv/bin/python scripts/postgres-restart.py` | Exit 0. Actual cluster stop and restart. Reserved work released at zero under lock. A marked dispatch retained 10,000,000 nUSD and null cost. A committed delivery with a lost acknowledgment retained exactly 10,000,000 nUSD spent. None of the three keys regained ownership. The disposable cluster was removed. |
| TS-015 | `.venv/bin/python scripts/postgres.py run -- .venv/bin/python scripts/postgres-plans.py` | Exit 0. [Plans and measured operation durations](plans.json) cover 300 sequential synthetic deliveries. Receipts equal 900,000,000 nUSD, zero held. No labels were collected. |

The request, ordinal, key digest and unfinished-deadline lookups used indexes.
The planner scanned a single budget row and four cached receipt pages. This sample
does not establish sustained capacity. Per-operation times include Python,
pool checkout and transaction commit. Provider latency is excluded.

Initial checks exposed missing storage imports, a malformed connection option
visible in the pool warning log and a duplicate role creation on repeat startup.
Driver logs now replace the original message and exception details, and setup
uses explicit existence checks. The current canary and restart checks passed.
The rollover fixture moves the synthetic hold to the previous day in a private
owner transaction. No system time was changed.
