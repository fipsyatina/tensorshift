# Five-minute passive forecast study

Synthetic one-pool telemetry, no routing action. Each count refers to overlapping windows. A negative change in MAE favors trend. No estimate here measures policy savings.

| Period | Target | Comparable / scheduled | Persistence MAE | Trend MAE | Change | Trend bias |
|---|---|---:|---:|---:|---:|---:|
| calibration | Queue (jobs) | 51 / 54 | 8.47 | 8.90 | 0.43 | -7.02 |
| calibration | Headroom (bytes) | 46 / 54 | 1,440,401,497.04 | 1,524,663,696.70 | 84,262,199.65 | 1,180,981,515.13 |
| calibration | Spend (nUSD) | 48 / 54 | 3,145,833.33 | 2,469,444.42 | -676,388.92 | -574,999.71 |
| calibration | Delay (ms) | 51 / 54 | 7,200.00 | 7,566.67 | 366.67 | -5,966.67 |
| validation | Queue (jobs) | 51 / 54 | 8.04 | 8.67 | 0.63 | -6.35 |
| validation | Headroom (bytes) | 46 / 54 | 1,362,100,224.00 | 1,376,210,409.74 | 14,110,185.74 | 1,137,499,803.83 |
| validation | Spend (nUSD) | 48 / 54 | 3,508,333.33 | 2,586,111.10 | -922,222.23 | -227,777.48 |
| validation | Delay (ms) | 51 / 54 | 6,833.33 | 7,366.67 | 533.33 | -5,400.00 |
| test | Queue (jobs) | 51 / 54 | 8.55 | 9.25 | 0.71 | -6.71 |
| test | Headroom (bytes) | 46 / 54 | 1,442,293,492.87 | 1,412,739,606.26 | -29,553,886.61 | 1,189,005,401.04 |
| test | Spend (nUSD) | 48 / 54 | 3,691,666.67 | 2,638,888.88 | -1,052,777.79 | -372,221.88 |
| test | Delay (ms) | 51 / 54 | 7,266.67 | 7,866.67 | 600.00 | -5,700.00 |

## Trend alerts

| Period | Event | TP | FP | FN | TN | Precision | Recall | Lead seconds | Crossing MAE seconds |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| calibration | queue | 3 | 0 | 19 | 29 | 1.0 | 0.136 | 15.0 | 0.0 |
| calibration | memory | 3 | 0 | 19 | 24 | 1.0 | 0.136 | 15.0 | 0.0 |
| calibration | latency | 3 | 0 | 19 | 29 | 1.0 | 0.136 | undefined | undefined |
| validation | queue | 3 | 1 | 19 | 28 | 0.75 | 0.136 | 15.0 | 0.0 |
| validation | memory | 3 | 0 | 18 | 25 | 1.0 | 0.143 | 15.0 | 0.0 |
| validation | latency | 3 | 0 | 19 | 29 | 1.0 | 0.136 | undefined | undefined |
| test | queue | 3 | 0 | 19 | 29 | 1.0 | 0.136 | 15.0 | 0.0 |
| test | memory | 3 | 0 | 19 | 24 | 1.0 | 0.136 | 15.0 | 0.0 |
| test | latency | 3 | 0 | 19 | 29 | 1.0 | 0.136 | undefined | undefined |

Lead and crossing errors use matched queue and memory alerts only. Delay uses a separate deadline flag. See [full results](report.json) for both models, missing buckets, delayed receipts, abstentions, false-positive rates and comparison counts.

Reproduce with `python -m tensorshift.forecasting.study --output runs/forecast-v1`. See [frozen protocol](protocol.md) for units, eligibility and limits.
