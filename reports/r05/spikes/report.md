# TS-084 · First-warning timing on passive Reactive histories

Validation chose **dual-2-4-4**. Across 120 independent pairs, every twin generated one passive trajectory with no extra sends. The [protocol](protocol.md) fixes attribution, support, timing and multiplicity. Values are synthetic. No measured energy, invoice or savings result.

An advance hit is the first below-threshold warning 30–300 s before a new episode. A timed success must also project onset within ±30 s. All eligible episodes count. Signed error is predicted minus actual onset. A dash denotes no observation.

## Gradual · NOT_SUPPORTED

20 pairs per background, 55 attributed onsets. Of these, 1 left no scheduled issue strictly after the demand change with at least 30 s of lead. Every forecast through the change matched the paired control.

| Estimator | Accurate / onsets | Advance hits | Misses | Hit source before / at / after change | Mean lead s | Mean signed error s |
|---|---:|---:|---:|---:|---:|---:|
| persistence-v1 | 0/55 | 0 | 55 | 0 / 0 / 0 | — | — |
| trend-v1 | 15/55 | 38 | 17 | 21 / 1 / 16 | 134.61 | -102.24 |
| flow-smooth-v2 | 10/55 | 31 | 24 | 19 / 0 / 12 | 159.68 | -144.68 |
| dual-2-4-4 | 13/55 | 45 | 10 | 27 / 0 / 18 | 154.00 | -97.00 |

| Candidate minus control | pp | 95% pp | Adjusted 98.75% pp | Valid / missing | Discordant pairs | Support | ≥5 pp | Lower >0 |
|---|---:|---:|---:|---:|---:|---|---|---|
| persistence-v1 | 23.64 | 14.04 to 34.48 | 10.53 to 37.50 | 2400 / 0 | 13 | True | True | True |
| trend-v1 | -3.64 | -15.69 to 7.55 | -18.97 to 11.54 | 2400 / 0 | 12 | True | False | False |
| flow-smooth-v2 | 5.45 | -5.36 to 15.79 | -7.41 to 18.52 | 2400 / 0 | 9 | True | True | False |

Candidate false clusters per hour over both twins 7.84 (limit 4), excess over flow 1.57 (limit 1). Guard passed = False. Persistence is descriptive. Sparse or constant primary contrasts are inconclusive even with valid resamples.

| Full trajectory | Estimator | Hits / events | Accurate | Precision | Recall | False clusters/h | Mean reaction s from onset (observed / censored / absent) | Mean reaction s from change (n) | Pre-change coincidences / accurate vs same shock onset |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| shock | persistence-v1 | 0/108 | 0 | — | 0.00 | 0.00 | 0.00 (105 / 3 / 0) | 62.15 (59) | 0 / 0 |
| shock | trend-v1 | 61/108 | 21 | 0.50 | 0.56 | 6.49 | 0.00 (105 / 3 / 0) | 38.22 (60) | 21 / 0 |
| shock | flow-smooth-v2 | 55/108 | 12 | 0.39 | 0.51 | 9.41 | 1.43 (105 / 3 / 0) | 48.47 (60) | 19 / 0 |
| shock | dual-2-4-4 | 71/108 | 16 | 0.43 | 0.66 | 10.05 | 0.86 (105 / 3 / 0) | 34.47 (60) | 27 / 1 |
| placebo | persistence-v1 | 0/69 | 0 | — | 0.00 | 0.00 | 0.00 (66 / 3 / 0) | 91.00 (10) | 0 / 0 |
| placebo | trend-v1 | 37/69 | 11 | 0.46 | 0.54 | 4.76 | 0.00 (66 / 3 / 0) | 61.59 (17) | 21 / 0 |
| placebo | flow-smooth-v2 | 30/69 | 6 | 0.51 | 0.43 | 3.14 | 1.36 (66 / 3 / 0) | 73.50 (14) | 19 / 0 |
| placebo | dual-2-4-4 | 36/69 | 10 | 0.41 | 0.52 | 5.62 | 1.14 (66 / 3 / 0) | 68.00 (22) | 27 / 1 |

| Shared timed hits on attributed episodes | n | Median absolute s candidate / control | p90 absolute s candidate / control |
|---|---:|---:|---:|
| persistence-v1 | 0 | — / — | — / — |
| trend-v1 | 35 | 75.00 / 90.00 | 240.00 / 255.00 |
| flow-smooth-v2 | 31 | 195.00 / 195.00 | 255.00 / 255.00 |

Other shock-twin background episodes 53, including 26 candidate warnings and 3 accurate first warnings. See [summary](summary.json) for each profile, full counts, paired intervals, signed errors, current overload and censoring support.

## Surprise · INCONCLUSIVE

20 pairs per background, 56 attributed onsets. Of these, 48 left no scheduled issue strictly after the demand change with at least 30 s of lead. Every forecast through the change matched the paired control.

| Estimator | Accurate / onsets | Advance hits | Misses | Hit source before / at / after change | Mean lead s | Mean signed error s |
|---|---:|---:|---:|---:|---:|---:|
| persistence-v1 | 0/56 | 0 | 56 | 0 / 0 / 0 | — | — |
| trend-v1 | 11/56 | 29 | 27 | 22 / 0 / 7 | 158.28 | -130.34 |
| flow-smooth-v2 | 2/56 | 21 | 35 | 19 / 0 / 2 | 212.14 | -197.14 |
| dual-2-4-4 | 2/56 | 31 | 25 | 29 / 0 / 2 | 210.00 | -165.00 |

| Candidate minus control | pp | 95% pp | Adjusted 98.75% pp | Valid / missing | Discordant pairs | Support | ≥5 pp | Lower >0 |
|---|---:|---:|---:|---:|---:|---|---|---|
| persistence-v1 | 3.57 | 0.00 to 8.93 | 0.00 to 10.71 | 2400 / 0 | 2 | False | False | False |
| trend-v1 | -16.07 | -25.93 to -7.14 | -28.57 to -5.17 | 2400 / 0 | 9 | True | False | False |
| flow-smooth-v2 | 0.00 | 0.00 to 0.00 | 0.00 to 0.00 | 2400 / 0 | 0 | False | False | False |

Candidate false clusters per hour over both twins 6.86 (limit 4), excess over flow 1.68 (limit 1). Guard passed = False. Persistence is descriptive. Sparse or constant primary contrasts are inconclusive even with valid resamples.

| Full trajectory | Estimator | Hits / events | Accurate | Precision | Recall | False clusters/h | Mean reaction s from onset (observed / censored / absent) | Mean reaction s from change (n) | Pre-change coincidences / accurate vs same shock onset |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| shock | persistence-v1 | 0/130 | 0 | — | 0.00 | 0.00 | 0.00 (129 / 1 / 0) | 15.51 (59) | 0 / 0 |
| shock | trend-v1 | 63/130 | 15 | 0.57 | 0.48 | 5.19 | 0.00 (129 / 1 / 0) | 9.00 (60) | 22 / 4 |
| shock | flow-smooth-v2 | 58/130 | 3 | 0.47 | 0.45 | 7.03 | 1.63 (129 / 1 / 0) | 14.50 (60) | 19 / 0 |
| shock | dual-2-4-4 | 72/130 | 4 | 0.50 | 0.55 | 7.89 | 1.28 (129 / 1 / 0) | 13.00 (60) | 29 / 0 |
| placebo | persistence-v1 | 0/79 | 0 | — | 0.00 | 0.00 | 0.00 (78 / 1 / 0) | 7.50 (2) | 0 / 0 |
| placebo | trend-v1 | 37/79 | 6 | 0.49 | 0.47 | 4.11 | 0.00 (78 / 1 / 0) | 31.83 (6) | 22 / 4 |
| placebo | flow-smooth-v2 | 34/79 | 5 | 0.52 | 0.43 | 3.35 | 0.77 (78 / 1 / 0) | 36.60 (5) | 19 / 0 |
| placebo | dual-2-4-4 | 41/79 | 9 | 0.43 | 0.52 | 5.84 | 0.96 (78 / 1 / 0) | 40.82 (11) | 29 / 0 |

| Shared timed hits on attributed episodes | n | Median absolute s candidate / control | p90 absolute s candidate / control |
|---|---:|---:|---:|
| persistence-v1 | 0 | — / — | — / — |
| trend-v1 | 21 | 195.00 / 195.00 | 270.00 / 270.00 |
| flow-smooth-v2 | 21 | 195.00 / 195.00 | 270.00 / 270.00 |

Other shock-twin background episodes 74, including 41 candidate warnings and 2 accurate first warnings. See [summary](summary.json) for each profile, full counts, paired intervals, signed errors, current overload and censoring support.

## Unchanged conditions and realized work

| Period | Estimator | Queue comparable / scheduled | Queue MAE jobs | Memory MAE bytes | Local spend MAE nUSD |
|---|---|---:|---:|---:|---:|
| primary | persistence-v1 | 8880/8880 | 4.01 | 2344154940.43 | 92679729.73 |
| primary | trend-v1 | 8880/8880 | 4.52 | 2499533121.04 | 75710510.45 |
| primary | flow-smooth-v2 | 8880/8880 | 4.36 | 2409268676.04 | 80016214.42 |
| primary | dual-2-4-4 | 8880/8880 | 4.34 | 2434177551.68 | 82201370.45 |
| drain | persistence-v1 | 4560/4560 | 1.56 | 1009576331.23 | 196726973.68 |
| drain | trend-v1 | 4560/4560 | 2.03 | 1453554447.27 | 192430336.57 |
| drain | flow-smooth-v2 | 4560/4560 | 1.49 | 884070982.06 | 193717897.57 |
| drain | dual-2-4-4 | 4560/4560 | 1.56 | 944468959.66 | 195722512.81 |

| Cohort | Offered | Attempts | Refused | Timely verified | All simulated nUSD |
|---|---:|---:|---:|---:|---:|
| gradual_shock | 84404 | 80977 | 3427 | 78221 | 94626000000 |
| gradual_placebo | 70043 | 68575 | 1468 | 66118 | 74561000000 |
| surprise_shock | 82185 | 78989 | 3196 | 76384 | 92128000000 |
| surprise_placebo | 69893 | 68451 | 1442 | 66107 | 74479000000 |

Pre-change guesses on identical prefixes may coincide with later events in either twin. Forecasts at or after queue onset receive no advance credit for that episode. A delay of zero means detection on the onset grid. Reaction coverage includes 615–885 s drain-overlap issues. Censoring means the full 60 s reaction window was unavailable with no reaction observed. Drain-overlap errors and already-breached states cannot improve the primary decision. Keep fixed mock-b.
