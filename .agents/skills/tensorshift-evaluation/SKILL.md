---
name: tensorshift-evaluation
description: Design or review TensorShift order verification, paired benchmarks, calibration splits, replay coverage and the evidence required for policy promotion.
---

# Evaluate without leaking labels

Use `docs/routing.md` for the data model and `docs/BUILD.md` for the proposed synthetic criteria. First identify whether the work concerns executed mock jobs, real inference, offline decision replay or counterfactual estimates. Keep these reports separate.

## Guard the experiment

- Use ten smoke orders for the first demo. Keep them separate from the benchmark. Check delivery, strict single-object schema, then exact hidden field values. Reject duplicate keys, extra fields, booleans as cents and a malformed currency. A one-cent error passes schema and fails meaning. An unverified delivery stays unknown.
- For orders-v1 use two strata of 250 distinct cases each. Split each into 100 calibration, 50 validation and 100 held-out. Keep variants together and test for overlap by ID, family and canonical input. Seal labels in the evaluator. Prevent router, adapter and tuning code from opening the test answers.
- Predeclare the seed, manifest, versions, caps, metrics, treatment of missing data, order randomization, qualifying baseline rules and decision thresholds. Use a separate synthetic ledger. Collect two matched first attempts per calibration case, 400 observations total, no fallback. Preserve failures and counterbalance order.
- Tune only on validation. Freeze snapshots and the protocol before opening the final split. Run fixed, cheapest and adaptive independently on the same 200 test cases. Give each run, policy and case a distinct logical key reused for transport duplicates only. Count 600 submitted jobs plus actual additional attempts. Reproduction reuses frozen rules. A change informed by test results needs a new independent test set.

## Check the report

1. Reconcile attempts against receipts before aggregating. Per policy and stratum, include submissions, rejections, attempts, fallbacks, verified successes, unverified deliveries, label coverage, unresolved charges and nearest-rank end-to-end p95 for all jobs. Also show successful-job p95. Use every submitted job in the success denominator.
2. Sum all charges, including paid failures, then divide by verified jobs. A zero denominator is undefined. Uncertain cost makes the result incomplete. Show the separate cost of gathering evidence. Test the arithmetic fixture in `docs/routing.md` with 104 and 101 calls, 99 successes per order of execution, and USD 0.340 and 1.003 totals.
3. Resample paired case IDs within each stratum with replacement, carrying all three policy outcomes. For 2,000 fixed-seed replicates recalculate ratios from totals. Compare against each qualifying baseline and reselect the cheaper qualifying comparator within each replicate. Report 95% intervals, invalid replicates, assumptions and limits. Preserve undefined ratios.
4. Recommend retaining the baseline if evidence is incomplete, a gate fails or no comparator qualifies. Otherwise document eligibility and await a separate operator decision. A synthetic result cannot establish production savings.
5. For replay, reconstruct from pre-dispatch snapshots without network I/O. Removing one alternate observation must increase unknowns. A paired direct call is only a counterfactual estimate of another path. A delayed or duplicate verdict cannot create an extra success.

Return a reproducible manifest, per-stratum counts, aggregate table, interval method, accounting reconciliation and two separate conclusions about implementation and policy.

## Separate the R03 workload comparison

The case-level procedure above belongs to M08. For R03 use `docs/predictive.md`. Keep the four routing policies on identical offered arrival schedules under steady, burst and sustained overload. Verify twelve combinations per independent repeat. If M08 informed tuning, reserve fresh cases and untouched later windows. Compare whole paired runs within workload profiles to retain shared-queue dependence. Recompute cost per timely verified success from all attempts, report denials and expose sensor coverage. Compare predictive against reactive and forecast accuracy against persistence. Missing energy cannot support an energy claim. Keep measured, simulated and counterfactual results distinct.

## R05 paired checks

Use `./scripts/with-uv run --frozen python -m pytest -q tests/test_r05*.py` followed by the [locked reproduction](../../../reports/r05/README.md). Check archive membership, split days, candidate lock and raw audit before accepting a summary. Recompute weighted ratios and nearest ranks inside each whole-trace draw. Retain zero-effect histories and keep shock and placebo together. Require at least 2,000 valid draws and the preregistered support floors. Mark degenerate or underpowered endpoints inconclusive. Keep equal-spend effects, full-policy savings and passive forecasting separate. Never refit from the final data or update expected hashes to match drift.

## R07 paired delay

Run `.venv/bin/python -m pytest -q tests/test_r07*.py` and the [frozen replay](../../../reports/r07/report.md). Audit one event clock per twin. Include pre-existing alerts and capped misses. Compare 5 s minus 15 s on both injected and unchanged workloads before subtracting the placebo contrast. Sample entire families within profile, preserving zero effects, the complete estimator roster and both schedules. Check nondegenerate support, adjusted bounds, false clusters and coverage separately. Keep feasibility distinct from actual warning success, and local process overhead outside deterministic hashes. Hold the fixed route when any criterion fails.
