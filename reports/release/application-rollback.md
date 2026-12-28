# TS-058 application and migration rollback

Run from the full local checkout with cached uv dependencies, the pinned
Git revisions and a private PostgreSQL installation.

```sh
.venv/bin/python scripts/postgres.py run python scripts/app-rollback.py
```

The drill builds a wheel from each pinned source tree in isolation and
installs it into its own locked, temporary environment. The previous build
was `0.1.0.dev1` from `93139f8`. The current build was `1.0.0rc1` from
`7439b14`. [The recorded run](application-rollback.json) lists their full
Git revisions and SHA-256 digests of the wheels and lockfiles. A source-only
export without Git history cannot recreate the two trees.

The scripts create a second empty database in a new disposable cluster.
They run the installed CLI outside both trees and use only synthetic
fixed mock B. Order and result data are held in memory. PostgreSQL holds
the protected metadata, receipt and one verified verdict. Each server
stops before the next migration. The old application and schema 0003,
new application and schema 0004, rollback to old/0003 and re-upgrade to
new/0004 each answered a fresh request while trace export was unavailable.
A closed local socket and recorded export drops establish the outage.
A client header allowing external use still resulted in local-only work.

The rc1 rollback and subsequent re-upgrade passed with exit 0.
The older application's doctor returned 1 against 0004 as expected.
After the migration rollback it returned 0 and the original verified
history matched the protected HTTP record and installed `explain` command.
At every step, a replay returned status and ID only. A changed input under
the same key returned 409. Anonymous history access returned 401. The
ending totals were four requests, four attempts, four receipts, 40,000,000
synthetic nUSD, zero held and zero external attempts.

This comparison covers the two pinned source revisions. It does not assert
that any later wheel is byte-identical to either build. The 0004 downgrade
drops the dashboard projection tables and heartbeat. Re-import the frozen
study and resume collector polling after re-upgrade. Do not downgrade a live
workspace in place. Estimator and policy rollbacks, encrypted restore,
physical model measurements and the final installation drill have separate
evidence.
