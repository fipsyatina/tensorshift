---
name: tensorshift-release
description: Validate TensorShift local release readiness through repeatable load, fault injection, an isolated PostgreSQL restore, rollback and installation from the staged artifact.
---

# Decide local release readiness

Read `docs/BUILD.md`, the recovery drill in `docs/operations.md` and M11 in `docs/PLAN-UA.md`. Start from the exact candidate revision. Distinguish readiness review from permission to perform a drill. Use disposable resources for outages and restoration. Verify database identity before any destructive test. Keep remote providers and outbound notifications disabled.

## Collect release evidence

1. Confirm earlier stage evidence still applies, including the real local M09 run and rendered M10 checks. Keep policy promotion separate. A negative synthetic result is publishable as a finding in the local report. Preserve the accepted default.
2. Run three mock series each at 1, 10 and 30 concurrent clients. Record hardware, warm-up, duration, workload, offered and achieved load, errors, service p95, memory, pool usage and outstanding holds. Verify stable ledger totals after each series. Report observations against predeclared limits without inventing performance targets.
3. Inject interruption before and after the dispatch marker, during settlement and output, across UTC rollover and during pool pressure. Reconcile receipts, holds and duplicates after restart. A lost response cannot create a fresh send.
4. Exercise an encrypted custom-format PostgreSQL backup and an actual restore into an empty isolated database using `pg_restore --exit-on-error` on the decrypted archive. Recreate roles and secret material separately. Check migrations, constraints, ledger sums, unresolved holds, duplicate handling and the last-credit race. Measure restore duration and the gap since the snapshot. Include reconciliation of later activity before any paid operation resumes.
5. On a disposable copy, test application, migration and policy rollback separately. Verify locality still holds. Check dependency licenses, secret exposure, access controls, retention, unsupported features and unresolved defects.
6. In a clean directory, use the staged wheel and README to run doctor, demo, service, a synthetic request, explain, bench and replay. Use frozen evidence for reproduction without tuning on the held-out cases. Confirm behavior outside the source tree. Inspect the archive for secrets, virtual environments, dumps and personal progress.

Stage wheel, source archive, Compose files, English README, changelog, reproduction guide, operator runbooks, results, diagram and a short synthetic demo recording locally. List each check as passed, failed, blocked or unverified. Block readiness for missing required proof, data leakage, double dispatch or accounting loss. Keep distribution, pushes, registry uploads, public posts and actual policy rollout outside this workflow.

## Predictive release evidence

Require the measured local resource path, documented sensor limitations, forecast quality report and 12-combination workload matrix per repeat. In a fresh install reproduce `tensorshift bench --suite predictive` with isolated external emulators. Restore forecast, decision and outcome links without a new dispatch. Drop the sensor feed and verify the eligible reactive decision or a safe denial. Roll back estimator and policy versions and recheck locality. Label all unmeasured hardware honestly. Keep a tested manual recovery path regardless of whether optional automatic rollback or a wider infrastructure simulator exists.

## Publication boundary

Follow [the publication checklist](../../../docs/publication.md) in a disposable copy. Verify the proposed history and recursively inspect the archive and screenshots. Keep credentials, private notes and approval records outside the tree. Use an empty build output path. Never restage over pinned rc1 files. Record engineering, permission and publication decisions separately.

## Reduced distribution

For P02, compare the [omissions](../../../evidence/omissions.json) and recursive asset scan with the extracted export. Never stage over restored evidence or generate dashboard captures in this tree. Preserve the strict scripts unchanged. Report the R05 numerical replay separately from full R07 integrity. Recheck after each change in scope or notices.
