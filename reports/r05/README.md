# R05 · Can the same GPU capacity help, and can a new spike be timed?

**Keep fixed mock-b.** The exchange experiment preserved every paid slot at the same wait. Its net gain was three timely correct orders across 79,275 offers. Waiting cost more time than exchanging recovered. In the separate passive study, the new predictor warned often but failed the timing and false-alarm criteria. The results apply to the pinned simulators and workloads. There were no physical GPU or external API calls, electricity measurements or invoices.

## Results and decisions

| Question | Evidence | Decision |
|---|---|---|
| Can reallocation improve service at identical spend? | 1,162 disjoint exchanges. 13 multi-item gains, 10 single-item losses. +0.0036 percentage points, paired 95% interval −0.0076 to +0.0144. All 60 paired Reactive histories preserve slots, charges and private outcomes, including 20 with no opportunity. | **NOT_SUPPORTED**. The lower limit must exceed zero. |
| Does the full candidate save money over immediate Reactive? | +209.76 simulated nUSD per timely correct answer, 95% interval −345.03 to +728.44. The 95th percentile rose by 155 ms. Refusals rose from 2,437 to 2,443. | **NOT_SUPPORTED**. Both the upper cost bound and denial guard failed. |
| Are the first warnings of gradual overload more accurate? | 13/55 within ±30 s versus 10/55 flow and 15/55 trend. Differences +5.45 pp [−7.41, +18.52] and −3.64 pp [−18.97, +11.54] with multiplicity adjustment. 7.84 false clusters/hour against a limit of 4. | **NOT_SUPPORTED**. Neither lower limit clears zero. The false-alarm guard failed. |
| Can surprise onsets be timed? | 2/56 candidate and flow on the same episodes. Zero discordant pairs and a constant difference. Trend reached 11/56. The candidate trailed trend by 16.07 pp [−28.57, −5.17]. False alarms reached 6.86/hour. | **INCONCLUSIVE** for joint superiority. The flow contrast lacks support, and the trend and false-alarm criteria fail. |
| Does a physical deployment save energy or money? | The only physical trace here is the earlier light-load Qwen observation. R05 has no matching energy measurement or invoice. | **UNMEASURED**. No live change. |

Timing intervals above are two-sided 98.75% per comparison for 95% family coverage. Each timing endpoint had 2,400 valid paired draws. Allocation used 2,000. See the reports for nominal bounds, diagnostics, denominators, empty strata and guard status. The compact exports carry a single prespecified contrast each and declare the other decision in their limitations.

**What limited the result?** The 250 ms window found partners, but only 23 individual correctness outcomes changed. The Mac and GPU services have similar error probabilities. The wait alone raised p95 by 162 ms. Swapping identities kept service times at each slot fixed and reduced p95 by 7 ms because the incoming orders had different arrival times. Private traffic never exchanged slots.

For surprise shocks, 48 of 56 attributed onsets had no scheduled post-change issue at least 30 seconds ahead. The candidate's 29 strictly pre-change broad matches also occurred on the paired placebo, and none was accurately timed. Those prefixes were identical. **Next experiment** — on new independent shock/placebo pairs, test whether 5 s instead of 15 s observations shorten detection after the first observed surge. Keep the 30 s warning criterion and false-alarm cap, report the fraction of physically possible warnings and separately measure reaction delay. Do not reuse this holdout for selection.

## Evidence map

| Ticket | Files |
|---|---|
| TS-081 | [R04 reconstruction and opportunity](diagnosis.md) · [episode table and counts](diagnosis.json) · [read-only audit](../../research/r05/diagnosis.py) · [protected starting inventory](protected.sha256) |
| TS-082 allocation | [Protocol](allocation/protocol.md) · [config](allocation/config.json) · [validation histories](allocation/development/traces.json) · [selection](allocation/selection.json) · [source](allocation/source.zip) · [freeze](allocation/freeze.json) |
| TS-082 spikes | [Protocol](spikes/protocol.md) · [config](spikes/config.json) · [calibration](spikes/development/calibration/data.json) · [validation](spikes/development/validation/data.json) · [selection](spikes/selection.json) · [source](spikes/source.zip) · [freeze](spikes/freeze.json) |
| TS-083 | [Allocation report](allocation/report.md) · [all metrics](allocation/summary.json) · [trace ledger](allocation/data.json) · [manifest](allocation/manifest.json) · [export](allocation/export.json) |
| TS-084 | [Spike report](spikes/report.md) · [all metrics](spikes/summary.json) · [pair roster](spikes/data.json) · [episode matches](spikes/matches.json) · [manifest](spikes/manifest.json) · [export](spikes/export.json) |
| TS-085 | [Allocation audit](allocation/audit.json) · [spike audit](spikes/audit.json) · [review and retests](review.md) · [allocation calculation](../../research/r05/allocation/audit.py) · [spike calculation](../../research/r05/spikes/audit.py) |
| TS-086–089 | [Optional MCP integration and its boundaries](../r06/report.md) |
| TS-090 | [Reproduction record](verification.md) · [engineering log](../../STATUS.md) |

## Reproduce both frozen studies without fitting

From the checkout root use the locked CPython 3.13.18 environment. This single command creates two fresh subdirectories under `runs/`, audits both and compares their manifests and summaries with the frozen results. It requires the source checkout. Neither PostgreSQL nor the bridge is needed. The temporary parent makes the command reusable.

```sh
./scripts/with-uv run --frozen python -m research.r05 reproduce --output "$(mktemp -d runs/r05.XXXXXXXX)/both"
```

The formal first runs are under [the local verification directory](../../runs/r05-r06-check.LBtzq6Lr/). Large raw logs stay in `runs/`. The manifests bind them by SHA-256. A fresh reproduction creates the logs again. To repeat just the read-only calculations on the first runs, or substitute the path ending in `/both` above, use

```sh
d=runs/r05-r06-check.LBtzq6Lr
./scripts/with-uv run --frozen python -m research.r05 audit allocation --output "$d/allocation"
./scripts/with-uv run --frozen python -m research.r05 audit spikes --output "$d/spikes"
./scripts/with-uv run --frozen python -m research.r05.diagnosis --logs "$d/r04" | cmp - reports/r05/diagnosis.json
```

The commands below explain the two phases. Validation is optional and accepts no final data argument. It can write only a fresh development directory. It does not update the accepted locks. Each source ZIP embeds the unchanged R04 source ZIP, including the root lock and package, plus both R04 validation inputs, its freeze, the study protocol and study-specific Python code. A final run verifies the archived source, environment, protocol, configuration, development file membership and selection before constructing the final schedules. Existing output paths are refused.

```sh
d="$(mktemp -d runs/r05-phases.XXXXXXXX)"
for study in allocation spikes; do
  ./scripts/with-uv run --frozen python -m research.r05 validate "$study" --output "$d/$study-dev"
  cmp "$d/$study-dev/freeze.json" "reports/r05/$study/freeze.json"
  ./scripts/with-uv run --frozen python -m research.r05 final "$study" --output "$d/$study"
  ./scripts/with-uv run --frozen python -m research.r05 audit "$study" --output "$d/$study"
done
```

Treat any drift or incomplete evaluation as a failed check. Retain the failure and its reason. A material correction after inspection requires a fresh protocol, independent later days and a new freeze. No method here changes serving configuration or promotes a policy.
