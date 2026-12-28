# A faster answer at higher simulated cost

**Keep fixed mock-b.** The 300-second projection failed the cost gate in all three workloads. In the equal-profile mixture the predictive router returned 2.016 percentage points more timely, correct answers (paired 95% interval +1.849 to +2.180 pp), while raising synthetic cost per such answer by 182,275 nUSD (95% interval +168,941 to +195,388). Its denial rate fell by 1.832 percentage points. Neither measured device cost nor external billing was part of this test.

| Independent repetitions × 12 per profile | Added nUSD per timely correct order | Paired 95% interval |
|---|---:|---:|
| Steady | +70,433 | +37,048 to +100,670 |
| Burst | +136,643 | +114,608 to +158,638 |
| Overload | +336,266 | +326,972 to +346,699 |

| Equal profile weights | Reactive | Predictive |
|---|---:|---:|
| Cost per success, synthetic nUSD | 1,149,302 | 1,331,578 |
| Timely verified / offered | 94.09% | 96.11% |
| Denied / offered | 2.71% | 0.88% |
| All-job p95, ms | 4,867 | 4,221 |
| Timely verified p95, ms | 4,870 | 4,231 |
| Unweighted successful jobs / submitted | 31,828 / 34,047 | 32,696 / 34,047 |
| Raw known spend, nUSD | 37,493,000,000 | 45,867,000,000 |

10,997 choices in predictive runs diverted eligible new work from the cheapest Mac profile. This reduced waiting and left capacity for private work. It also exposed more jobs to the higher synthetic price of a remote placement. That mechanism depends on the specified queue, calibration, privacy mix and price model. There is no physical GPU or API measurement here. Energy coverage is zero and joules per success are unknown. See the [separate local measurement](../hardware-v1/README.md).

## Forecast evidence

On unchanged reactive trajectories, 1,332 of 1,404 scheduled windows were comparable. Queue MAE was 2.99 jobs, with 228 hits, 42 false alarms, 326 misses and 736 true negatives. In the predictive arm 972 mature windows included an intervention. Only 360 were comparable. Quiet periods after diversion cannot demonstrate forecast accuracy. [R02](../forecast-v1/report.md) measures the estimator on an independent clock series.

## Audit

[Protocol](protocol.md) frozen at 04f1302. Code frozen at 523accb. [Manifest](manifest.json), [run and stratum totals](runs.json), [full comparisons and coverage](report.json), [passive replay](shadow.json), [manual rollback](rollback.md). Gzipped JSON Lines retain synthetic arrivals, job decisions with receipt totals, signals, issued snapshots and mature outcomes keyed by run. All 144 policy runs share only exogenous inputs with their paired arms. Raw calibration collection is separate. The 136,188 submissions include 27,644 private jobs, 14,119 denials and 118,592 timely exact results. Attempt cost is 220,227,000,000 synthetic nUSD including failures. Unknown charges and observed privacy or budget violations were zero.

Run from the root with the installed command. The first command performs a new deterministic simulation, the second recomputes intervals from the archived runs without inference.

```sh
tensorshift bench --suite predictive
python reports/predictive-v1/compare.py
cmp runs/predictive-v1/report.json reports/predictive-v1/report.json
```
