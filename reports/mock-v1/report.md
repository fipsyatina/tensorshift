# Synthetic policy evaluation

All charges are simulated. Durations use the mock clock. Active policy remains fixed mock-b.

## Calibration

| Policy | Stratum | Jobs | Attempts | Denied | Fallback | Verified | Coverage | All p95 ms | Success p95 ms | Known nUSD | Unresolved | nUSD per success |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mock-a | all | 200 | 200 | 0 | 0 | 190 | 1.0 | 77 | 77 | 600000000 | 0 | 3157894.737 |
| mock-a | single | 100 | 100 | 0 | 0 | 96 | 1.0 | 79 | 79 | 300000000 | 0 | 3125000.0 |
| mock-a | multi | 100 | 100 | 0 | 0 | 94 | 1.0 | 75 | 76 | 300000000 | 0 | 3191489.362 |
| mock-b | all | 200 | 200 | 0 | 0 | 198 | 1.0 | 77 | 77 | 2000000000 | 0 | 10101010.101 |
| mock-b | single | 100 | 100 | 0 | 0 | 99 | 1.0 | 77 | 77 | 1000000000 | 0 | 10101010.101 |
| mock-b | multi | 100 | 100 | 0 | 0 | 99 | 1.0 | 77 | 77 | 1000000000 | 0 | 10101010.101 |

Collection cost for calibration is 2,600,000,000 synthetic nUSD.

## Validation

| Policy | Stratum | Jobs | Attempts | Denied | Fallback | Verified | Coverage | All p95 ms | Success p95 ms | Known nUSD | Unresolved | nUSD per success |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| adaptive | all | 100 | 101 | 0 | 1 | 98 | 1.0 | 78 | 79 | 660000000 | 0 | 6734693.878 |
| adaptive | single | 50 | 51 | 0 | 1 | 48 | 1.0 | 78 | 78 | 160000000 | 0 | 3333333.333 |
| adaptive | multi | 50 | 50 | 0 | 0 | 50 | 1.0 | 79 | 79 | 500000000 | 0 | 10000000.0 |
| cheapest | all | 100 | 102 | 0 | 2 | 97 | 1.0 | 77 | 78 | 320000000 | 0 | 3298969.072 |
| cheapest | single | 50 | 51 | 0 | 1 | 48 | 1.0 | 78 | 78 | 160000000 | 0 | 3333333.333 |
| cheapest | multi | 50 | 51 | 0 | 1 | 49 | 1.0 | 77 | 77 | 160000000 | 0 | 3265306.122 |
| fixed | all | 100 | 100 | 0 | 0 | 100 | 1.0 | 77 | 77 | 1000000000 | 0 | 10000000.0 |
| fixed | single | 50 | 50 | 0 | 0 | 50 | 1.0 | 77 | 77 | 500000000 | 0 | 10000000.0 |
| fixed | multi | 50 | 50 | 0 | 0 | 50 | 1.0 | 79 | 79 | 500000000 | 0 | 10000000.0 |

Collection cost for validation is 1,980,000,000 synthetic nUSD.

## Test

| Policy | Stratum | Jobs | Attempts | Denied | Fallback | Verified | Coverage | All p95 ms | Success p95 ms | Known nUSD | Unresolved | nUSD per success |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| adaptive | all | 200 | 201 | 0 | 1 | 194 | 1.0 | 78 | 78 | 1310000000 | 0 | 6752577.32 |
| adaptive | single | 100 | 101 | 0 | 1 | 98 | 1.0 | 79 | 79 | 310000000 | 0 | 3163265.306 |
| adaptive | multi | 100 | 100 | 0 | 0 | 96 | 1.0 | 78 | 78 | 1000000000 | 0 | 10416666.667 |
| cheapest | all | 200 | 204 | 0 | 4 | 193 | 1.0 | 79 | 79 | 640000000 | 0 | 3316062.176 |
| cheapest | single | 100 | 101 | 0 | 1 | 98 | 1.0 | 79 | 79 | 310000000 | 0 | 3163265.306 |
| cheapest | multi | 100 | 103 | 0 | 3 | 95 | 1.0 | 79 | 79 | 330000000 | 0 | 3473684.211 |
| fixed | all | 200 | 203 | 0 | 3 | 198 | 1.0 | 78 | 78 | 2009000000 | 0 | 10146464.646 |
| fixed | single | 100 | 101 | 0 | 1 | 100 | 1.0 | 78 | 78 | 1003000000 | 0 | 10030000.0 |
| fixed | multi | 100 | 102 | 0 | 2 | 98 | 1.0 | 78 | 78 | 1006000000 | 0 | 10265306.122 |

Collection cost for test is 3,959,000,000 synthetic nUSD.

## Adaptive minus comparator

Paired 95% intervals from 2,000 within-stratum resamples. Success is a fraction. Cost is synthetic nUSD per verified result.

| Contrast | Observed | Lower | Upper | Undefined replicates |
|---|---:|---:|---:|---:|
| success_minus_fixed | -0.02 | -0.04 | -0.005 | 0 |
| nusd_minus_fixed | -3393887.3269 | -3533662.9497 | -3214247.7406 | 0 |
| nusd_minus_cheapest | 3436515.1434 | 3193499.6221 | 3654943.2145 | 0 |
| nusd_minus_cheaper_eligible | 3436515.1434 | 3193499.6221 | 3654943.2145 | 0 |

Eligible baselines include fixed, cheapest.
Recommendation is retain_fixed.
Failed gates include quality_lower_bound, cost_upper_bound.
These results describe a seeded failure model and a simulated clock. They do not measure production reliability or savings.

