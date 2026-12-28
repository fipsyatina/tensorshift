# TS-076 · Why rc1 paid more

**Development evidence only.** At the frozen synthetic prices, R03 paid **15.86% more per timely verified answer** with trend and the original controller. Reactive already used the maximum feasible number of Mac slots. Almost half the diversions occurred after the projected pressure had cleared. Replaying a different controller is necessary to find out which diversions could safely be removed.

Run from the checkout root. [The audit](diagnose_v1.py) reads the [R02 archive](../forecast-v1/protocol.md) and [R03 archive](../predictive-v1/protocol.md), reconstructs all 432 run and stratum rows from 136,188 submissions, repeats the original paired comparison and checks it against the frozen results. [Structured results](diagnosis.json) include per-profile coverage, clock examples, all target transitions, confidence intervals and feasibility estimates. Omitted event counts are zero. Undefined ratios are null.

```sh
./scripts/with-uv run --frozen python reports/predictive-v2/diagnose_v1.py > runs/diagnosis.json
cmp runs/diagnosis.json reports/predictive-v2/diagnosis.json
./scripts/with-uv run --frozen pytest -q tests/test_v2_diagnosis.py
```

## Warnings and the end of demand

R02 sampled a separate one-hour test series at 15-second intervals and issued every 60 seconds. Queue MAE was 8.55 jobs for persistence and 9.25 for trend on 51 of 54 scheduled windows. Both hit 3 of 22 positives. **All three hits already had at least eight waiting jobs at issue.** Their 15 s mean lead measures time to the next sampled breach. Neither model warned on any of the 19 positive windows starting below eight. Trend avoided two persistence false alerts as the queue fell.

R03 issued every 15 seconds. The following windows use only reactive histories. An early hit requires queue below eight at issue and an observed future breach. Repeated alerts can refer to one event. Signed bias is forecast minus observation.

| Horizon | Comparable / scheduled | Queue MAE, jobs | Early hits / positives starting below eight | Hits already breached | FP below / current | Spend MAE / bias, million nUSD |
|---|---:|---:|---:|---:|---:|---:|
| Entirely within arrivals | 648 / 720 | 4.05 | 59 / 288 | 78 | 4 / 12 | 50.46 / +10.09 |
| Extends past 600 s | 684 / 684 | 1.99 | 35 / 132 | 56 | 20 / 6 | 195.38 / +193.15 |
| Combined | 1,332 / 1,404 | 2.99 | 94 / 420 | 134 | 24 / 18 | 124.88 / +104.09 |

The 94 early hits averaged 45.96 seconds to the next observed crossing. Including drain overlaps lowered queue MAE and inflated spend error. Workload phase also changed. For instance, all 228 burst-profile drain windows occurred after the burst. The observation clock ran to 900 s and the last issue at 585 s matured at 885 s. In the predictive arm 72 warm-up abstentions and 972 intervened mature windows left 360 eligible, only 87 fully inside offered traffic. None of those 87 were overload-profile windows.

## Controller reconstruction

The audit joins by run and forecast ID, including decisions on private jobs and denials. At exactly 15 s boundaries the arrival precedes the sample. Pressure begins on the first arrival seeing queue forecast ≥8 (Q), minimum memory <2 GiB (M), or local spend ≥600 million nUSD (S). Recovery needs queue ≤5, memory ≥3 GiB and spend ≤500 million, plus 30 elapsed integer clock seconds. The next arrival updates the state. Time in pressure ends at that exit or at 600 s, with 7,200 s of offered traffic per profile.

| Profile | Entries Q / M / Q+M / Q+M+S | Time in pressure | Diversions Q / M / Q+M / Q+M+S | Recovered during dwell | Between thresholds after dwell | Closed / censored intervals |
|---|---:|---:|---:|---:|---:|---:|
| Steady | 0 / 13 / 8 / 0 | 625.176 s (8.68%) | 0 / 143 / 118 / 0 | 248 | 0 | 20 / 1 |
| Burst | 0 / 22 / 24 / 0 | 1,377.884 s (19.14%) | 0 / 290 / 755 / 0 | 993 | 0 | 44 / 2 |
| Overload | 6 / 75 / 67 / 3 | 4,452.806 s (61.84%) | 188 / 2,164 / 1,904 / 77 | 4,087 | 30 | 143 / 8 |

These combinations are exclusive. Spend never triggered alone. The 10,997 predictive decisions removing an eligible Mac split into 5,639 with active triggers, 5,328 recovered under dwell and 30 held by hysteresis. All 207 completed intervals met the whole-second rule. At millisecond precision **78 ended early**. The shortest, burst-9-predictive, ran from 195,945 to 225,037 ms (29,092 ms), while its integer clock advanced from second 195 to 225. This audit preserves rc1 behavior.

A same-state alternative asks what reactive would choose at that instant on the predictive queues. Independent paired execution instead records 8,438 Mac-to-GPU changes, 870 GPU-to-Mac changes, six GPU-to-API changes, 844 denial-to-Mac changes and 50 Mac-to-denial changes. The first count differs from 10,997 because earlier decisions altered the queues.

## Where the gain and premium came from

Each arrow follows reactive → predictive over 12 independently reset, paired traces. Means exclude denials. Hidden demand counts all submissions absent from the estimator's Mac admissions, including offloads and refusals. The audit checks each bucket against the recorded sends. Trend uses three such 15 s buckets and freezes queue and memory extrapolation after 60 s.

| Profile | Offered | Mac | GPU | API | Hidden | Switches | Mean service / wait, ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Steady | 7,356 | 7,354 → 6,847 | 2 → 509 | 0 → 0 | 2 → 509 | 4 → 261 | 550 / 363 → 532 / 315 |
| Burst | 9,397 | 7,839 → 6,757 | 1,239 → 2,501 | 0 → 6 | 1,558 → 2,640 | 1,362 → 1,400 | 515 / 895 → 480 / 665 |
| Overload | 17,294 | 13,130 → 7,945 | 3,344 → 9,137 | 0 → 0 | 4,164 → 9,349 | 4,798 → 4,579 | 497 / 2,803 → 411 / 964 |

| Profile | Private successes / offered | Denials, all private | Paid failures | Timely successes | Extra nUSD | Extra nUSD / added timely success |
|---|---:|---:|---:|---:|---:|---:|
| Steady | 1,473 → 1,473 / 1,525 | 0 → 0 | 236 → 231 | 7,120 → 7,125 | 507,000,000 | 101,400,000 |
| Burst | 1,491 → 1,676 / 1,852 | 319 → 133 | 310 → 292 | 8,768 → 8,972 | 1,466,000,000 | 7,186,275 |
| Overload | 2,609 → 3,196 / 3,534 | 820 → 212 | 534 → 483 | 15,940 → 16,599 | 6,401,000,000 | 9,713,202 |

Nominal service was 550 / 290 / 140 ms at 1 / 2 / 4 million nUSD for Mac / GPU / API. All attempts finished within the 5 s cap. Shorter waits account for most of the mean latency gain. Raw spend rose by 8,374 million nUSD, comprising 794 additional attempts at the Mac base price, 7,562 net additional GPU premiums and six API premiums of three million each. The 868 extra timely successes combine 794 fewer denials with 74 fewer paid failures. Private successes rose by 772. The incremental ratio divides extra spend by added successes only for a positive gain.

| Aggregation | Timely rate | nUSD per timely success | Extra nUSD / added timely success |
|---|---:|---:|---:|
| Pooled, 34,047 submissions per arm | 93.48% → 96.03% (31,828 → 32,696) | 1,177,988 → 1,402,832 | 9,647,465 |
| Equal profile mass | 94.09% → 96.11% | 1,149,302 → 1,331,578 | 9,836,583 |

Raw spend was 37,493,000,000 → 45,867,000,000 nUSD. The primary mixture first divides each profile's spend and successes by submissions, averages each quantity, then divides the averages. It reduces the influence of the largest, overloaded profile. Weighted all-job p95 fell from 4,867 to 4,221 ms and timely p95 from 4,870 to 4,231 ms. Recomputing 2,000 paired whole-run draws gives a cost difference of +182,275 nUSD (95% interval +168,941 to +195,388) and +2.016 percentage points timely (95% interval +1.849 to +2.180).

## Feasibility at rc1 prices

With fixed 550 ms serial service, relax all constraints except FIFO order and the 5,000 ms attempt limit. Accept the earliest arrival that can finish by its deadline. By induction the earliest feasible next job leaves the earliest possible completion of each prefix of accepted jobs. Skipping it cannot increase total capacity. Across the archived arrivals these upper bounds are exactly the reactive Mac counts in the first table of this section. All remaining reactive sends used the cheapest external target. At equal or fewer denials, reactive already attained the **minimum raw spend** in each profile. A lower cost per success would require enough extra correct answers, potentially through better allocation of already needed external slots.

Even perfect correctness on the observed predictive attempts would cost 1,291,094 nUSD per success at equal profile weights. As a sensitivity calculation only, solve for a common GPU price that equalizes the two observed cost ratios with routes and verdicts held fixed. The result is 1,010,702 nUSD against the actual 2,000,000. Repricing could change the decisions themselves. No alternative trajectory or savings are inferred from this algebra.

## Ranked explanations to test on fresh traces

1. **Wholesale diversion dominates cost.** The overload profile accounts for 6,401 of 8,374 million extra nUSD. Keep the estimator fixed, limit diversions and compare private success, denials, switching and premium.
2. **Dwell outlasts pressure.** Almost half the same-state removals saw recovered forecasts. Log elapsed milliseconds and test fast local return under the same hard guards. Track subsequent private denials to reveal any benefit lost.
3. **Admissions hide incoming pressure.** Overload hides 54.06% of predictive demand versus 24.08% of reactive demand. Compare causal offered-rate and service projections to both v1 estimators on identical passive histories.
4. **Overlapping and draining windows distort apparent warning quality.** Separate new episodes from current breaches and full-horizon comparisons from drain. Retain an unannounced spike to expose limits on predictability.
