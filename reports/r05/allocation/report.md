# R05 · Reassigning existing GPU slots

**Fixed spend — NOT_SUPPORTED.** Relative to waiting alone, the change in timely correctness was 0.0036 [-0.0076, 0.0144] percentage points (paired 95% interval). Of 1,162 exchanges, 23 job verdicts changed. Multi-item orders gained 13 correct answers and singles lost 10.

**Modeled savings — NOT_SUPPORTED.** Relative to immediate Reactive, the complete policy changed simulated cost by 209.76 [-345.03, 728.44] nUSD per timely verified success. Its all-job p95 changed by 155 [150, 159] ms.

All results use simulation. There were no real GPU, provider or local model calls. Joules and invoices remain unknown. Keep fixed mock-b.

## TS-082 · Frozen choice

Validation compared 0 ms → 1 swap, 50 ms → 63 swaps, 100 ms → 124 swaps, 250 ms → 232 swaps. The [selection](selection.json) chose 250 ms. Fresh matched calibration estimated 0.01150 additional correct jobs per pair and cost 56,000,000,000 synthetic nUSD separately. The R04 route calibration remained unchanged.

The [protocol](protocol.md) yielded 20 independent repeats per profile from the variance requirement (20), informative-trace requirement (6) and discordance requirement (12). Validation implied about 34.8 changed job verdicts at this size.

## TS-083 · Complete trajectories

Counts and total charges are raw. Rates, all-job p95 and cost per success give equal mass to each workload before division. All paid failures and refusals count. A dash denotes undefined.

| Arm | Offers | Mac | GPU | API | Denied | Paid errors | Timely | All nUSD | Timely % | p95 ms | nUSD/success |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| reactive | 79,275 | 67,433 | 9,405 | 0 | 2,437 | 2,526 | 74,312 | 86,243,000,000 | 94.1476 | 4854 | 1,141,938.59 |
| wait | 79,275 | 67,412 | 9,420 | 0 | 2,443 | 2,525 | 74,307 | 86,252,000,000 | 94.1410 | 5016 | 1,142,191.74 |
| swap | 79,275 | 67,412 | 9,420 | 0 | 2,443 | 2,522 | 74,310 | 86,252,000,000 | 94.1446 | 5009 | 1,142,148.34 |
| v2 | 79,275 | 67,418 | 9,970 | 0 | 1,887 | 2,541 | 74,847 | 87,358,000,000 | 94.6880 | 4772 | 1,147,343.60 |
| v2_wait | 79,275 | 67,398 | 9,899 | 0 | 1,978 | 2,533 | 74,764 | 87,196,000,000 | 94.6109 | 4947 | 1,146,725.82 |
| v2_swap | 79,275 | 67,398 | 9,899 | 0 | 1,978 | 2,530 | 74,767 | 87,196,000,000 | 94.6141 | 4940 | 1,146,687.26 |
| disabled | 79,275 | 67,432 | 9,433 | 0 | 2,410 | 2,526 | 74,339 | 86,298,000,000 | 94.1834 | 4850 | 1,142,278.41 |
| local | 79,275 | 67,433 | 0 | 0 | 11,842 | 2,356 | 65,077 | 67,433,000,000 | 84.1987 | 4854 | 1,036,095.39 |
| api_only | 79,275 | 0 | 0 | 63,253 | 16,022 | 969 | 62,284 | 253,012,000,000 | 78.5188 | 259 | 4,062,363.39 |

### Opportunity and reconciliation

A co-present slot has at least one public multi-item Mac order at the same flush. Feasible pairs also require unique partners, positive calibrated benefit and exact sequential replay. Discretionary swaps use v2 slots where Mac remained eligible. A mismatch includes changed private placements or outcomes, charges, targets, slot times, forecast inputs or denials.

| Policy | Profile | GPU necessary / discretionary | Public singles | Co-present | Feasible | Swaps (discretionary) | Single losses / multi gains | Traces without swaps | Unequal traces | Δ nUSD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| swap | mix | 9420 / 0 | 4799 | 1317 | 1162 | 1162 (0) | 10 / 13 | 20 | 0 | 0 |
| swap | steady | 0 / 0 | 0 | 0 | 0 | 0 (0) | 0 / 0 | 20 | 0 | 0 |
| swap | burst | 3562 / 0 | 1841 | 470 | 390 | 390 (0) | 4 / 6 | 0 | 0 | 0 |
| swap | overload | 5858 / 0 | 2958 | 847 | 772 | 772 (0) | 6 / 7 | 0 | 0 | 0 |
| v2_swap | mix | 7632 / 2267 | 5027 | 1417 | 1266 | 1266 (348) | 11 / 14 | 20 | 0 | 0 |
| v2_swap | steady | 0 / 0 | 0 | 0 | 0 | 0 (0) | 0 / 0 | 20 | 0 | 0 |
| v2_swap | burst | 3185 / 493 | 1890 | 471 | 393 | 393 (75) | 4 / 5 | 0 | 0 | 0 |
| v2_swap | overload | 4447 / 1774 | 3137 | 946 | 873 | 873 (273) | 7 / 9 | 0 | 0 | 0 |

### Paired differences

Candidate minus reference with paired 95% percentile intervals over 2,000 resamples. Rate differences are percentage points. The last column gives the minimum valid and maximum missing draw counts across these four endpoints. Constant intervals are descriptive. The v2 transfer and controls do not select policy.

| Contrast | Timely pp | Denied pp | nUSD/success | All-job p95 ms | Valid / missing |
|---|---:|---:|---:|---:|---:|
| swap-wait | 0.0036 [-0.0076, 0.0144] | 0.0000 [0.0000, 0.0000] | -43.40 [-176.65, 91.70] | -7 [-10, -6] | 2000 / 0 |
| wait-reactive | -0.0066 [-0.0615, 0.0511] | 0.0048 [-0.0468, 0.0570] | 253.16 [-301.57, 792.00] | 162 [158, 167] | 2000 / 0 |
| swap-reactive | -0.0030 [-0.0590, 0.0551] | 0.0048 [-0.0468, 0.0570] | 209.76 [-345.03, 728.44] | 155 [150, 159] | 2000 / 0 |
| v2_swap-v2_wait | 0.0032 [-0.0060, 0.0127] | 0.0000 [0.0000, 0.0000] | -38.56 [-154.26, 72.59] | -7 [-8, -5] | 2000 / 0 |
| v2_wait-v2 | -0.0771 [-0.1412, -0.0125] | 0.0853 [0.0275, 0.1463] | -617.77 [-1,218.22, -26.48] | 175 [169, 182] | 2000 / 0 |
| v2_swap-v2 | -0.0739 [-0.1408, -0.0090] | 0.0853 [0.0275, 0.1463] | -656.33 [-1,287.90, -34.72] | 168 [162, 176] | 2000 / 0 |
| v2-disabled | 0.5046 [0.4582, 0.5472] | -0.5197 [-0.5600, -0.4796] | 5,065.19 [4,641.93, 5,491.95] | -78 [-83, -74] | 2000 / 0 |
| local-reactive | -9.9489 [-10.3254, -9.5779] | 10.1364 [9.7608, 10.5116] | -105,843.20 [-109,786.66, -101,864.58] | 0 [0, 0] | 2000 / 0 |
| api_only-reactive | -15.6288 [-15.8999, -15.3561] | 17.6314 [17.3569, 17.8876] | 2,920,424.80 [2,914,994.87, 2,925,770.47] | -4,595 [-4,602, -4,589] | 2000 / 0 |

### Subgroups and denial guard

Each item or privacy group overlaps the other grouping. Read each row separately.

| Profile | Group | Timely % immediate / wait / swap | Denied % immediate / wait / swap | Timely count wait / swap |
|---|---|---:|---:|---:|
| mix | all | 94.1476 / 94.1410 / 94.1446 | 2.6256 / 2.6304 / 2.6304 | 74307 / 74310 |
| mix | single | 95.5132 / 95.4779 / 95.4563 | 2.6417 / 2.6728 / 2.6728 | 37893 / 37883 |
| mix | multi | 92.7636 / 92.7861 / 92.8152 | 2.6093 / 2.5875 / 2.5875 | 36414 / 36427 |
| mix | private | 84.1348 / 84.1040 / 84.1040 | 12.9615 / 12.9851 / 12.9851 | 13125 / 13125 |
| mix | public | 96.6912 / 96.6907 / 96.6952 | 0.0000 / 0.0000 / 0.0000 | 61182 / 61185 |
| steady | all | 96.5847 / 96.5847 / 96.5847 | 0.0000 / 0.0000 / 0.0000 | 17590 / 17590 |
| steady | single | 98.1259 / 98.1259 / 98.1259 | 0.0000 / 0.0000 / 0.0000 | 9058 / 9058 |
| steady | multi | 95.0006 / 95.0006 / 95.0006 | 0.0000 / 0.0000 / 0.0000 | 8532 / 8532 |
| steady | private | 96.5415 / 96.5415 / 96.5415 | 0.0000 / 0.0000 / 0.0000 | 3573 / 3573 |
| steady | public | 96.5957 / 96.5957 / 96.5957 | 0.0000 / 0.0000 / 0.0000 | 14017 / 14017 |
| burst | all | 93.1466 / 93.1267 / 93.1347 | 3.6393 / 3.6313 / 3.6313 | 23440 / 23442 |
| burst | single | 94.4096 / 94.3699 / 94.3381 | 3.7243 / 3.7402 / 3.7402 | 11884 / 11880 |
| burst | multi | 91.8820 / 91.8820 / 91.9297 | 3.5541 / 3.5223 / 3.5223 | 11556 / 11562 |
| burst | private | 79.6433 / 79.7014 / 79.7014 | 17.7588 / 17.7200 / 17.7200 | 4111 / 4111 |
| burst | public | 96.6270 / 96.5870 / 96.5970 | 0.0000 / 0.0000 / 0.0000 | 19329 / 19331 |
| overload | all | 92.7117 / 92.7117 / 92.7145 | 4.2376 / 4.2599 / 4.2599 | 33277 / 33278 |
| overload | single | 93.9778 / 93.9114 / 93.8781 | 4.2271 / 4.3047 / 4.3047 | 16951 / 16945 |
| overload | multi | 91.4308 / 91.4981 / 91.5373 | 4.2482 / 4.2145 / 4.2145 | 16326 / 16333 |
| overload | private | 76.1134 / 75.9598 / 75.9598 | 21.2341 / 21.3458 / 21.3458 | 5441 / 5441 |
| overload | public | 96.8500 / 96.8883 / 96.8918 | 0.0000 / 0.0000 / 0.0000 | 27836 / 27837 |

## TS-085 · Decision criteria

| Comparison | Support or guard | Result |
|---|---|---|
| fixed_spend | quality_interval | PASS |
| fixed_spend | populated | PASS |
| fixed_spend | informative_traces | PASS |
| fixed_spend | discordant | PASS |
| fixed_spend | complete | PASS |
| fixed_spend | hard_limits | PASS |
| fixed_spend | quality_by_item | PASS |
| fixed_spend | latency | PASS |
| fixed_spend | denials | PASS |
| fixed_spend | exact_slots_spend_privacy | PASS |
| fixed_spend | item_loss | PASS |
| fixed_spend | positive_lower | FAIL |
| savings | quality_interval | PASS |
| savings | populated | PASS |
| savings | cost_interval | PASS |
| savings | complete | PASS |
| savings | hard_limits | PASS |
| savings | quality_by_item | PASS |
| savings | latency | PASS |
| savings | denials | FAIL |
| savings | quality_lower | PASS |
| savings | negative_cost_upper | FAIL |

Primary support was 40 traces with swaps (minimum 12) and 23 discordant job verdicts (minimum 20). Both decisions require complete evidence and at least 2,000 valid nonconstant resamples per decision interval. No history was excluded for having no opportunity.

The [machine-readable results](summary.json) include per-profile and subgroup totals, uncertainty, missingness and guardrails. The [manifest](manifest.json) binds the raw slot ledger and per-trace reconciliation. The [independent calculation](audit.json) checks membership, scheduling, account balances, verification, weighted summaries and decision bounds.
