# Selective routing narrowed the premium to 0.44%

**Keep fixed mock-b.** Relative to reactive on the same held-out traces, v2 delivered **+0.522 percentage points** more timely correct answers (paired 95% interval +0.464 to +0.579), reduced all-job p95 by **79 ms** and cost **4,983 more simulated nUSD** per such answer (+4,628 to +5,374). The cost gate failed. The evidence supports paying a smaller premium for some of the quality gain. It does not show savings.

The [archive audit](diagnosis.md) explains the 15.86% historical R03 premium. R04 uses different arrivals and an independent calibration. Its own v1 reference incurred a 15.59% premium. All monetary results below use fixed simulation prices. No invoice or comparable energy measurement exists.

## Eight policies on the same 36 traces

Each policy saw 47,242 submissions, including 9,420 private jobs. Counts below are raw. Each profile supplies equal total submission mass before division and nearest-rank percentiles. Private rates condition on private jobs with the same profile weights. Switching counts changes between successive sends within each run per submission. The two p95s include all submissions and timely verified jobs respectively.

| Arm | Raw successes | Timely correct | Denied | Private timely | p95 ms, all / successful | Switch rate | nUSD per timely success |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reactive | 44,303 | 94.188% | 2.558% | 84.07% | 4,849 / 4,853 | 12.78% | 1,141,235 |
| Trend + original (v1) | 45,517 | 96.352% | 0.590% | 93.53% | 3,709 / 3,721 | 13.41% | 1,319,122 |
| Flow + original | 45,691 | 96.611% | 0.328% | 94.77% | 2,419 / 2,419 | 13.59% | 1,359,745 |
| Trend + selective | 44,527 | 94.577% | 2.163% | 85.94% | 4,797 / 4,801 | 13.45% | 1,145,084 |
| **Flow + selective (v2)** | **44,615** | **94.710%** | **2.034%** | **86.56%** | **4,770 / 4,774** | **13.77%** | **1,146,218** |
| Selective, forecast disabled | 44,320 | 94.226% | 2.520% | 84.25% | 4,845 / 4,849 | 12.83% | 1,141,628 |
| Local only | 38,790 | 84.322% | 12.607% | 84.07% | 4,849 / 4,871 | 0.00% | 1,036,421 |
| API only | 37,255 | 78.859% | 19.956% | 0.00% | 259 / 268 | 0.00% | 4,060,104 |

The API-only control refused all private requests. Its private cost per success and successful p95 are undefined. The local-only control achieved the lowest cost ratio with substantial denials.

### Which change mattered?

* **Controller.** Holding trend constant and switching to selective cut cost per success by 174,039 nUSD (95% interval −182,583 to −164,475). Holding flow constant, the reduction was 213,527 (−220,374 to −206,785). The controller accounts for the lower premium. Replacing only the estimator in v1 increased cost by 40,623.
* **Forecast.** Relative to disabled, v2 gained 0.484 percentage points (+0.421 to +0.545) and reduced all-job p95 by 75 ms. It added 4,590 nUSD per success (+4,207 to +5,033). Relative to trend with the same selective rule, flow gained 0.133 percentage points at an extra 1,134 nUSD. [Passive warning quality](../forecast-v2/report.md) has different denominators.
* **Trade-off with v1.** V2 saved 172,904 simulated nUSD per success against v1 (−181,537 to −163,287), but lost 1.641 percentage points of timely correctness (−1.793 to −1.509), added 1,061 ms to all-job p95 and raised denials by 1.444 percentage points. The switching rate also rose slightly. Secondary intervals are descriptive.

### Where the extra money went

The independent arms recorded 377,936 submissions, 355,894 paid attempts, 22,042 denials, 345,018 timely successes and 526,338,000,000 simulated nUSD. All 10,876 paid failures count. There were no retries, late completions, unknown charges, privacy or cap violations. Each refusal is a known failure at zero charge and duration. Shadow, calibration and validation are separate from these totals.

Reactive used 40,204 Mac and 5,617 GPU attempts for 51,438 million nUSD. V2 used 40,195 Mac and 5,940 GPU attempts for 52,075 million nUSD. Neither sent to the API. The extra 637 million equals 314 additional attempts at the Mac base price and 323 extra GPU premiums. There were 312 additional timely successes, 297 of them private. On steady traffic, v2 and reactive both sent zero jobs to the GPU while v1 sent 710.

V2 redirected an otherwise eligible Mac 1,502 times compared with 14,041 under v1. These count departures from reactive **on the controller's own queue**. They differ from net GPU changes across independently executed policies. For 528 v2 pressure entries the forecast lowered the entry threshold. Another 53 entries met the current threshold. There were 569 observed recoveries, with residual pressure at trace end allowed. The two-second dwell cannot force a costly choice after the queue clears.

## Check each workload

| Profile | Arm | Successes / submitted | Single | Multi | Private | Denied | p95 ms, all / successful | nUSD per success |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Steady | Reactive | 10,327 / 10,710 | 97.91% | 95.00% | 96.37% | 0% | 1,774 / 1,771 | 1,037,087 |
| Steady | v2 | 10,327 / 10,710 | 97.91% | 95.00% | 96.37% | 0% | 1,774 / 1,771 | 1,037,087 |
| Burst | Reactive | 13,956 / 14,936 | 94.76% | 92.07% | 79.72% | 3.55% | 4,868 / 4,873 | 1,175,838 |
| Burst | v2 | 14,015 / 14,936 | 95.11% | 92.52% | 81.56% | 3.16% | 4,825 / 4,831 | 1,179,665 |
| Overload | Reactive | 20,020 / 21,596 | 94.09% | 91.28% | 76.21% | 4.13% | 4,923 / 4,926 | 1,214,685 |
| Overload | v2 | 20,273 / 21,596 | 95.32% | 92.40% | 81.87% | 2.94% | 4,860 / 4,865 | 1,224,880 |

V2 minus reactive cost differences were zero on steady traffic, +3,826 (+3,041 to +4,683) on bursts and +10,195 (+9,469 to +10,967) on sustained overload. Overall denial change was −0.525 percentage points (−0.565 to −0.483). The [full report](report.json) contains every profile × arm × stratum denominator, receipt total, latency, switch count and the contrast intervals.

## Decision record

The [protocol](protocol.md) fixes the mixture, costs, selection, temporal split, limits and promotion criteria. The [validation file](validation.json) contains all eight arms on four earlier repeats per profile. Fit used 6,000 isolated synthetic calls costing 14 billion nUSD. The two queue projections tied on passive validation. Smooth won by the declared rule. The largest validation SD of paired run cost differences was 2,510.78 nUSD in overload. The resource rule selected its minimum of 12 independent repeats per profile. The [freeze](freeze.json) binds the source, protocols, configuration, selected estimator, sample size and calibration to the validation evidence.

| Primary gate | Held-out evidence | Decision |
|---|---|---|
| Complete pairs, outcomes and spend | 12 per profile, 2,000 paired whole-run draws, zero invalid primary ratios | Pass |
| Privacy and caps | No violations in any arm | Pass |
| Timely per task and profile | Minimum 92.40% versus 90% | Pass |
| Paired lower quality bound | +0.464 pp versus −2 pp | Pass |
| All-job p95 | 4,770 ms ≤ 5,818.8 ms and ≤ 10,000 ms | Pass |
| Denial rate | Equal on steady, lower in both other profiles and overall | Pass |
| Paired upper cost bound | +5,374 nUSD, required below zero | **Fail** |

[Independent replay](audit.json) matched 36 shadow and reactive trajectories, 6,048 passive and 8,064 active forecast joins and the complete receipts. The audit reconstructs queues, permissions and costs from recorded events and reconciles verdict flags to cohorts. The dispatcher and separate verifier make the semantic checks during execution. [Review findings](review.md) include pre-freeze corrections and limits.

## Reproduce

Run from the checkout root with the locked Python 3.13.18 environment. Each command that executes a study requires a **new** directory under `runs/`. The final command consumes the archived freeze without fitting. No local model or database is needed for either simulation.

```sh
./scripts/with-uv run --frozen python -m tensorshift.research_v2 validation --output runs/r04-new-validation
./scripts/with-uv run --frozen python -m tensorshift.research_v2 final --output runs/r04-new-final
./scripts/with-uv run --frozen python reports/predictive-v2/compare.py --reproduction runs/r04-new-final
./scripts/with-uv run --frozen python reports/predictive-v2/audit.py runs/r04-new-final | cmp - reports/predictive-v2/audit.json
./scripts/with-uv run --frozen python reports/forecast-v2/compare.py
```

[Source archive](source.zip) · [Manifest](manifest.json) · [Validation cohorts](validation-runs.json.gz) · [Final cohorts](runs.json.gz) · [Local trace](../forecast-v2/local/README.md)

The manifest checksums cover all 10 deterministic final files. Reproduction also matched the manifest itself. Gzip times and ZIP metadata are fixed. Different compressor implementations can affect compressed bytes. The separately measured host trace has real timestamps and variable timings. It is never required to regenerate the synthetic study.

**Next experiment.** On fresh later traces, randomize the surprise spike independently of earlier bursts and score the accuracy of the predicted crossing time. Test whether assigning already necessary GPU slots to eligible multi-item work protects private capacity and improves correctness at fixed spend. Keep a matched disabled arm, current limits and the original prices. No live change follows from R04.
