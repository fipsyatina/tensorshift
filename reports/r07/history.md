# TS-091 · How much warning was physically possible in R05?

**None of the 56 attributed surprise episodes allowed 30 seconds between an issue after the injection and the first instantaneous crossing.** Eight allowed that much lead to the later R05 sampled onset, whichever grid was used. This is a retrospective scheduling bound on a selected cohort. It gives no credit to a predictor. The [R05 protocol](../r05/spikes/protocol.md), labels, allocation, decisions and active route remain unchanged.

## Reconstruction and compatibility

[The check](../../research/r07/history.py) first pins both final manifests, verifies all archive members and checks the frozen exports. It reconstructs equal-wait allocation exchanges from the slot ledger and pairs verdicts by order identity. There were 1,162 disjoint exchanges, 13 multi-item gains and 10 single-item losses. At identical spend the equal-profile gain was +0.00358 percentage points, paired 95% interval −0.00757 to +0.01445. The interval came from 2,000 within-profile whole-trace draws with replacement, seed 5400000. It includes zero. Leave GPU allocation frozen.

The separate spike reconstruction assigned jobs and completions directly to right-closed buckets. All 19,200 buckets on 120 pairs matched the archive, including the 1,200 s drain endpoint. Both new observation grids reconstructed identical trailing 15 s inputs at common origins. Reissuing the four frozen R05 models on those inputs reproduced all **53,760** archived records including feature clocks, IDs, peak queues, crossings, latency proxies, headroom and simulated spending. This compatibility check reuses the frozen estimator code. Queue reconstruction, onset attribution, first-warning matching, cluster counts and opportunity calculations are separate implementations.

| R05 model | Gradual timed / eligible | Surprise timed / eligible | Gradual false clusters/h | Surprise false clusters/h |
|---|---:|---:|---:|---:|
| dual-2-4-4 | 13/55 | 2/56 | 145 / 18.5 = 7.84 | 127 / 18.5 = 6.86 |
| trend-v1 | 15/55 | 11/56 | 5.62 | 4.65 |
| flow-smooth-v2 | 10/55 | 2/56 | 6.27 | 5.19 |
| persistence-v1 | 0/55 | 0/56 | 0 | 0 |

R05 required four clear samples before the sampled onset. Matching used the first below-threshold alert 30–300 s ahead, an absolute crossing error of at most 30 s, and no later repair. The original denominators include 37 issues per twin from 60 through 600 s, 15 s per issue. Unmatched alerts within 30 s count together. The candidate exceeded both 4/h and flow +1/h in each class. The historical gradual verdict stays NOT_SUPPORTED and surprise stays INCONCLUSIVE. Keep trend as a control.

## The event clock

At each distinct millisecond subtract all Mac service completions, add Mac admissions and inspect the resulting state. Nine outstanding means one in service and eight waiting. Each uninterrupted breach occupies the interval from first crossing up to, but excluding, its return below eight. A simultaneous replacement leaves the breach open. Brief background excursions count too.

Across all 240 trajectories there were 43,273 such intervals. Only 2,260 lasted at least 1 s. The maximum was 3.746 s, so a continuous 15 s rule would have no examples here. A one-second duration makes persistence observable on these histories. Starting a new episode after a full 30 s clear is a stricter, separate test.

For the 56 attributed shocks the first crossing followed injection by 0.304–10.749 s, median 3.3295 s. Its duration ranged from 0.012 to 1.893 s, median 0.3245 s. Only three first crossings lasted at least one second. All 56 later or immediately had a one-second breach starting within the original injection window plus 15 s, but only three had one preceded by 30 continuous seconds clear. The R05 onset sample fell inside the very first breach only six times. The other 50 onset samples caught a later excursion.

| Clock in seconds from start | Transient first crossing, seed 9700300 | Persistent first crossing, seed 9700408 |
|---|---:|---:|
| Hidden change | 332.000 | 308.000 |
| First additional job | 332.155 | 308.232 |
| Observable offer surge | 334.061 | 311.261 |
| First threshold interval | [334.278, 334.355) | [314.095, 315.617) |
| First interval lasting ≥1 s | [334.945, 336.005) | [314.095, 315.617) |
| R05 sampled onset | 345.000 | 315.000 |

The persistent example could be confirmed only at 315.095 s. In the transient example the sampled onset caught the excursion [344.812, 345.905). Neither example allows an issue between observing the surge and the first crossing on the 5 s grid.

## Opportunities for action

Every column counts families with at least one eligible issue out of the selected 56. The [event rows and opportunity counts](history.json) also include individual tick counts. Times are on the 60–600 s issue calendar with at most 300 s of lead. “Any” requires at least one millisecond of lead. The latter rows require the issue to be at or after the first post-change upward crossing to 12 total offers in the preceding right-closed 5 s. The rule evicts expired offers before counting ties as a group. It has no knowledge of the synthetic arrival tags. It can fire on background activity on either twin.

| Earliest information | Target and required lead | 15 s grid | 5 s grid | 1 s grid |
|---|---|---:|---:|---:|
| Strictly after injection | Sampled onset, ≥30 s | 8 | 8 | 8 |
| Strictly after injection | First crossing, ≥30 s | 0 | 0 | 0 |
| Strictly after injection | First crossing, any | 11 | 31 | 53 |
| Strictly after injection | First one-second breach, ≥30 s | 2 | 2 | 3 |
| Observable surge | Sampled onset, ≥30 s | 5 | 5 | 5 |
| Observable surge | First crossing, ≥30 s | 0 | 0 | 0 |
| Observable surge | First crossing, any | 6 | 12 | 36 |
| Observable surge | First one-second breach, ≥30 s | 1 | 1 | 3 |

Every sampled onset's 30 s deadline is itself on the 15 s grid. More ticks before the deadline cannot open an additional family once that deadline precedes or coincides with the injection. The first-event and persistent clocks can fall between ticks. An earlier tick before a later persistent breach may come after several brief breaches. These upper bounds ignore measurement delay, action latency and whether the model actually issued an alarm. The conditional 30 s success rate for the first crossing is undefined because no such opportunity existed.

## Exact replay

Use the existing verification directory or point `archive` at a fresh R05 reproduction ending in `/both`. The two input directories must contain the complete allocation and spike runs. A new output path is required.

```sh
set -eu
archive=runs/r05-r06-check.LBtzq6Lr
d="$(mktemp -d runs/r07-history.XXXXXXXX)"
.venv/bin/python -m research.r07.history --archive "$archive" --output "$d/check"
cmp "$d/check/history.json" reports/r07/history.json
.venv/bin/python -m pytest -q tests/test_r07_history.py
```

The archived first run and its independent reproduction yielded byte-identical JSON, SHA-256 `2266b1eea6c1ae7e5c3a8508508402efc14c3dfa784d3a3f04a8a1effa3fcc10`. No holdout selection, inference or policy change was performed by this command.
