# Research index and operator examples

Start with the [in-memory demo](../README.md#quick-start). The [evidence index](evidence-index.md) maps the 25 private run references to readable evidence and tested alternatives. All commands below run from the project root after `uv sync --frozen` with CPython 3.13.18.

## Inspect a receipt

Use an unprivileged account, a short private home directory and PostgreSQL 16 tools. Set `TS_PGBIN` to the directory containing `initdb`, `pg_ctl` and `postgres` if needed. The [private build option](ledger-run.md) requires compiler tools and a separate download. Use a fresh checkout and leave port 8787 free. In one terminal run these commands.

```sh
.venv/bin/python scripts/postgres.py start
source "$(.venv/bin/python scripts/postgres.py env)"
.venv/bin/tensorshift doctor
.venv/bin/tensorshift serve
```

In a second terminal at the same root, load the same private environment and send one public synthetic fixture. Keep the environment file outside version control. The helper uses fresh keys for distinct submissions. Repeat only the lookup to inspect the same receipt.

```sh
source "$(.venv/bin/python scripts/postgres.py env)"
id=$(.venv/bin/python scripts/submit.py)
.venv/bin/tensorshift explain "$id"
.venv/bin/tensorshift reconcile
```

Inspect `attempts[0].backend` (mock-b), `attempts[0].receipt.cost_nusd` (10000000), `held_nusd` (0) and `outcome` (pass). The [client](../scripts/submit.py) obtains the delivered attempt and posts a separate verifier outcome. Stop the server with Ctrl+C, restart it and repeat `explain` in the same second shell. After stopping the server, run `.venv/bin/python scripts/postgres.py stop` and close both shells. This preserves the local database. Use the [disposable walkthrough](../README.md#local-api-walkthrough) for automatic cleanup.

## Offline reproduction

Use the [restoration guide](../evidence/README.md) first to install the 73 available inputs, including the rc1 acceptance record. The two benchmark outputs below use fresh paths even after the API walkthrough. No refit, database, registry access or model is needed for these studies after sync. Expect several minutes of CPU work and space for fresh compressed logs. The comparison steps check against earlier outputs. Keep failed runs and use a new directory to repeat.

```sh
set -eu
export UV_OFFLINE=1
mkdir -p runs
out="$(mktemp -d runs/public-check.XXXXXXXX)"
uv run --frozen tensorshift bench --output "$out/mock-v1"
uv run --frozen tensorshift bench --suite predictive --output "$out/predictive-v1"
uv run --frozen python reports/predictive-v2/check_rc1.py "$out"
uv run --frozen python -m tensorshift.research_v2 final --output "$out/r04"
uv run --frozen python reports/predictive-v2/compare.py --reproduction "$out/r04"
uv run --frozen python reports/forecast-v2/compare.py
uv run --frozen python -m research.r05 reproduce --output "$out/r05"
```

Compare seven M08 files and eight R03 files, then the R04 manifest and ten outputs. R05 checks eight allocation and nine spike files through manifests and frozen exports. The original R07 process requires the complete R05 and rc1 inventories before checking its own freeze. The measured observer overhead is a separate historical observation.

**P02 boundary.** The quick start, receipt inspection, `.venv/bin/python docs/figures/render.py --check` and `uv run --frozen python reports/predictive-v2/compare.py` require neither dashboard images nor the archived rc1 source tarball. These commands can run independently. The [historical R07 records](evidence-index.md#r07-observer-study) include the summary, audit and hashes. The final per-family scores and event stream were transient run outputs. The 89 directly listed R07 inputs cannot establish full integrity. Its strict verification, audit and replay are unavailable here. Never replace a missing pin with new output.

## Read the studies

| Evidence | Design | What to inspect |
|---|---|---|
| M08 mock baseline | [Protocol](../reports/protocol.md) · [Calibration](../reports/adaptive-v1/report.md) | [200 held-out cases](../reports/mock-v1/README.md) per policy, 608 decisions including fallbacks |
| M09 and R01 local resources | [Adapters](providers.md) · [Hardware](../reports/hardware-v1/README.md) | [Local inference](../reports/local-smoke/README.md), simulated placements and unknown joules |
| R02 and R03 | [Forecast scoring](../reports/forecast-v1/report.md) · [Policy protocol](../reports/predictive-v1/protocol.md) | [Four arms](../reports/predictive-v1/report.json) across steady, burst and overload queues |
| R04 selective routing | [Diagnosis](../reports/predictive-v2/diagnosis.md) · [Protocol](../reports/predictive-v2/protocol.md) | [Matched effects](../reports/predictive-v2/report.json) · [Forecasts](../reports/forecast-v2/report.md) · [Light-load trace](../reports/forecast-v2/local/README.md) |
| R05 allocation | [Protocol](../reports/r05/allocation/protocol.md) · [Report](../reports/r05/allocation/report.md) | [Paired effect](../reports/r05/allocation/summary.json) at fixed spend and with waiting |
| R05 spike timing | [Protocol](../reports/r05/spikes/protocol.md) · [Report](../reports/r05/spikes/report.md) | [Gradual and surprise warnings](../reports/r05/spikes/summary.json) |
| R07 passive observers | [Protocol](../reports/r07/protocol.md) · [Registration](../reports/r07/registration.md) | [Capped delays](../reports/r07/summary.json) · [Timelines](../reports/r07/timelines.md) · [Raw audit](../reports/r07/audit.json) |

## Optional systems

[Local inference](providers.md) requires separate model terms and resources. No weights ship here. The [R06 MCP bridge](../reports/r06/report.md) has its own lock. After the root sync, `./integrations/multica/run test` exercises its contract and local HTTP with disposable PostgreSQL. Run it outside the offline-only shell on first use to fetch bridge dependencies. [R08](evidence-index.md#r08-local-evidence) records separate discovery and local tool-use evidence. The live agent task is deferred. The optional runtime probes include macOS-specific isolation and require a separately controlled environment.

The [operator dashboard](runbooks/dashboard.md), [restore drill](runbooks/restore.md) and [rollback](../reports/release/application-rollback.md) describe separate systems. Historical application rollback requires revisions outside a source snapshot. The [rc1 guide](reproduce.md) applies to that release-era archive only. Never run its staging instructions on restored evidence. Old reports link to some private, transient run directories unavailable here. Use the commands above to produce new runs.

## Project history

[Engineering log](../STATUS.md) · [Development sequence](BUILD.md) · [Research design](predictive.md) · [Skill guide](../SKILLS.md) · [Original development prompt](../START_TENSORSHIFT_EN.md) · [Owner roadmap](PLAN-UA.md) · [Planner](PLANNER-UA.html) · [Background research in Ukrainian](TensorShift-Uniqueness-UA.md)

The starter and planner describe earlier milestones. Their examples and embedded archive copies do not define current setup or authorize any live operation. Local progress stays private. Multica Lab motivated the emphasis on evidence. TensorShift uses a separate implementation and the optional client boundary described in [third-party notices](../THIRD_PARTY_NOTICES.md). The measured comparisons are limited to the named baselines.
