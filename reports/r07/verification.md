# TS-095 and TS-100 · Verification record

Base HEAD `5c520760a77a1346c322e4c112d8ace80cfcfefd`. Local working tree only. The [starting state](../../runs/r07-r08-check.fGi2N5zE/start.txt) includes the previous modified instructions, skills, README, roadmap and status, and untracked R04–R06 code, tests and reports. The only previous TS-100 string was an example order in a parser test. No milestone collision. No commit, release, migration of a personal database, account access, deployment or external model call. The root lock and release files remain unchanged. The only new downloads were public source and isolated Go development inputs documented in [R08](../r08/report.md).

The original [322-file inventory](../r05/protected.sha256) and six distribution entries passed before and after the work. [89 later inputs](inputs.sha256) were frozen before implementation, explicitly selecting the R05 research and report trees, R06 package and evidence, R05 tests, package markers and release checksum list. That list includes untracked files. It excludes runtime environments, grants, private registries, caches and credentials. Both R05 source snapshots and final manifests were verified against the original local event logs. The recorded R06 invariant hashes, wheel, lock, raw wheel test records and provider pin passed. The two new bridge installs reproduced the invariant hash `5933df6156c3546e992de14641db18075b66509cb557a789be2a68b4ecd850ab`.

## Commands and outcomes

Use the checkout root, CPython 3.13.18, uv 0.14.0, Ruff 0.17.8, mypy 2.5.0, pytest 9.2.0 and local PostgreSQL 16.16. The prepared Mac has both locked environments and the dependencies cached. All commands in the successful sequences exited 0. Expected refusals and corrected failures are listed separately. [Recorded exits](../../runs/r07-r08-check.fGi2N5zE/exits.txt) · [R08 exits](../r08/evidence/exit.txt) · [Runtime prerequisites and exact operator commands](../r08/report.md)

```sh
set -eu
export UV_OFFLINE=1
mkdir -p runs
d="$(mktemp -d runs/r07-r08-check.XXXXXXXX)"
shasum -a 256 -c reports/r05/protected.sha256
(cd dist && shasum -a 256 -c SHA256SUMS)
shasum -a 256 -c reports/r07/inputs.sha256
.venv/bin/python -m research.r07 check
./scripts/with-uv run --frozen tensorshift bench --output "$d/mock-v1"
./scripts/with-uv run --frozen tensorshift bench --suite predictive --output "$d/predictive-v1"
./scripts/with-uv run --frozen python reports/predictive-v2/check_rc1.py "$d"
./scripts/with-uv run --frozen python -m tensorshift.research_v2 final --output "$d/r04"
./scripts/with-uv run --frozen python reports/predictive-v2/compare.py --reproduction "$d/r04"
./scripts/with-uv run --frozen python reports/forecast-v2/compare.py
./scripts/with-uv run --frozen python -m research.r05.diagnosis --logs "$d/r04" > "$d/diagnosis.json"
cmp "$d/diagnosis.json" reports/r05/diagnosis.json
./scripts/with-uv run --frozen python -m research.r05 reproduce --output "$d/both"
.venv/bin/python -m research.r07.history --archive "$d/both" --output "$d/history"
cmp "$d/history/history.json" reports/r07/history.json
```

[M08/R03](../../runs/r07-r08-check.fGi2N5zE/rc1.log) reproduced seven and eight files respectively. [R04](../../runs/r07-r08-check.fGi2N5zE/r04compare.log) reproduced its manifest and ten outputs. Passive hits again gave 40/67 for flow and 36/67 for trend. The earlier R04 diagnosis matched. [Both R05 reproductions](../../runs/r07-r08-check.fGi2N5zE/r05.log) retained every outcome and digest, including raw logs. Three retrospective runs, on the two original archives and the fresh reproduction, agreed with [history.json](history.json).

### Registered evaluation

The protocol, model, intervention calendar, support checks, timing rule and operational limits were written before validation. Only the validation command created a development selection. The reviewed registration directory was copied without replacement into this report folder. A second fresh development run produced identical bytes. The [power warning](registration.md) preceded the first final simulation.

```sh
./scripts/with-uv run --frozen python -m research.r07 validate --output "$d/registration"
cmp "$d/registration/freeze.json" reports/r07/freeze.json
./scripts/with-uv run --frozen python -m research.r07 validate --output "$d/preflight-repeat"
diff -qr "$d/registration" "$d/preflight-repeat"
./scripts/with-uv run --frozen python -m research.r07 overhead --output "$d/timing"
./scripts/with-uv run --frozen python -m research.r07 final --output "$d/final"
./scripts/with-uv run --frozen python -m research.r07 audit --output "$d/final"
for i in 1 2; do
  ./scripts/with-uv run --frozen python -m research.r07 reproduce --output "$d/reproduction-$i"
  diff -qr "$d/final" "$d/reproduction-$i"
done
```

The [initial run](../../runs/r07-r08-check.fGi2N5zE/final/), [replay one](../../runs/r07-r08-check.fGi2N5zE/reproduction-1/) and [replay two](../../runs/r07-r08-check.fGi2N5zE/reproduction-2/) each contain six identical files. No invalid final run or sample extension. Timings are intentionally excluded. The summary, audit and manifest here are byte copies of the initial evaluation. Large event and scoring logs remain in the local run directories. The independent reanalysis verified the file roster and recomputed outcomes using raw data.

| Identity | SHA-256 |
|---|---|
| [R07 source](source.zip) | `c35a93191ccf20b0bd2908cb4186e502049076aaeca0912f08f01945df893c5c` |
| [Registration](freeze.json) | `50537154ab0f7a374ceea8e1f130a2dbe289e5779dbc3293172f66f8f9709bef` |
| [Final manifest](manifest.json) | `dc162b9fd9f66e978b8a710d65546d69bc8b69d56abf83b2bb9458e47f352ef6` |
| Raw gzip events | `1bcc3ef1183122aaea2091fc5430949befa040880d053ed6df684a25671f7828` |
| [Independent result](audit.json) | `f5e528da9dd7c93dc06ba91b5701b12ac8ea64dedb53930679c326d9ee11ce51` |

### Integration and regression checks

```sh
./integrations/multica/run contract
./integrations/multica/run provider
./integrations/multica/run demo
./integrations/multica/run test
.venv/bin/python integrations/multica/reproduce.py
./scripts/with-uv run --frozen python -m pytest -q tests/test_r07*.py tests/test_r08*.py --tb=short
./scripts/with-uv run --frozen python scripts/postgres.py run -- .venv/bin/python -m pytest -q --tb=short
./scripts/with-uv run --frozen ruff format --check .
./scripts/with-uv run --frozen ruff check .
./scripts/with-uv run --frozen mypy src research/r05 research/r07
./scripts/with-uv run --frozen mypy --strict src research/r05 research/r07 tests/test_r07*.py
./scripts/with-uv run --frozen mypy --strict --explicit-package-bases integrations/multica_live tests/test_r08_live.py
./scripts/with-uv run --frozen tensorshift doctor --profile config/offline.toml
shasum -a 256 -c reports/r08/evidence.sha256
git diff --check
shasum -a 256 -c reports/r07/inputs.sha256
shasum -a 256 -c reports/r05/protected.sha256
(cd dist && shasum -a 256 -c SHA256SUMS)
```

| Check | Evidence |
|---|---|
| Full PostgreSQL regression | [375 passed](../../runs/r07-r08-check.fGi2N5zE/db-final.log), zero skips in two runs. Earlier 276 plus 39 R07 and 60 R08. [99 focused tests](../../runs/r07-r08-check.fGi2N5zE/all-focused.log) passed. |
| Bridge regression | [16 passed](../../runs/r07-r08-check.fGi2N5zE/r06-test.log) and [16 per clean install](../../runs/r07-r08-check.fGi2N5zE/r06-wheels.log) with no skips. [Invariant results](../../runs/r06-wheels-1hx4nplf/invariants.json) matched R06. |
| Quality and configuration | Ruff format and lint passed. Strict typing passed for 88 source files, 92 with R07 tests, and 10 separate R08 files. [Offline doctor](../../runs/r07-r08-check.fGi2N5zE/doctor-final.log) returned fixed mock-b, local_only, 127.0.0.1:8787. |
| R08 replication | Independent repetitions of the isolated upstream renderer, cached model, Codex tool turn and PostgreSQL fault run gave identical redacted outputs. No-grant preflight and explicitly gated smoke without a supervisor each exited 1 BLOCKED and returned no grant. Missing opt-in exited 2. No live task was run. |

## Independent reviews and corrected failures

These were separate coding agents in one checkout. They were independent of the corresponding implementation author. They do not constitute external peer review.

- The archival reviewer reconstructed R05 from events and tested the new observers on old buckets, then challenged exact ties, a transient missed by the 15 s grid, delayed revisions, future data, initial state and censored follow-up. Review identified that simple ordinal slicing could drop irregular revisions. The observer now resolves irregular histories by both clocks. Initial activation sets state without adding an exposure. A competing onset censors a truncated reaction instead of silently counting a miss.
- The [independent audit author](../../research/r07/audit.py) reconstructed the Reactive FIFO, named random draws, pricing, signal history, model equations, crossing times, episode attribution, alarms and stratified uncertainty without importing production scoring or estimators. Review added duplicate-family rejection and integer rate guards. Before final, the reviewer checked all 15 source archive members, the development locks, days 1200–1343 and the 117-versus-24 sizing constraint. Independent final calculations reproduced both confirmatory intervals and 0/72 feasible first surprise warnings. A secondary gradual placebo arithmetic check differed by less than 1e−12 s under different division order. The deterministic files matched exactly.
- The two reviewers also checked the pinned Multica claim path, task authority, returned evidence, accounting and cleanup. Unknown envelope fields were initially accepted. After tightening validation, 18 additional independent perturbations and 224 field deletions failed closed. The renderer and an isolated dynamic tool are separate checks. The [R08 report](../r08/report.md) lists the missing live evidence.
- **Self-review.** An early ad hoc calibration check passed Python tuples directly to a JSON-array auditor and exited 1. Checking the persisted JSON representation passed. An initial strict history check lacked the root type context and two annotations. A later combined R08 mypy invocation exited 2 due to duplicate namespace names. Explicit package bases fixed resolution. An extra strict pass over R07 tests exited 1 on missing annotations and indirect imports. Test-only annotations and direct imports fixed it, then focused and full regressions passed. None of these test changes modified a frozen experiment input. R08 development failures and recovery are recorded separately.

No current evidence authorizes promotion, external operations or a release. Stop at TS-100.
