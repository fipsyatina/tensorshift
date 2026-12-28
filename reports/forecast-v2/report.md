# Earlier warnings on a passive Mac queue

**Flow warned on 40 of 67 new episodes, trend on 36 and persistence on none.** Against trend, the paired 95% interval for additional hits spans −2 to +10. The four-hit difference comes entirely from matches to the unannounced spike. The data support a better combined warning score and fewer false alarm clusters. They leave reliable earlier detection over trend unresolved.

These are simulations on 36 independent reactive histories. [Routing outcomes](../predictive-v2/report.md) and [host measurements](local/) answer separate questions.

## What counted as a warning

Every 15 seconds from second 60 through 600, estimate the next 300 s with the same three recent buckets. Use only observed, available data. A new onset needs four clear samples then at least eight waiting jobs. Credit the earliest below-threshold alert 30–300 s ahead, once per episode. Group unmatched alerts up to 30 s apart. An alert at a current breach cannot earn early credit. The [locked protocol](protocol.md) defines the warning score and window metrics.

| Passive model | Events warned | Missed | Mean useful lead | False clusters | Clusters/h | Score |
|---|---:|---:|---:|---:|---:|---:|
| Persistence v1 | 0/67 | 67 | undefined | 0 | 0.00 | 0 |
| Trend v1 | 36/67 | 31 | 120.8 s | 20 | 3.60 | 34.625 |
| Smooth flow v2 | 40/67 | 27 | 157.1 s | 13 | 2.34 | 41.988 |

The 5.55 h denominator counts primary issue exposure. Mean lead conditions on the alerts each model matched, so it does not measure a paired 36 s advance. In 2,000 paired, within-profile whole-trace draws (seed 84042), flow minus trend had a score interval of +0.75 to +14.50 and a false-cluster difference of −13 to −1. Against persistence, the hit difference interval was +33 to +47, with +8 to +18 false clusters. No independent-window inference.

| Profile | Episodes | Trend hits | Flow hits | Trend false clusters | Flow false clusters |
|---|---:|---:|---:|---:|---:|
| Steady | 0 | 0 | 0 | 7 | 0 |
| Burst with surprise spike | 22 | 8 | 9 | 11 | 12 |
| Sustained overload | 45 | 28 | 31 | 2 | 1 |

**Why the apparent lead needs caution.** Only issues through 600 s can earn primary credit for the 720–750 s stress spike. Earlier pressure can generate a match by coincidence. In a [post hoc timing check](sensitivity.json) the spike accounted for 5/11 matches for flow and 1/11 for trend. Outside that interval both warned on 35/56 episodes. Across all episodes, the first warning placed the crossing within 30 s of the actual onset only 4 times for flow and 9 for trend. Neither timed any stress match that closely. These checks use the frozen matches and do not change the endpoint or selection.

## Accuracy over the whole horizon

All three models had 1,332/1,332 primary origins scheduled, issued, mature and comparable for every target, both individually and on matched support. Each cell shows MAE / signed bias (forecast minus observed). Delay is a queue-based service proxy. The controller study measures actual simulated submission-to-terminal time separately.

| Model | Queue jobs | Minimum free bytes | Delay ms | Local spend nUSD |
|---|---:|---:|---:|---:|
| Persistence | 3.953 / −3.850 | 2,294,599,176 / +2,238,977,415 | 2,174 / −2,117 | 83,609,610 / −22,554,054 |
| Trend | 4.209 / −2.487 | 2,432,645,938 / +1,802,265,978 | 2,315 / −1,368 | 69,094,094 / −25,331,831 |
| Smooth flow | 4.125 / −3.411 | 2,275,655,532 / +1,892,752,104 | 2,269 / −1,876 | 69,429,173 / −21,449,228 |

Flow improves queue and delay MAE over trend but trails persistence. It has the lowest memory MAE and slightly higher spend MAE than trend. All three underpredict peak queues and overpredict free memory on average. A fluid continuation of recent demand cannot see an abrupt change in arrivals.

| Queue breach in next 300 s | TP | FP | FN | TN | Precision | Recall | False among alerts | FP among negatives | Hits already breached | Hits starting clear |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Persistence | 96 | 8 | 689 | 539 | 92.31% | 12.23% | 7.69% | 1.46% | 96 | 0 |
| Trend | 182 | 22 | 603 | 525 | 89.22% | 23.18% | 10.78% | 4.02% | 96 | 86 |
| Smooth flow | 312 | 33 | 473 | 514 | 90.43% | 39.75% | 9.57% | 6.03% | 94 | 218 |

There were 104 currently breached and 1,228 clear origins. The 785 positive windows overlap. Flow produces more window-level false positives than trend despite fewer distinct false clusters. On matched positive windows, crossing-time MAE was 39.57 s for flow and 35.85 s for trend.

**Drain and intervention.** Each model has 684 additional drain-overlapping windows, excluded from the primary analysis. Flow queue MAE fell to 2.551 jobs while spend MAE rose to 210,130,936 nUSD. Under active v2 decisions, 816/1,332 primary windows had changed allocation and 516 remained comparable. No intervened result enters passive accuracy. Every charge remains in the policy totals. See the [complete metrics](report.json) and [active coverage](../predictive-v2/report.json).

## Selection and reproduction

Both flow variants scored 11.9 on 12 validation traces (12 of 22 hits, 7 false clusters, 165 s mean lead). The predefined tie rule chose smooth. Trend scored 10.9375 and persistence 0. The comparison below reconstructs the passive calibration, selection, and held-out summaries from the compressed samples. Use the [study commands](../predictive-v2/report.md#reproduce) to regenerate all features, immutable issues and outcomes.

```sh
./scripts/with-uv run --frozen python reports/forecast-v2/compare.py
./scripts/with-uv run --frozen python reports/forecast-v2/sensitivity.py | cmp - reports/forecast-v2/sensitivity.json
```

[Manifest](manifest.json) · [Validation](validation.json) · [Calibration](calibration-samples.json.gz) · [Validation samples](validation-samples.json.gz) · [Final samples](samples.json.gz) · [Implementation](../../src/tensorshift/research_v2/forecast.py) · [Scoring](../../src/tensorshift/research_v2/scoring.py)
