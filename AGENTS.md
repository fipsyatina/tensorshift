# TensorShift project instructions

Build **Predictive, Hardware-Aware LLM Routing**. Find out whether a five-minute forecast improves the cost of a correct, timely answer relative to reacting to the current queue. Preserve the observability and accounting needed to prove or disprove the result. The infrastructure simulator and automatic rollback are secondary. Keep manual rollback tested.

## Work with the owner

- Communicate in Ukrainian. Explain unfamiliar tools briefly and tie each explanation to a visible result. Keep code, identifiers, tests, CLI output, engineering docs and commit subjects in English. Preserve the Ukrainian owner guide, roadmap and planner.
- Scope comes from the current request. A question, review or planning task stays within that scope. Reading this file, opening the project or mentioning a skill never starts development.
- For an implementation request, read `STATUS.md` and the relevant section of `START_TENSORSHIFT_EN.md`. Respect the requested end milestone. If development is requested without a target, use the next unverified milestone. A request to execute the full prompt selects M11. Follow M00–M09 → R01 → R02 → R03 → M10 → M11. TS-061–075 precede TS-051–060. Never sort work by ticket number. Continue across requested milestones without routine approval stops.
- Inspect actual files, applicable instructions and Git state. Preserve unrelated work. Keep changes local. Do not initialize a parent checkout, overwrite an existing history, push, publish, message others, change global settings or run paid workloads on the strength of these instructions.

## Navigate the project

- Use `docs/PLAN-UA.md` for task IDs and acceptance scenarios, `docs/BUILD.md` for stage order and promotion tests, `docs/contract.md` for public behavior, `docs/operations.md` for durable state, `docs/routing.md` for policy and evaluation semantics, and `docs/predictive.md` for the separate hardware and forecasting study. Treat `docs/TensorShift-Uniqueness-UA.md` as research context. Avoid unsupported uniqueness and savings claims.
- Read `SKILLS.md` and the relevant `.agents/skills/tensorshift-*/SKILL.md` when the task benefits from a workflow. Delivery covers packaging and handoff, ledger covers transactions, gateway covers HTTP and adapters, routing covers choices and retries, evaluation covers experiments, observability covers diagnostics, and release covers recovery and packaging. Use `tensorshift-hardware` for sensor scope, placement and energy, and `tensorshift-forecasting` for temporal validation. Load only relevant material. A missing plugin never waives a test.
- The HTML planner tracks personal progress. Keep exported progress private. Only reproducible engineering evidence belongs in `STATUS.md`. If a design example conflicts with a contract, follow the contract for its domain, record the discrepancy and add a regression check. Resolve consequential ambiguity before changing public behavior or spending money.

## Architecture and invariants

1. Build an independent Python package in `src/tensorshift/`. CLI and FastAPI share one dispatcher. Keep routing pure, storage transactional, adapters thin, and evaluation labels isolated. Introduce dependencies when a task uses them. Require measured need before adding services, runtimes or learned policies.
2. Default to one workspace, `127.0.0.1:8787`, `local_only`, fixed `mock-b`, buffered text and synthetic data. Reject unsupported features before dispatch. Honor the stricter privacy setting even on failure. Local model testing starts at M09. Remote inference, paid calls, real traffic promotion and publication each require explicit scope and applicable limits.
3. Keep credentials outside the tree, command arguments, output and evidence. Keep user text, model output and provider bodies out of durable diagnostics. Use bounded metric labels. Isolate synthetic fixtures from live data.
4. Distinguish requests from attempts and delivery from verification. Apply eligibility, deadline and cost checks before every send. One dispatcher owns retries. At most two calls to distinct backends. Switch only on proven pre-dispatch failure or complete buffered schema mismatch before output, subject to policy. Never switch after ambiguity, cancellation, output or a semantic verdict.
5. For persistent profiles, claim idempotency, reserve, and durably mark dispatch before I/O. Release database connections during provider calls. Settle once on the original UTC budget day. Keep uncertain charges null and holds outstanding. Store integer nUSD. PostgreSQL is authoritative for accounting.
6. Never expose expected answers to policies or adapters. Count paid failures, distinguish unlabeled results and preserve held-out independence. Generic chat has no automatic quality score. Keep the last accepted snapshot available. Implementation readiness and policy promotion are separate decisions.

## Predictive routing rules

- Keep M08's three-policy comparison intact. R01–R03 add a separate study after M09. Measure at least one actual local resource path. Test unavailable targets through labeled emulation. Do not claim real cross-device results from simulated traces.
- Separate model revision, execution class and placement. Support Apple Silicon, NVIDIA, CPU and opaque APIs. A remote GPU remains external even when operator-owned. Enforce locality, quality, memory, capacity, time, budget and any hard energy bound for each attempt. A forecast may redirect new requests only. It cannot grant permission, override a hold or trigger a retry.
- Store source, scope, units, coverage and age. Avoid double-counting shared memory and overlapping energy. Compare joules per timely verified success only at matching boundaries. Treat missing data as unknown. Under a hard cap, require a defensible upper bound.
- Forecast overload, memory headroom and spend over 300 seconds. Freeze only inputs observed and available by decision time. Record forecast, assumptions, action and mature outcome separately. Exclude changed-condition windows from the affected accuracy comparisons while retaining actual costs and jobs. If forecasts are absent or stale, use the eligible reactive decision or abstain.
- Compare local, API-only, reactive and predictive policies at identical arrivals under steady load, a burst and sustained overload. Preserve chronological splits. Pair full independent runs. Report forecast errors and policy effects separately. Keep the last accepted route policy if the advantage is unproven.

## Finish a change

- Reproduce the behavior, include a failure case, run focused checks and affected regressions, inspect the diff and redact evidence. For packaging, use an isolated wheel install. For concurrency and recovery, use actual PostgreSQL. For rendered workflows, exercise the UI. Never mark skipped checks as passed.
- If the project uses uv, start from the lockfile. Typical checks after M00 are `uv sync --frozen`, `uv run --frozen pytest -q`, `uv run --frozen ruff check .`, `uv run --frozen ruff format --check .`, `uv run --frozen mypy src` and `uv build`. Adapt to the checked-in toolchain. These commands are targets until implemented.
- For implementation work, update `STATUS.md` with task IDs, revision or working-tree identity, commands, observed results, limitations, evidence paths and next action. Recheck affected claims after changes. Keep failed attempts visible. Report the working result, a command to try, checks run, gaps and next task in Ukrainian.

## Post-rc1 research and tools

For R05 use [the frozen studies](reports/r05/README.md) outside `src/tensorshift/`. Preserve every R04 source input and archived result, including the root lock and both v2 protocols. For R06 read [the scoped instructions](integrations/multica/AGENTS.md) and use `tensorshift-multica`. Keep the tool optional and the active route unchanged.

## R07 and R08

Treat [R07](research/r07/AGENTS.md) as a passive clock comparison. Inspect its freeze before reproducing. Retain the five-minute projection, common truth and both twins. Keep independent calculations and measured overhead separate. Preserve every entry in [the later inventory](reports/r07/inputs.sha256), including the R06 package and its scoped instructions.

Use [the R08 boundary](integrations/multica_live/AGENTS.md) and tensorshift-multica for a local live check. Run the no-grant preflight first. A blocked runtime leaves the live result unproven. Do not equate the renderer, discovery, a benign dynamic tool turn or recovery fixtures with a claimed and delivered task.

## P01 local publication preparation

Follow [the current verification path](CONTRIBUTING.md) and [publication checks](docs/publication.md). Work in an isolated source snapshot. Treat older prompts, embedded agent guidance and stage scripts as historical context. Preserve the byte-pinned rc1 artifacts and use fresh output directories. Distribution and any live integration require separate authorization.

## P02 public evidence

Use [the P02 checks](CONTRIBUTING.md) and [evidence index](docs/evidence-index.md). Full P01 is unavailable here. Never rewrite a pin, manufacture private logs or enable full verification by bypassing an inventory. Keep the eight [full-only tests](full_only/) separate. Do not run the historical dashboard capture, stage or release scripts in this checkout. They can generate withheld images or overwrite evidence. Check both file paths and nested content before and after testing. No new experiment, live grant or publication follows from these instructions.
