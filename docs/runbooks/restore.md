# Restore the accounting journal

Keep the gateway stopped and remote inference disabled until the restored
journal and every later transaction have been reconciled. A consistent
snapshot can still be missing recent work. Never submit the original requests
again to fill that gap.

## Rehearse locally

From the source root, use the frozen development environment and PostgreSQL
16 tools described in [local setup](../ledger-run.md). The rehearsal needs
`pg_dump`, `pg_restore`, `initdb` and `pg_ctl` from the same installation.

```sh
uv sync --frozen
.venv/bin/python scripts/postgres.py run -- .venv/bin/python scripts/restore.py
```

Exit 0 prints a sanitized JSON report. Compare it with the
[recorded run](../../reports/release/restore.json). The script requires an
empty disposable source created by the launcher. It creates another private
cluster for two fresh restore targets. Both clusters use SCRAM on private
Unix sockets with TCP disabled. The API lookup runs in process with an empty
adapter list. Only synthetic source fixtures and the final budget test call
mock adapters. The rehearsal removes its databases, keys and encrypted files
on exit. It leaves the persistent workspace untouched.

## Prepare a recoverable backup

For retained deployments, take a daily full backup and verify a restore
before expiring an older backup. This project ships a disposable drill.
It installs no schedule, production key store or automatic expiry.

1. Record the source database identity, UTC snapshot time, schema revision,
   application build and active policy versions. Preserve the digest secret
   and any previous secrets needed for duplicate detection in a separate
   protected store. Store the archive encryption key independently of both
   the database and the archive. Keep credentials out of arguments and logs.
2. Use a read-only repeatable-read transaction to export a snapshot with
   `pg_export_snapshot()`. Keep it open until
   `pg_dump --format=custom --snapshot=<snapshot-id>` finishes. Record
   counts, receipt sums, unresolved holds by original UTC day, and forecast
   linkage from the same snapshot. A private libpq password file can supply
   the database credential. Never put a connection URL on the command line.
3. Encrypt the dump before writing it to storage. The drill uses Fernet from
   `cryptography` with an ephemeral key and buffers the entire small dump in
   memory. Use a suitable managed backup system for larger data sets. Retain
   a protected copy of the metadata and verify that the encrypted archive
   can be authenticated. Restrict access to all retained copies.
4. Track archive expiry separately from online retention. Keep unresolved
   entries and their evidence recoverable. Preserve the linked request,
   idempotency digest, holds, receipts, forecasts and outcomes together.
   The online retention defaults are in [operations](../operations.md).

## Recover on an isolated host

1. Stop writes, record the cutoff in UTC and preserve the original database.
   Disable inference, external notifications and automatic workers. Verify
   the target cluster identity independently of its database name. Use a
   dedicated private cluster. Create `ts_owner`, `ts_app` and `ts_reader`
   with fresh credentials. Restrict the administrator to provisioning.
2. Create an empty database from `template0` owned by `ts_owner`, revoke
   public database access and grant connect to the application and reader.
   Check for an empty public schema. The archive supplies the schema and
   Alembic revision. Applying migrations before restoring would duplicate
   objects.
3. Use only a trusted archive from the intended workspace. Authenticate and
   decrypt it, then pipe its bytes directly into
   `pg_restore --exit-on-error --single-transaction --no-owner --dbname=<empty-target>`
   as the new owner. Keep grants enabled. On any failure, quarantine the
   target and investigate before starting with another empty database.
4. Restore the original duplicate-detection secret separately. Issue fresh
   API credentials. Verify the migration head, validated constraints, unique
   indexes, reader isolation and immutable receipts. Run `Ledger.reconcile()`
   as described in [local setup](../ledger-run.md). Per UTC day, compare
   spend with receipts and held amounts with unsettled reservations. Check
   the source manifest, including attempts with unknown charges. A timeout
   provides no evidence of a zero charge.
5. In a separate test copy, repeat a key and the associated receipt. Both
   must preserve the existing record. A changed payload must conflict. Check
   that a protected lookup links the original attempt to its forecast,
   decision and mature outcome. Race two mock jobs for the final available
   credit. Exactly one can reach the mock. Keep these probes off the
   intended recovery target.
6. Compare the cutoff with the snapshot. If the original is intact, take
   a fresh full backup after writes stop and restore it into another empty
   database. The drill proves this case. If the original is unavailable,
   use independently retained transaction records and billing evidence to
   reconcile missing requests, receipts and holds. Leave paid work disabled
   for any uncovered interval or ambiguous charge. This rehearsal does not
   demonstrate point-in-time recovery after total source loss.

## Roll back on copies

The database drill downgrades `0004_dashboard` to `0003_forecast` and upgrades
again. The current service must fail readiness while the schema is older.
The downgrade removes the dashboard views, collector heartbeat and study
aggregates. Rebuild those auxiliary data after upgrading. The exercise
compares every core journal, lease and forecast row across the round trip.
Use [the application rollback procedure](../../reports/release/application-rollback.md)
to test a compatible older binary separately.

Offline pin files live outside the journal. Keep the accepted file and its
predecessor with the protected release metadata. To inspect an isolated
copy with a valid previous pin, use the following commands.

```sh
.venv/bin/python -m tensorshift.forecasting.pins /private/path/copy.json --show
.venv/bin/python -m tensorshift.forecasting.pins /private/path/copy.json --rollback
.venv/bin/python -m tensorshift.forecasting.pins /private/path/copy.json --preview
```

Rollback consumes the previous pin. Check estimator and policy separately.
Require an eligible local decision for private work, denial if the local
sensor is missing, and denial with no credit. The rehearsal changes no live
routing settings. The accepted gateway default remains fixed `mock-b`
with `local_only`.
