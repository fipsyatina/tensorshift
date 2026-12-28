# Local PostgreSQL operations

Use the source tree or extracted release source with the environment from the README.
No provider credentials are needed. The bootstrap provisions a private Unix socket,
SCRAM authentication, UTC accounting and four distinct roles. The application and read-only
dashboard connections are present in the private runtime environment. The bootstrap administrator
creates the database, and the schema owner runs Alembic. The runtime cannot change
DDL, delete records or update settlement receipts.

Use PostgreSQL 16 binaries in `TS_PGBIN` or run the local source build once per
checkout. The build downloads PostgreSQL 16.16 from ftp.postgresql.org and checks
its pinned SHA-256. It requires curl, a C compiler, make, Perl and zlib development
files. The private installation and data live under
`~/.local/share/tensorshift/<checkout-path-hash>/`. Moving the checkout changes
this namespace. Leave the old directory intact until recovery is verified.
Use a short home directory path for Unix socket compatibility.

```sh
.venv/bin/python scripts/postgres-build.py
.venv/bin/python scripts/postgres.py start
source "$(.venv/bin/python scripts/postgres.py env)"
.venv/bin/tensorshift doctor
.venv/bin/tensorshift serve
```

Source the same environment file in a second shell for protected operations.
Never print its contents or use shell tracing. Close the server before stopping
the private cluster.

```sh
.venv/bin/python scripts/postgres.py stop
```

## Verification and recovery

The following commands use disposable clusters, with additional owner and
administrator access only inside the test command. Keep those credentials
outside any interactive server environment. The restart exercise takes at least
ten seconds to allow the real request deadline to pass.

```sh
.venv/bin/python scripts/postgres.py run -- .venv/bin/pytest -q tests/test_ledger.py tests/test_dispatch_db.py --tb=short
.venv/bin/python scripts/postgres.py run -- .venv/bin/python scripts/check-cap.py
.venv/bin/python scripts/postgres.py run -- .venv/bin/python scripts/postgres-plans.py
.venv/bin/python scripts/postgres-restart.py
```

A committed reservation holds the rounded-up price bound. One USD is
1,000,000,000 nUSD. A guarded dispatch transaction runs before provider I/O.
Resolved costs replace holds on the reservation's UTC day. An overcharge blocks
further admission on that day. A pending charge remains null, and every affected
aggregate remains incomplete. Read the actual budget and receipt comparison from
the PostgreSQL application role using this local command.

```sh
.venv/bin/python - <<'PY'
import json
from tensorshift.services.workspace import Workspace
ledger = Workspace.load().ledger()
try:
    print(json.dumps(ledger.reconcile(), indent=2))
finally:
    ledger.close()
PY
```

Investigate any mismatched totals, blocked day or outstanding charge before
resuming spending. Recovery closes overdue requests. It releases only unsent
reservations under lock. A lost provider reply needs an independent settlement
record before a human operator resolves the existing attempt via
`Ledger.settle`. Do not dispatch it again. A receipt conflict is an incident.
A late settlement cannot reopen the route or change its delivery status.

No automatic pruning is enabled. Keep keys, outcomes and receipts together for
at least seven days and retain every unresolved request. Deleting a complete
group ends duplicate protection for that key. The workspace HMAC secret must be
stable across launches. A rotation requires draining all old writers and passing
all still-needed old keys as `previous_secrets` when constructing the ledger.
The default CLI has no hot rotation mechanism. Never replace the active digest
key in isolation.
