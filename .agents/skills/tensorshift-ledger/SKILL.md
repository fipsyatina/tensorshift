---
name: tensorshift-ledger
description: Implement or audit TensorShift PostgreSQL idempotency, budget reservations, nUSD settlement and recovery. Use for race, crash, rollover or duplicate receipt questions.
---

# Verify one financial history

Read `docs/operations.md` and the duplicate contract in `docs/contract.md` from the project root. Use disposable, migrated PostgreSQL databases with independent sessions for integration proof. For a review, describe missing proof without mutating databases.

## Trace the winning transaction

1. Give each logical submission a workspace-scoped key digest. Compute a separate keyed fingerprint from normalized client inputs including task and requested privacy. Canonicalize aliases, keep omitted defaults absent, exclude generated and deployment-specific values. Preserve lookup across key rotation. Retain deduplication for at least seven days.
2. Claim with a unique insert. At Read Committed, follow a conflict with a fresh statement, compare fingerprints, then return the original ID and status or a conflict. The owner alone can start dispatch. Never regenerate text for a duplicate.
3. Quote a conservative upper bound using exact arithmetic. Reject unknown bounds, negative amounts or overflow. Check request spend plus open holds plus proposal. Pin the UTC day. In a short transaction apply the guarded daily update and write the reserved attempt together. Deny missing, blocked or exhausted budgets. Use a consistent request → attempt → budget lock order.
4. Commit a guarded transition from `reserved` to `dispatching` after final checks. Send only from the winning handler. Keep provider I/O outside the transaction and connection. Treat an uncertain commit acknowledgment as a lookup problem. A stored dispatch marker alone cannot prove a call was never made.
5. For known charges, insert one immutable receipt, release the full hold, increment actual spend and update state atomically on the original day. Identical replay has no effect. Report a conflict. Record overage truthfully, block further admission and investigate. Persist an output marker before returning bytes.

## Interrupt and reconcile

| Interruption | Expected durable behavior |
|---|---|
| Before dispatch marker | Atomically prevent ownership of the send before releasing an abandoned hold. |
| After dispatch, response lost | Close routing, preserve the hold, show null aggregate cost and require reconciliation. |
| After confirmed charged invalid output | Retain its charge even if the second attempt succeeds. |
| After receipt, before client acknowledgment | A lookup or replay cannot add a second receipt, send or success. |
| Midnight between reservation and receipt | Close the reservation against its original UTC day. |

Race two connections behind a barrier. With 10,000,000 nUSD remaining, submit two distinct requests needing that amount each. Check one reservation and one denial. Repeat with a shared key and prove ownership with an adapter call counter. Race a conflicting payload separately. Use timeouts to detect deadlocks.

Recompute spent from receipts and held from open reservations per UTC day. Compare to budget rows and inspect orphaned attempts, duplicate ordinals and unresolved ages. When any charge is unknown, SQL `SUM` over known rows alone is insufficient. Report the first divergent row, transaction sequence and reproducible test. Never release a hold solely because it is old.

## Forecast and capacity accounting

Use `docs/predictive.md` for R01–R03. Race two requests for the last available capacity on a shared pool as well as the final budget. Recheck a stale snapshot before dispatch. Treat any hard energy bound separately from monetary credit. A forecast of lower spend cannot free a hold. For a five-minute forecast of spend, group all actual attempts by dispatch time, retaining unknown totals until settled. Reconcile late receipts once, even across a UTC day boundary. Verify a diverted workload still counts every real expense when its forecast window is excluded from accuracy.
