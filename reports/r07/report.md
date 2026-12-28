# R07 · Faster alarms, insufficient evidence for a routing trial

**Keep fixed mock-b.** Checking every five seconds shortened mean capped delay by **4.00 s** on sudden injections. The adjusted interval permits a gain as small as 1.35 s, below the registered 2 s margin. The faster observer also produced **9.54 unmatched alarm clusters/hour**, above the limit of four. It could not give 30 seconds of post-change warning before any first surprise crossing. These are passive synthetic observations. No forecasts changed a dispatch.

[Question and registration](protocol.md) · [Power limit](registration.md) · [R05 reconstruction](history.md) · [Timelines](timelines.md) · [All denominators](summary.json) · [Independent audit](audit.json) · [Reproduction and review](verification.md)

## New alarms on surprise injections

We ran 72 independent families with a step increase, 24 per background, and 72 more with gradual ramps. Each family has a matched background-only twin. The workload and clocks of a twin are identical for the two observers. The first new alarm must occur strictly after the hidden change, within 60 s. Four surprise cases on each grid got the 60 s miss penalty. A continuing alarm never starts a new response. Every family had complete follow-up.

| Candidate delay, seconds | 15 s | 5 s | 5 s minus 15 s | 97.5% interval | Nonzero pairs |
|---|---:|---:|---:|---:|---:|
| Surprise | 15.24 | 11.24 | −4.00 | [−6.24, −1.35] | 44/72 |
| Same time on placebo | 56.18 | 55.42 | −0.76 | [−3.31, +1.94] | 8/72 |
| Surprise minus placebo effect | | | −3.24 | [−5.60, −0.75] | 47/72 |
| Gradual | 41.10 | 33.94 | −7.15 | [−10.13, −4.74] | 46/72 |
| Same time on gradual placebo | 57.49 | 54.31 | −3.18 | [−6.18, −0.79] | 9/72 |
| Gradual minus placebo effect | | | −3.97 | [−6.33, −1.53] | 48/72 |

The two confirmatory contrasts were surprise and surprise minus placebo. Their paired bootstrap used 2,400 valid draws each and no invalid draws, whole families within background, equal profile weights and two-sided Bonferroni intervals for 95% joint coverage. Both cleared the support floor of 18 informative families and had nonconstant bounds. **Specificity passed** with an upper bound below zero. **Minimum benefit failed** because −1.35 exceeds −2.00. The placebo-only estimates are sparse. They and the gradual estimates are descriptive. Validation predicted low power under the planning alternatives. The data do not establish equivalence.

The faster schedule won on 43 surprise pairs, tied on 28 and lost on one. Its mean change by background was −7.17 s steady, −1.29 s burst and −3.54 s sustained overload. In the burst stratum the corresponding placebo effect was −1.67 s. The overall result does not guarantee improvement in each background.

| Candidate cohort | Grid | New response / 72 | Active at change | Below / at or above eight at response | Capped median / p90 s | New alarms before / at / after change |
|---|---:|---:|---:|---:|---:|---:|
| Surprise | 15 | 68 | 6 | 26 / 42 | 13 / 21 | 44 / 0 / 90 |
| Surprise | 5 | 68 | 6 | 21 / 47 | 9 / 14 | 65 / 0 / 94 |
| Placebo | 15 | 8 | 6 | 8 / 0 | 60 / 60 | 44 / 0 / 44 |
| Placebo | 5 | 12 | 6 | 12 / 0 | 60 / 60 | 65 / 0 / 56 |
| Gradual | 15 | 64 | 4 | 51 / 13 | 40.5 / 60 | 46 / 0 / 86 |
| Gradual | 5 | 70 | 8 | 62 / 8 | 33 / 50 | 70 / 1 / 93 |
| Gradual placebo | 15 | 7 | 4 | 7 / 0 | 60 / 60 | 46 / 0 / 42 |
| Gradual placebo | 5 | 13 | 8 | 12 / 1 | 60 / 60 | 70 / 1 / 56 |

The last column counts new alarms across the complete primary exposure. The response columns use only the 60 s window. Surprise placebo responses increased from 11.1% to 16.7%. A below-threshold response can follow an earlier short excursion. Only 4 of the 68 five-second responses preceded the very first surprise crossing, and only two still preceded it after the 2 s action delay.

## What could be warned about?

Median elapsed time to the first surprise crossing was **3.0625 s** (maximum 8.772 s), to the first continuous one-second breach 9.5245 s and to the first eligible R05 sampled high 15 s (70 observed). A first surprise excursion lasted a median of 0.243 s. The common offer-rate signal arrived at a median of 2.1935 s. These separate medians should not be subtracted to estimate a paired action window.

The entries below count families with at least one issue leaving **1 / 5 / 10 / 30 seconds** before the first crossing. Each row has 72 injected families. The observable clock uses the first crossing to 12 total offers in a trailing 5 s. It can also fire on ordinary traffic. The action columns subtract two more seconds.

| Cohort and grid | After change | After change and action | From observable signal | From signal and action |
|---|---:|---:|---:|---:|
| Surprise 15 s | 9 / 0 / 0 / 0 | 2 / 0 / 0 / 0 | 4 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Surprise 5 s | 29 / 2 / 0 / 0 | 11 / 0 / 0 / 0 | 8 / 0 / 0 / 0 | 1 / 0 / 0 / 0 |
| Gradual 15 s | 70 / 69 / 66 / 39 | 69 / 69 / 63 / 34 | 43 / 31 / 23 / 6 | 37 / 26 / 20 / 5 |
| Gradual 5 s | 70 / 70 / 70 / 53 | 70 / 70 / 70 / 46 | 60 / 42 / 30 / 6 | 51 / 36 / 27 / 6 |

**Thirty-second verdict.** All 72 surprises were too fast for a strictly post-change warning before the first crossing. Neither observer had a 30 s opportunity before the first one-second breach either. On the later sampled clock each had 10/70 opportunities. The [historical check](history.md) found 8/56 in R05. Those are different cohorts. A scheduled opening alone gives no forecast credit.

The first below-threshold warning 30–300 s ahead owns its episode. Its crossing must be accurate to ±30 s. The next table isolates attributed events after 30 s clear and placebo exclusion. A dash means no feasible denominator.

| Cohort and grid | Accurate from any time / eligible | First matches before / at / after change | Feasible after change | Accurate post-change / eligible | Accurate post-change / feasible |
|---|---:|---:|---:|---:|---:|
| Surprise 15 s | 3/70 | 35 / 0 / 0 | 0/70 | 0/70 | — |
| Surprise 5 s | 1/70 | 42 / 0 / 0 | 0/70 | 0/70 | — |
| Gradual 15 s | 2/64 | 33 / 0 / 1 | 37/64 | 0/64 | 0/37 |
| Gradual 5 s | 6/64 | 47 / 0 / 1 | 49/64 | 1/64 | 1/49 |

The one accurate post-change gradual warning preceded the first additional arrival and appeared identically on the placebo. [The timeline](timelines.md) explains why that is a coincidence. Gradual warnings were possible, with only six of 64 attributed episodes on each grid still feasible from the observable signal. There is no demonstrated causal advance-warning skill.

Across all eligible shock-twin events the candidate timed 4/116 and 3/116 surprise, 4/104 and 7/104 gradual, in 15 s then 5 s order. The corresponding background subsets gave 1/46 and 2/46, 2/40 and 1/40. All placebo events gave 1/52 and 4/52, 0/49 and 0/49. The summary retains time-feasible counts including pre-change matches, lead distributions and reaction censoring. New event labels are common to both grids.

## Cost of additional alarms

Each class contributed 21.6 hours of primary exposure across both twins. Raw positives count repeated issues, including current breaches. Clusters join unmatched below-threshold positives separated by at most 30 s. A current-only detector cannot make an advance alert under this definition.

| Candidate cohort and grid | Positive issues / scheduled | Raw/h | Positive duty / time latched | Unmatched clusters/h | Drain positives / scheduled |
|---|---:|---:|---:|---:|---:|
| Surprise 15 | 786/2592 | 72.78 | 30.32% / 33.68% | 9.91 | 505/1440 |
| Surprise 5 | 2326/7776 | 215.37 | 29.91% / 34.88% | 9.07 | 1525/4320 |
| Placebo 15 | 379/2592 | 35.09 | 14.62% / 16.09% | 8.98 | 505/1440 |
| Placebo 5 | 1110/7776 | 102.78 | 14.27% / 17.71% | 10.00 | 1525/4320 |
| Gradual 15 | 902/2592 | 83.52 | 34.80% / 37.81% | 13.06 | 492/1440 |
| Gradual 5 | 2678/7776 | 247.96 | 34.44% / 39.69% | 10.93 | 1496/4320 |
| Gradual placebo 15 | 432/2592 | 40.00 | 16.67% / 18.25% | 8.89 | 491/1440 |
| Gradual placebo 5 | 1251/7776 | 115.83 | 16.09% / 19.87% | 10.19 | 1492/4320 |

The unchanged surprise prefixes (21,937 s) had 8.37 and 10.01 clusters/h. Gradual prefixes (21,802 s) had 7.43 and 9.41. All models had 100% scheduled coverage. No drain window entered the delay or burden decision.

| Detector | Surprise delay 15 / 5 s | Surprise misses 15 / 5 | Pooled false/h 15 / 5 | Gradual delay 15 / 5 s | Gradual misses 15 / 5 | Pooled false/h 15 / 5 |
|---|---:|---:|---:|---:|---:|---:|
| dual-2-4-4 | 15.24 / 11.24 | 4 / 4 | 9.44 / 9.54 | 41.10 / 33.94 | 8 / 2 | 10.97 / 10.56 |
| trend-v1 | 9.60 / 5.96 | 1 / 2 | 7.36 / 10.23 | 38.47 / 30.61 | 4 / 2 | 8.15 / 11.11 |
| flow-smooth-v2 | 15.94 / 9.83 | 0 / 0 | 7.22 / 6.02 | 50.25 / 45.51 | 19 / 6 | 8.56 / 6.81 |
| persistence-v1 | 18.72 / 8.17 | 2 / 0 | 0 / 0 | 54.54 / 50.86 | 44 / 29 | 0 / 0 |
| Current only | 18.72 / 8.17 | 2 / 0 | 0 / 0 | 54.54 / 50.86 | 44 / 29 | 0 / 0 |

The five-second current-only detector responded sooner than the candidate on average in surprise cases. Trend was faster still, with a higher alarm burden. These descriptive controls were frozen. None was selected after inspection.

Both candidate grids exceeded the 4/h cap and same-grid flow +1/h in each class. Pooled surprise counts changed from 204 to 206 clusters, +0.093/h [−0.88, +1.06]. Gradual counts changed from 237 to 228, −0.417/h [−1.44, +0.69]. Both met the direct point guard of at most +0.5/h. The uncertainty still allows larger regressions.

## Local overhead and work

Five isolated processes per cadence replayed identical calibration ledgers, alternating order. Entries give medians [minimum, maximum] per simulated hour except peak process memory. [Raw timings](overhead.json) are outside the deterministic manifest.

| Measure | 15 s | 5 s | Ratio |
|---|---:|---:|---:|
| Forecasts across four models | 912 | 2,704 | 2.96 |
| CPU seconds | 0.04913 [0.04889, 0.04957] | 0.15673 [0.15514, 0.15787] | 3.19 |
| Wall seconds | 0.04915 [0.04891, 0.04959] | 0.15678 [0.15523, 0.15796] | 3.19 |
| Telemetry bytes, deterministic | 37,897.33 | 110,636.67 | 2.92 |
| Peak RSS, MiB | 39.23 [39.11, 39.30] | 40.20 [40.19, 40.27] | 1.02 |

Median ratios passed limits of 4 for CPU, wall and telemetry, 2 for peak RSS. The measurement includes all four research estimators, observer checks and serialization. RSS includes runtime and reference data. This is a local arm64 replay, with no inference about production overhead, energy or monetary savings.

The [independent replay](audit.json) checked 367,462 offers, 356,080 attempts, 11,382 refusals and 402,042,000,000 simulated nUSD. There were 69,120 telemetry samples and 325,440 model/queue results, including initialization and drain. All 11,835 paired prefix comparisons matched. Of 52,013 excursions, 2,752 lasted one second and none lasted 15 s. No extra inference, billing or allocation occurred for the observers.

## Reproduce from the checkout

Use the frozen environment and checked-in evidence. The command creates a new directory, simulates every family once, runs the independent audit and checks the full manifest. The same seeds confer no additional sample size.

```sh
d="$(mktemp -d runs/r07.XXXXXXXX)"
./scripts/with-uv run --frozen python -m research.r07 reproduce --output "$d/replay"
./scripts/with-uv run --frozen python -m research.r07 audit --output "$d/replay"
```

[Source archive](source.zip) · [Input inventory](inputs.sha256) · [Freeze](freeze.json) · [Manifest](manifest.json) · [First raw run](../../runs/r07-r08-check.fGi2N5zE/final/) · [Local agent study](../r08/report.md)
