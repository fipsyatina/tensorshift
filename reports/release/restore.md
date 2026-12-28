# TS-057 and TS-058 recovery evidence

The [drill](../../scripts/restore.py) ran against the M10 baseline
`19157b1` plus the recovery changes. The [JSON evidence](restore.json)
includes the script SHA-256, timestamps and measurements. Follow the
[runbook](../../docs/runbooks/restore.md) to repeat the test.

Two Fernet-encrypted, custom-format PostgreSQL 16.16 archives were actually
restored using `pg_restore --exit-on-error --single-transaction`. Each target
started empty in a separate private cluster from the source. Initializing
that cluster took 404.793 ms. The times below cover authenticated decryption
and restore through command exit. They exclude provisioning and the
subsequent correctness checks.

| State | Jobs | Receipts | Known synthetic nUSD | Open nUSD | Unknown | Restore ms |
|---|---:|---:|---:|---:|---:|---:|
| First snapshot | 2 | 1 | 10,000,000 | 10,000,000 | 1 | 18.576 |
| Source after writes stopped | 4 | 2 | 20,000,000 | 20,000,000 | 2 | — |
| Fresh full restore | 4 | 2 | 20,000,000 | 20,000,000 | 2 | 18.126 |
| Copy after last-credit test | 6 | 3 | 30,000,000 | 20,000,000 | 2 | — |

Two deliberate writes finished within 4.573 ms after the first snapshot.
That snapshot was 493.328 ms old when checked after restoration. The
newer full backup recovered the missing receipt and unknown hold without
replaying either request. No job was missing when compared with the
quiescent source. If that source were lost, independent records would
still be needed for any post-snapshot work.

## Checks passed

- Both targets matched the exact core rows, 63 validated constraints and
  23 index definitions. PostgreSQL rejected a negative hold. Reader access
  to base tables was denied. The application could not modify receipts.
- Anonymous lookup returned HTTP 401. The authenticated request, decision,
  attempt, forecast and mature observation matched the original. Three
  duplicate keys preserved their IDs. All changed payloads conflicted.
  Repeating a settlement added no receipt. Recovery sent no requests.
- On the refreshed copy, two independent clients competed for one
  10,000,000 nUSD allowance. One reached the mock. The other was denied.
  Both unresolved holds survived. Source accounting was unchanged.
- The database round trip through `0003_forecast` preserved core rows and
  restored `0004_dashboard`. Readiness failed at the older revision as
  expected. Auxiliary dashboard tables were empty in this fixture.
- Three offline copies rolled back the selector, estimator and both
  together. The simulated unrestricted choice returned from GPU to Mac.
  Missing local readings denied private work. Stale forecasts retained
  the eligible Mac. Missing credit denied all routes.
- Truncated ciphertext was rejected. Standalone invocation without test
  scope, a mismatched test URL and a nonempty source each exited 1.

This local exercise used synthetic records. Its timings describe this
small test only. No sustained backup schedule, production key custody,
external invoice reconciliation or point-in-time recovery was exercised.
