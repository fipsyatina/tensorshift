# Evidence index

Start with the [demo](../README.md#quick-start), [receipt inspection](research.md#inspect-a-receipt) or [offline studies](research.md#offline-reproduction). The tables below explain where each historical run link led and which records readers can still check.

**All 25 original links in the tables are private.** They refer to 23 distinct destinations under `runs/`. The R07 first evaluation and the bridge wheel log each occur twice. The original logs and directories are absent. A fresh run can reproduce selected numerical outputs or exercise a current test. It cannot recover an old checkout, terminal log, exit history or timing.

## What can I run?

Use a fresh checkout. For each row marked **Studies**, run the [offline sequence](research.md#offline-reproduction) through the named stage. It creates a new run directory. **Core**, **Quality** and **Bridge** refer to the current checks in [CONTRIBUTING](../CONTRIBUTING.md). Use PostgreSQL 16 for Core and Bridge. The bridge command `./integrations/multica/run test` also exercises the synthetic HTTP demo and recovery harness. **Doctor** is `uv run --frozen tensorshift doctor --profile config/offline.toml` after sync. **Record only** means the available evidence is historical. It offers no equivalent rerun here.

## R05 and the optional bridge

The first link is from the [R05 overview](../reports/r05/README.md). The following seven are from the [verification record](../reports/r05/verification.md), in reading order. All paths in this table are relative to `runs/r05-r06-check.LBtzq6Lr/`.

| Private target | Purpose and available evidence | New check |
|---|---|---|
| `./` | First evaluation directory. [Allocation manifest](../reports/r05/allocation/manifest.json) and [spikes manifest](../reports/r05/spikes/manifest.json) bind raw and summarized outcomes. | Studies through R05 |
| `start.txt` | State before R05. See the [protected paths](../reports/r05/protected.sha256) for pre-existing file identities. | Record only |
| `root-tests.log` | PostgreSQL regression. [Original counts](../reports/r05/verification.md#historical-and-package-regression) describe the earlier suite. | Core |
| `root-final.log` | Last formatting, lint, type and test checks. See [closing results](../reports/r05/verification.md#historical-and-package-regression). | Quality and Core |
| `history.log` | Prior study comparisons. Read the [M08 baseline](../reports/mock-v1/README.md), [R03 result](../reports/predictive-v1/report.md) and [R04 result](../reports/predictive-v2/report.md). | Studies through R04 |
| `reproduction.log` | R05 numerical replay. Compare [allocation](../reports/r05/allocation/audit.json) and [spike timing](../reports/r05/spikes/audit.json). | Studies through R05 |
| `exit.txt` | Original command outcomes. See the [verification sequence](../reports/r05/verification.md). | Record only |
| `demo-offline.log` | Synthetic MCP demo and local HTTP accounting. See the [saved demo](../reports/r06/evidence/demo.json). | Bridge includes the demo. |

## R07 observer study

The [protocol](../reports/r07/protocol.md), [study design](../reports/r07/registration.md), [figure](figures/r07.svg), [summary](../reports/r07/summary.json) and [timelines](../reports/r07/timelines.md) remain available. Checking every five seconds reduced mean capped surprise delay by four seconds in simulation. The adjusted interval failed the two-second improvement requirement and alarms exceeded four unmatched clusters per hour. This study did not change dispatch.

The first link is from the [historical report](../reports/r07/report.md). The following 14 appear in [verification](../reports/r07/verification.md). Paths are relative to `runs/r07-r08-check.fGi2N5zE/` except the row starting with `../`.

| Private target | Purpose and available evidence | New check |
|---|---|---|
| `final/` | First raw event run. The [manifest](../reports/r07/manifest.json) retains event and score digests. | Record only |
| `start.txt` | Prior working tree. Review the [later inventory](../reports/r07/inputs.sha256). | Record only |
| `exits.txt` | Exit history. Read [commands and outcomes](../reports/r07/verification.md#commands-and-outcomes). | Record only |
| `rc1.log` | M08 and R03 output comparisons. See the [comparison script](../reports/predictive-v2/check_rc1.py). | Studies through R03 |
| `r04compare.log` | Matched R04 outcomes. See the [manifest](../reports/predictive-v2/manifest.json) and [forecast comparison](../reports/forecast-v2/report.md). | Studies through R04 |
| `r05.log` | Both R05 replays. Inspect [exchange counts](../reports/r05/allocation/summary.json) and [timing results](../reports/r05/spikes/summary.json). | Studies through R05 |
| `final/` | Initial evaluation used for the [historical audit](../reports/r07/audit.json). | Record only |
| `reproduction-1/` | First repeated run. Compare the archived [registered evaluation](../reports/r07/verification.md#registered-evaluation) with the [freeze](../reports/r07/freeze.json). | Record only |
| `reproduction-2/` | Second repeated run. The [archived comparison](../reports/r07/verification.md#registered-evaluation) lists output hashes. | Record only |
| `db-final.log` | PostgreSQL suite at that revision. See the [regression record](../reports/r07/verification.md#integration-and-regression-checks). | Core |
| `all-focused.log` | R07 and R08 focused tests. See [historical counts](../reports/r07/verification.md#integration-and-regression-checks). | Core covers the public cases only. |
| `r06-test.log` | Bridge tests. See the [historical test summary](../reports/r06/evidence/test.txt). | Bridge |
| `r06-wheels.log` | Two clean bridge installs. Read [run one](../reports/r06/evidence/run-1.json) and [run two](../reports/r06/evidence/run-2.json). | Record only. Bridge tests the current locked environment. |
| `../r06-wheels-1hx4nplf/invariants.json` | Normalized checks across installs. Inspect the [archived invariants](../reports/r06/evidence/invariants.json). | Record only |
| `doctor-final.log` | Offline default verification. Inspect the [profile](../config/offline.toml). | Doctor |

## R08 local evidence

The [historical report](../reports/r08/report.md) links twice into `runs/`. The separate [refused smoke](../reports/r08/evidence/smoke.json) and [recovery record](../reports/r08/evidence/recovery.json) establish neither a live claim nor a delivered answer.

| Private target under `runs/` | Purpose and available evidence | New check |
|---|---|---|
| `r08-haNgL4Ux/exit.txt` | Fresh bridge checks. See the [separate exit summary](../reports/r08/evidence/exit.txt) and [anchor observations](../reports/r08/evidence/anchors.json). | Bridge covers the test portion only. |
| `r07-r08-check.fGi2N5zE/r06-wheels.log` | Same wheel log as R07. Inspect the [invariant comparison](../reports/r06/evidence/invariants.json). | Record only |

## Other unavailable material

The [omission list](../evidence/omissions.json) identifies 14 dashboard images and their enclosing rc1 source archive. The [measurements](../reports/operations/ui/evidence.json), [ledger evidence](../reports/operations/ledger/README.md) and [dashboard configuration](../ops/grafana/dashboards/operations.json) remain. The [dashboard runbook](runbooks/dashboard.md) describes the historical capture workflow. Do not generate screenshots or replace evidence in this checkout.

The [release-era guide](reproduce.md) assumes the complete source tarball. Its archive command and full checksum verification are unavailable here. The original [release checksums](../evidence/rc1/SHA256SUMS), [acceptance record](../evidence/rc1/acceptance.json), [mapping](../evidence/restore.csv) and R05 inventory still identify those excluded inputs. The [earlier installation record](../reports/release/installation.json) used the same archive name for a different build with 263 files. The withheld final tarball contained 264. Use the [public verification procedure](../evidence/README.md) instead. Full R07 verification, audit and reproduction require the complete earlier inventory.

Run `.venv/bin/python scripts/check-links.py` from the repository root to verify local destinations and anchors. It checks the [exact historical exceptions](legacy-links.csv) separately and fails on unexpected changes. External URLs are counted without network access.
