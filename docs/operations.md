# PostgreSQL and reliability

TensorShift runs FastAPI against one local PostgreSQL database for one trusted workspace. Start with offline mock adapters. Enable Ollama or an OpenAI-compatible endpoint explicitly. Keep the listener on loopback. Disable automatic retries in each client, SDK and proxy. Each dispatch must correspond to one recorded attempt.

## Data model

Use UUIDs for identities, `timestamptz` for instants, bounded text codes for outcomes and `bigint` for nonnegative amounts in USD nanodollars. One USD equals 1,000,000,000 nUSD. Calculate prices with exact decimals, round reservations up and reject overflow before admission. Keep unknown cost null. Use explicit constraints for allowed values and require fields unless their absence has a defined meaning.

| Table | Keys and fields | Access paths |
|---|---|---|
| `requests` | `request_id` primary key, unique `key_hmac`, `payload_hmac`, task kind, effective privacy, strategy, candidate exclusion codes, `policy_version`, `price_version`, `dataset_version`, `validator_version`, `cap_nusd`, state, verification outcome, created time, deadline, finish time | Index on `(created_at, request_id)` for reports. Partial index on `deadline_at` where `finished_at IS NULL` for recovery. |
| `attempts` | `attempt_id` primary key, `request_id` foreign key, ordinal in (1, 2), unique `(request_id, ordinal)`, provider, `model_revision`, reason code, state, schema result, `budget_day` foreign key, `reserved_nusd`, `cost_nusd`, usage source, token counts, dispatch and completion times, elapsed milliseconds, client output marker | Index `(budget_day, state)` for reconciliation. The unique request and ordinal index covers lookups by request. |
| `budgets` | UTC `budget_day` date primary key, `cap_nusd`, `held_nusd`, `spent_nusd`, `blocked` | One row per UTC day. Initialize from approved configuration. Missing configuration denies dispatch. |
| `settlements` | `attempt_id` primary key referencing attempts, `cost_nusd`, source, resolution code, recorded time | One immutable receipt per resolved attempt, including confirmed zero charges. |

Keep immutable configuration snapshots outside the tables, keyed by their recorded versions. Preserve the chosen strategy (`fixed`, `cheapest` or `adaptive`) and each actual model revision. Store inapplicable versions and unavailable revisions as null. Flag missing model revisions in reproducibility reports. Check query plans on representative data. PostgreSQL leaves indexing of referencing columns to the schema author. [PostgreSQL constraints](https://www.postgresql.org/docs/current/ddl-constraints.html)

## Admission and dispatch

Require an opaque `Idempotency-Key`. Compute separate keyed fingerprints for the key and canonical client inputs, including task, requested privacy, messages and normalized token limits. Preserve omitted fields as absent when fingerprinting mutable defaults. Keep the secret outside PostgreSQL and maintain lookup compatibility during rotation. Exclude timestamps and generated IDs. Insert the request with `ON CONFLICT (key_hmac) DO NOTHING RETURNING request_id`. If no row returns, read the existing record in a **new statement** at Read Committed. Return 409 on a payload mismatch. A matching duplicate gets only status metadata and ID, 202 while active or 200 when finished. Never redispatch to reproduce missing text. [PostgreSQL INSERT](https://www.postgresql.org/docs/current/sql-insert.html)

The winning handler keeps the input in memory. Give it ten seconds overall, with each call limited to five seconds or the remaining deadline, whichever is shorter. Reserve only when the adapter can bound all billable units including maximum generated tokens. Refuse an unbounded paid call under a hard cap. Treat demo prices as synthetic.

For each attempt, lock the request row, inspect existing attempts in ordinal order and check eligibility. Require settled costs plus outstanding holds plus the proposed reservation to fit the request cap. Pin the UTC day at reservation. Run the following guarded update inside the same short transaction.

```sql
UPDATE budgets
SET held_nusd = held_nusd + $2
WHERE budget_day = $1 AND NOT blocked AND $2 >= 0
  AND spent_nusd::numeric + held_nusd + $2 <= cap_nusd
RETURNING budget_day;
```

Zero rows means deny the attempt. Otherwise insert its reserved row and commit together. At Read Committed PostgreSQL rechecks the predicate after waiting for a competing writer. Keep lock order consistent across admission, finalization and recovery. [Transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html) and [locking](https://www.postgresql.org/docs/current/explicit-locking.html)

Only the process that commits a guarded `reserved → dispatching` transition may send the call. Recheck the deadline, privacy and active request under lock. Release the database connection before network I/O. Buffer chat and extraction replies. A confirmed pre-dispatch failure or a schema mismatch on a complete extraction may trigger one eligible fallback before client output. A final semantic verdict ends routing. Persist the output marker before returning a response. Suppress fallback after any client output, ambiguous failure, deadline expiry or second attempt.

## Accounting and interruption

Settle each known cost in one transaction. Lock the request, attempt and original budget in that order. Insert the receipt, decrement the hold by its full reservation, increase spend by the recorded cost and update attempt and request state. An identical receipt replay changes nothing. Stop and investigate conflicting receipts. Count a charged invalid result even if the next attempt succeeds. If cost exceeds its reservation, retain the actual value, block further admission and investigate the estimate. Distinguish provider-reported usage priced locally from invoiced charges.

On restart, expire abandoned jobs. Release a reserved hold only after atomically preventing dispatch. Treat an unresolved dispatch, a lost response or uncertain acceptance as ambiguous. Retain its hold and close routing. Resolve manually against provider records or documented evidence of no charge. Never infer zero from a timeout. A database commit with uncertain acknowledgment requires a state lookup before further action. These controls deduplicate local accounting. External execution and provider billing can still diverge.

Derive request `cost_nusd` by summing all resolved attempt costs, returning null if any charge is uncertain. Enforce at most one delivered attempt per request with a partial unique index. For a verifier submission, lock the request and compare the delivered attempt and registered dataset and validator versions. Store the first verdict, acknowledge an identical repeat and reject any mismatch with 409. Never let an unverified delivery count as a pass.

## Telemetry and retention

Count logical requests once and count provider attempts separately. Track HTTP outcomes, validator passes, schema failures, fallback reasons, cap denials, unresolved holds and oldest unresolved age. Measure end-to-end and per-attempt latency histograms, including failure paths. Report validation coverage separately for chat. A successful HTTP exchange alone cannot verify a job. Divide total known spend across the cohort, including failed attempts, by verified jobs. Show an undefined ratio for zero verified jobs and mark results provisional while costs remain unresolved.

Allow only bounded task, strategy, adapter and outcome labels. Restrict IDs to protected diagnostic events. Drop raw prompts, completions, validation excerpts, exception bodies, authorization headers and provider payloads from persistence, logs, traces and metrics. Use a separate migration owner, a limited application role, bounded connection pools across processes and short statement and lock timeouts.

Proposed local defaults keep diagnostic events seven days and settled accounting metadata thirty days. Guarantee duplicate detection for at least seven days. Purge only complete reconciled groups in small transactions, preserving unresolved requests and their linked budget rows. Document that a key reused after deletion can create fresh work. Expire encrypted backups separately.

## Release checks and recovery drill

- Race identical keys over independent connections. Assert one owner, one initial dispatch, status-only duplicates and a conflicting-payload 409. Race distinct keys against the final available budget and check holds plus spend.
- Run fixed `mock-b` at 10,000,000 nUSD as a baseline. In a separate adaptive run, force a 3,000,000 nUSD `mock-a` schema failure followed by `mock-b`. Submit the same passing verdict twice. Assert one verified job, two attempts, 13,000,000 nUSD total and zero remaining hold under the 20,000,000 nUSD job cap. Lower the cap to exercise denial.
- Interrupt before dispatch, after dispatch, during output and after settlement. Exercise duplicate receipts, UTC rollover, database timeouts and unknown usage. Scan all exported diagnostics and database records for synthetic secret and content markers.
- Take a daily encrypted custom-format dump. Restore into an empty isolated database with provider access disabled using `pg_restore --exit-on-error`. Recreate roles and secrets separately. Check migrations, constraints and receipt sums against spend and unresolved holds. Run mock-only duplicate and cap tests. Measure elapsed restore time and data loss since the snapshot. Reconcile activity after the snapshot before resuming paid calls. [PostgreSQL backup and restore](https://www.postgresql.org/docs/current/backup-dump.html)

## Resource and forecast history

Starting at R01, version target profiles and capture sanitized telemetry with observation and availability times. Keep host and device scope distinct. Guard last-capacity admission against concurrent requests sharing a memory pool. Prove with independent contenders that a sample cannot authorize two conflicting leases. Reconcile abandoned leases on restart without inferring that a provider stopped work. If hard energy caps are enabled, track bounds separately from monetary reservations and retain unknowns.

At R02, append forecasts with stable identifiers before the decision. Link the chosen and proposed routes to the exact snapshot and estimator versions. Attach matured observations separately using idempotent keys for forecast, target and observation version. Preserve pending, intervened and missing states across restart. Keep source records through the scoring and reconciliation window. Test retention and restore for these links. Never modify receipts based on a forecast.

At R03, segregate experiment runs and budgets. Shape identical arrivals while allowing queues to differ. Disable external egress in the local emulator profile. Reconcile all attempts, unresolved energy readings and actual spend even when a window is excluded from accuracy. Keep protected identifiers out of metric labels. A failed exporter or absent forecast cannot authorize extra dispatch. Test the previous policy and forecast snapshot on a disposable restore.
