---
name: tensorshift-forecasting
description: Implement or assess TensorShift five-minute forecasts of overload, memory pressure and spend. Use for R02 time-series validation or R03 comparisons of predictive and reactive routing under identical arrivals.
---

# Test whether acting early improves outcomes

Read `docs/predictive.md` for targets and decision rules. Follow `docs/routing.md` for verification and billing semantics. Separate forecast accuracy from the effect of acting on a forecast.

## Reconstruct the information available at decision time

1. At issue time `t`, freeze the backend, policy and hardware profile, action assumptions, feature cutoff, source freshness and forecast, model, price and threshold versions. Use only samples both observed and available by `t`. Persist predictions before the target window opens. Keep future arrivals, later corrections and hidden labels outside the policy.
2. Define outcomes for the next 300 seconds before scoring. Include queue or deadline overload, minimum memory headroom and a low-memory event, and spend in nUSD under a stated routing assumption. Pin threshold, unit, window alignment, spend attribution and any time-to-breach definition. Keep the forecast horizon separate from the individual request deadline. Forecasts cannot authorize spending or relax privacy.
3. Use chronological calibration, validation and untouched test periods. Drop training windows whose targets cross a split boundary. Fit preprocessing on earlier data only. Benchmark against a simple persistence or recent-rate forecast and freeze choices before testing. Change a future arrival and inject a late sensor sample. Both changes must leave the earlier forecast unchanged.
4. Join only mature windows to their observed outcomes by forecast ID, time, target, backend and version. Track missing data, unresolved receipts and interventions by target. If a reroute changes the assumed load, keep the observed outcome separately. An avoided overload cannot automatically count as a false alarm or proven prevention. Test unchanged conditions using passive shadow or a separately labeled controlled simulation.

## Score and challenge the decision

- Report eligible, issued, mature, comparable and excluded counts with reasons. Show mean absolute error per numeric target in its own units. For event alerts show TP, FP, FN, TN, precision, recall and false alerts per issued comparable alert. Use undefined for a zero denominator. Distinguish the false positive rate among actual negatives. Count alert episodes or windows consistently.
- Test steady arrivals, a brief spike and sustained overload. For each trace, independently reset queues, budgets and caches. Run local-only, API-only, reactive and predictive arms with identical arrival times, tasks, privacy, caps and initial state. Hold the reactive and predictive controls fixed except for forecast use. Keep refusals in the submission denominator.
- First inspect decision replay with no additional inference. Missing paths remain unknown. For an outcome comparison use separately executed eligible runs or explicitly labeled simulation. Compare paired runs or independent time blocks to preserve queue dependence. Report timely verified rate, all-job p95, all-attempt cost per timely verified success, refusals and comparable energy coverage.
- On stale predictions, exercise the eligible reactive path or abstain. A forecast by itself cannot justify a retry or a policy promotion. Report uncertainty and retain the accepted policy if the advantage remains unproven.

**Fixture.** A forecast issued at 12:00 UTC predicts a local breach before 12:05. An intervention diverts jobs at 12:02. Show the realized load and the changed assumption. Keep that window outside the unchanged-policy accuracy calculation and include the actual jobs in the routing comparison.

## R05 passive timing

Run `./scripts/with-uv run --frozen python -m pytest -q tests/test_r05_spikes*.py` against the [spike protocol](../../../reports/r05/spikes/protocol.md). Check future mutations, late revisions, full follow-through, paired prefixes and the placebo at the same change time. Freeze the first qualifying alert before evaluating its ±30 s error. Count every eligible onset and every scheduled exposure. Separate coincidental pre-change matches, useful post-change leads and current-overload reaction. Check both controls, adjusted bounds, false clusters per hour and event support independently for each class.

## R07 event clock

Follow the [registered protocol](../../../reports/r07/protocol.md). Rebuild instantaneous queue intervals after tied completions and admissions. Distinguish an excursion, continuous one-second breach, sampled high and new episode. At 65 s verify four trailing buckets ending at 20, 35, 50 and 65 s. Sum right-closed flows, preserve end gauges and both visibility clocks. A delayed revision cannot change an earlier forecast. Check exact equality at shared origins and equal calendar exposure. Test reset in elapsed time, transient visibility, the first warning without repair, placebo prefix equality and feasibility after action latency.
