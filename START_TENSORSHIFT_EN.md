# TensorShift · English development prompt

You are the lead engineer for TensorShift, an independent observability platform for **Predictive, Hardware-Aware LLM Routing**. Work in the existing `tensorshift/` project. Build a working, tested local product in small verifiable steps. Use the existing design files. Preserve the owner's changes. Communicate with the owner in Ukrainian and produce engineering artifacts in English.

## Execution agreement

This is an implementation brief. Activate it when the owner asks you to execute it. Merely reviewing this document authorizes no implementation. For a request to execute this entire brief, the inclusive target is **M11, local v1.0**. A narrower request sets its own end point. Follow the 15 stages in build order, M00–M09 → R01 → R02 → R03 → M10 → M11. Complete TS-061–075 before TS-051–060. The original task IDs remain stable. Use the following common targets.

| Inclusive target | User-visible result |
|---|---|
| M00 | An installed command, safe configuration and a clean-environment check |
| M01 | A repeatable demonstration with two mock backends and ten orders |
| M03 | v0.1 with the PostgreSQL ledger, API and persistent explanations |
| M05 | v0.2 with measured attempts, eligibility rules and bounded fallback |
| M08 | v0.3 offline MVP with three policies, paired benchmarking and replay |
| M09 | One real local model and a tested compatible emulator |
| R01 | Device profiles, placement rules and energy accounting |
| R02 | Five-minute overload, memory and spend forecasts checked against observations |
| R03 | Reproducible predictive versus reactive routing study |
| M10 | v0.4 operator dashboard including forecast errors and energy coverage |
| M11 | v1.0 staged locally with reliability, recovery and installation evidence |

When starting or resuming, read `AGENTS.md`, `STATUS.md`, `SKILLS.md` and `docs/BUILD.md`. Inspect the tree, Git boundaries, existing tests and uncommitted changes. Match the requested scope to the first unverified prerequisite. Check earlier evidence against the current revision. Preserve results that still apply. Read the corresponding section in `docs/PLAN-UA.md` and the domain specifications in `docs/contract.md`, `docs/operations.md` `docs/routing.md` and `docs/predictive.md` as you reach them. The background analysis in `docs/TensorShift-Uniqueness-UA.md` motivates a testable hypothesis. Never infer unique market position from it.

Record the requested target in `STATUS.md` during implementation. Give the owner a short Ukrainian update explaining the first observable result and how you will test it. Start work in the same turn. Continue through the agreed target, including tests, fixes, documentation and evidence. A plan, skeleton, green unit suite or first milestone alone is insufficient for a larger target. Never skip a failed prerequisite to report a later release as complete.

For a real blocker, isolate it with a reproducible check, try a safe alternative, complete independent work within scope and preserve the failed evidence. Distinguish a missing prerequisite from a product defect. Ask for a decision only where the owner must choose or authorize an action. On a session boundary leave the exact next command, task, unresolved state and original target. On resume, inspect before repeating any actions that could incur cost or destroy state.

## What success means

The main question is whether a five-minute forecast of overload, memory pressure and spending can improve cost per **correct, timely answer** relative to a router using only the current state. Build the first offline benchmark to establish correctness. Then compare a reactive decision with a predictive one on matched workloads. Evaluate the quality of the forecast separately from the value of acting on it. Broader infrastructure simulation and autonomous rollback are secondary. Preserve the tested manual rollback path.

A developer should be able to submit a text order, see which model was selected and why, inspect every charged attempt, verify the answer independently, then compare policies on the same held-out inputs. Test the hypothesis that adaptive routing lowers cost per verified result under explicit quality, locality, latency and budget constraints. Report a loss or inconclusive result honestly. Keep the existing default when the evidence falls short.

Use this synthetic smoke case.

```text
Order TS-101 contains one notebook. Total USD 12.50.
```

```json
{"order_id":"TS-101","total_cents":1250,"currency":"USD"}
```

A response with 1251 cents is structurally valid but wrong. In an API test it may arrive with HTTP 200. Only the evaluator sees the expected amount. A later semantic verdict must never trigger another provider call. Show delivery, schema status, verified meaning, latency and spend separately.

## Working model

- Keep one Python package, one trusted local workspace, one FastAPI listener on `127.0.0.1:8787` and a PostgreSQL journal starting at M02. M00 and M01 must run without a database. Keep their in-memory demonstration available. Default to `fixed` with `mock-b`, `local_only` and external inference disabled.
- Use `src/tensorshift/cli.py` and `api/` for transport, `services/` for shared orchestration, `routing/` for pure decisions, `adapters/` for provider protocols, `billing/` and `storage/` for accounting, `evaluation/` for independent verification and experiments, `telemetry/` for sanitized diagnostics, `hardware/` for execution profiles and `forecasting/` for immutable predictions and matched observations. Add modules as behavior arrives. Keep migrations, operator configuration, fixtures and tests separate.
- Introduce dependencies only as needed. Prefer uv, pytest, Ruff and mypy for the Python workflow, SQLAlchemy and Alembic for the PostgreSQL path, HTTPX for explicit network boundaries and Compose for local services. Test the actual selected stack. Keep Go, Redis, ClickHouse, Kubernetes, learned routing and a custom frontend behind measured requirements and separate decisions.
- Use a single shared dispatcher. Apply permission, privacy, capability, context, readiness, time and bounded cost checks before each send. Take immutable snapshots of all decision inputs. Use UTC for durable instants and a monotonic clock for budgets of elapsed time. Keep real inputs entirely outside synthetic datasets.
- Use repository skills from `.agents/skills/` for their specific tasks. Read applicable instructions before editing. The four optional plugin skills listed in `SKILLS.md` can supplement design and QA. TensorShift must work independently of Vercel, Supabase hosting and other gateways.
- Parallelize independent investigations or tests when agents are available. Assign distinct files and a defined question. Keep one integration owner for shared contracts, migrations, lockfiles and status. For accounting, routing, privacy and release changes, have a reviewer challenge an actual failure case when feasible. Reproduce findings before accepting fixes. When working alone, run the equivalent checks and identify the review as self-review.
- Work locally. Dependency setup may use the approved development tooling. Exercise model behavior with mocks through M08. M09 requires real local evidence. Keep external inference, metered calls, policy activation on live traffic, public deployment, repository publication, package distribution and outreach outside this brief. Never infer permission from a token, configuration value or installed client.

## Milestone instructions

The bold task IDs correspond to the existing backlog. Use the acceptance check at the end of each stage along with its individual task requirements. For partial work, report each task separately.

### M00 · Reproducible project foundation

Use `tensorshift-delivery`. Work inside the existing folder. Do not create a second nested project.

- **TS-001** Update the README with the product question, order example, assumptions and exclusions. Write `docs/decisions/001-local.md` for one Python service, a single workspace, in-memory bootstrap and later PostgreSQL. If repository setup is part of the task and this is a standalone folder without a parent checkout, initialize local Git only.
- **TS-002** Inspect Python and Git paths and available tooling. Select and pin one supported interpreter. Create `pyproject.toml`, an isolated environment, the `src/tensorshift` package, tests and a reproducible dependency lock. Record how to select the same interpreter in the editor. Leave global Python settings alone.
- **TS-003** Register `tensorshift = "tensorshift.cli:main"` in `[project.scripts]`. Implement `--help`, `--version` and `doctor`. Check only dependencies that exist at this stage. Make valid operation exit 0, failed checks exit 1 and invalid arguments exit 2.
- **TS-004** Supply an offline example profile with loopback, external traffic disabled and a fixed mock baseline. Ignore secrets, local environments, caches, dumps, personal planner exports and private diagnostics. Block external destinations in offline tests. Redact both output streams and exceptions.
- **TS-005** Add lint, format, type, unit and clean-install checks plus a CI definition that needs no provider credentials. Build a wheel, install that exact file into another empty environment, clear source-path overrides and run the installed command outside the checkout.

**Verify** the imported module location and command version. Exercise a valid profile, a broken profile, an unknown option and a planted synthetic secret. Record actual exit codes, output safety and tool versions. Explain in Ukrainian how a Python import differs from a shell command. Mark routing as pending at this point.

### M01 · A repeatable offline prototype

Use `tensorshift-delivery`, `tensorshift-routing` and the smoke section of `tensorshift-evaluation`.

- **TS-006** Define typed Request, Attempt, Decision, Usage and Outcome records in `domain.py`. Distinguish an unavailable measurement, a zero charge, an unverified result and a verified failure.
- **TS-007** Define adapter operations for capabilities, bounded quote and completion. Return typed errors, usage origin, model revision and timing. Expose only pre-dispatch information to a policy.
- **TS-008** Implement deterministic `mock-a` and `mock-b` using a seed and controlled clock. Include valid, extra-field, wrong-total, delayed and confirmed pre-dispatch failure cases. Quote 3,000,000 and 10,000,000 synthetic nUSD per call respectively.
- **TS-009** Implement fixed B and the strict extraction schema. Parse one JSON object with exactly three fields. Reject duplicate keys, blank IDs, extra fields, booleans, negative or noninteger cents and invalid uppercase three-letter currencies. Compare all fields to hidden answers only after delivery. Generic chat stays unverified.
- **TS-010** Add `tensorshift demo` and ten synthetic smoke orders. Exercise both mocks in isolated fixture runs while keeping B as the default. Show IDs, selection reasons, simulated charges, timing and verdicts. Do not invent fallback behavior ahead of M05.

**Verify** two runs produce the same decisions, costs and outcomes after normalizing volatile IDs and timestamps. Demonstrate the one-cent failure and invalid JSON separately. Confirm no network, credentials or database are needed. Label the in-memory IDs as temporary. For a later cross-process `explain` walkthrough, use an ID from the PostgreSQL-backed service at M03 or later. Revisit estimates only if actual work time is available.

### M02 · PostgreSQL journal and budget controls

Use `tensorshift-ledger`. Follow the SQL and recovery rules in `docs/operations.md`.

- **TS-011** Provision isolated local PostgreSQL, readiness checks, migration ownership and a limited application role. Add Alembic migrations from an empty database. Keep the in-memory smoke profile.
- **TS-012** Implement requests, attempts, budgets and settlements. Enforce unique scoped keys, attempt ordinals 1 and 2, one delivered attempt and one immutable receipt per resolved attempt. Keep versioned decision metadata, reasons and snapshots available after restart.
- **TS-013** Store integer USD nanodollars, with 1 USD equal to 1,000,000,000 nUSD. Calculate quotes exactly, round upper bounds up, reject overflow and unbounded prices under a hard cap. Distinguish held, settled and uncertain amounts. Keep unknown costs null.
- **TS-014** Lock in a consistent order, check request and UTC daily caps and create the hold with its attempt atomically. Commit a guarded dispatch marker before sending. Release the database connection during I/O. Settle once on the original UTC day, including paid failures. Block further admission on an actual overcharge and preserve the true amount.
- **TS-015** Race independent database sessions for the last 10,000,000 nUSD. Exercise duplicate receipts, restart before and after the send marker, lost acknowledgment, rollover and unresolved holds. Add a reconciliation report and inspect representative SQL plans and transaction durations.

**Verify** two distinct requests needing the last allowance yield one admission. A duplicate receipt changes nothing. A crash before dispatch allows safe release only after preventing dispatch. Ambiguous work keeps its hold and cannot be sent again. Use real PostgreSQL for these checks.

### M03 · v0.1 local API and explanations

Use `tensorshift-gateway` and `tensorshift-ledger`. Keep `docs/contract.md` and the generated OpenAPI schema consistent.

- **TS-016** Add `serve`, loopback FastAPI, body and concurrency limits, public `/healthz` and `/readyz`. Check migrations, policy and permitted adapter readiness without inference. Separate client and verifier bearer tokens. Keep secrets out of arguments and logs.
- **TS-017** Implement `POST /v1/chat/completions` for only `tensorshift/auto` and buffered text. Validate task, final user message, supported roles, privacy and mutually exclusive token aliases. Reject tools, images, streaming, extra fields and unsupported choices before dispatch. Include request IDs on errors.
- **TS-018** Claim `Idempotency-Key` atomically. Compare keyed normalized client fingerprints excluding mutable defaults. Return 409 on conflict, 202 on active match and 200 with only original ID and status on terminal match. Preserve deduplication for at least seven days and across restarts.
- **TS-019** Add `GET /v1/requests/{request_id}` and `tensorshift explain <request_id>` over the same protected metadata. Include eligibility reasons, budget, ordered attempts, versions, cost source, unknowns and verification. Exclude private payloads.
- **TS-020** Restrict `POST /v1/outcomes` to the verifier. Validate the delivered attempt, dataset and validator versions. Accept an identical repeat once, reject conflicting changes and prevent duplicate successes.

**Verify** 401, 403, 404, 409 and 422 cases, oversized input and race behavior. Repeat the canonical order after restart and inspect its explanation. No duplicate may cause a new bill. A client cannot weaken server locality.

Before freezing the wire format, document how to resolve overlapping error cases in the contract and its tests. In particular, distinguish a schema failure with no usable output from a subsequent budget denial, and distinguish a lost upstream reply from a confirmed deadline expiry. A request can be terminal for routing while its bill is still pending. Resubmit the same key after routing closes and verify a metadata-only response with no new send.

### M04 · Observability and private diagnostics

Use `tensorshift-observability` and reconcile the instrumented path against PostgreSQL.

- **TS-021** Add an OpenTelemetry root span per job and child spans for selection, reservation, calls and checks. Link delayed verification separately. Pin the semantic convention version.
- **TS-022** Protect `/metrics`. Count requests, attempts, spend, cap denials, fallback reasons, unknown holds and verification coverage. Use bounded labels and duration histograms in seconds.
- **TS-023** Measure end-to-end p50 and p95 for all jobs. Also show successful jobs separately. Record time to first token only from an actual adapter event.
- **TS-024** Add optional Compose profiles for a collector, Prometheus and a first Grafana view. Connect a failure category to protected diagnosis and `explain`. Use the journal for historical spending.
- **TS-025** Inject unique synthetic input, output, token and exception markers. Search stored records and all diagnostic surfaces. Interrupt the collector, verify bounded queuing, observe drops and restore export.

**Verify** the known cohort across logs, protected traces, metrics and receipts. Check 10,000 varying IDs cannot create one metric series per request. Collector failure must leave backend calls and billing unchanged.

### M05 · v0.2 controlled fallback

Use `tensorshift-routing` with `tensorshift-gateway` and `tensorshift-ledger` for integration tests.

- **TS-026** Define a versioned catalog with backend ID, model revision, capabilities, context, locality, bounded prices and readiness. Accept only configured destinations.
- **TS-027** Apply hard filters before every attempt and preserve stable rejection reasons. Deny when required bounds cannot be established. Never leave a local-only environment during a failure.
- **TS-028** Implement fixed B and cheapest eligible at equal output allowance, with stable ID tie-breaking. Fixed abstains when B is excluded before selection. Distinguish filtering from fallback after an attempted primary.
- **TS-029** Centralize retries in the dispatcher. Disable hidden ones. Allow at most two distinct backend calls within 10 seconds total, at most 5 seconds each and 20,000,000 synthetic nUSD per request. Only confirmed pre-dispatch failure or schema rejection of a complete buffered response may permit an alternative before output. Recheck constraints and reserve again.
- **TS-030** Inject bad JSON, post-dispatch timeout, cancellation, 429, 5xx, no eligible route and disconnection after output starts. A status code alone cannot establish that the provider never started. Verify adapter counts, reason codes, reservations, final error mapping and receipts.

**Verify** A's charged invalid response followed by B's success gives one job, two attempts, 13,000,000 nUSD, zero remaining holds and one success after duplicate verification. A 12,000,000 cap blocks B. No switch after uncertain delivery, semantic verdict, cancellation or output. No third call.

### M06 · Establish a fair benchmark

Use `tensorshift-evaluation`. Keep the final labels sealed.

- **TS-031** Generate 500 deterministic synthetic orders in `datasets/orders-v1/`. Split both single-item and multi-item strata into 100 calibration, 50 validation and 100 held-out cases each. Keep variants together.
- **TS-032** Version the generator, manifest, validator and hidden answers. Test for overlapping IDs, related variants, duplicate inputs and leakage into features. Restrict exact field comparisons to the evaluator.
- **TS-033** Write `reports/protocol.md` before collecting results. Pin seed, versions, parser, templates, decoding, prices, caps, endpoint order, missing-data handling, baselines, intervals and decision thresholds. Resolve any pending threshold decision before unsealing held-out outcomes.
- **TS-034** Collect both backends once per calibration case with fallback disabled. Counterbalance order and preserve failed observations, timing, cost source and data collection expense.
- **TS-035** Implement `tensorshift bench` for fixed and cheapest on validation. Export JSON and Markdown by policy and stratum. A separate mock ledger may use USD 100 in synthetic daily credit. Keep such credit isolated from real providers.

**Verify** 200 calibration cases yield 400 first-attempt observations. Validation contains 100 cases. The final 200 stay untouched by tuning. Show undefined ratios for zero successes and incomplete spend for unknown bills. Repeat the mock run from pinned inputs.

### M07 · Adaptive decisions and passive shadow

Use `tensorshift-routing` and `tensorshift-evaluation`. Evaluate against validation only.

- **TS-036** Build immutable snapshots grouped by stratum, backend, model revision, parser, prompt, decoding, dataset and validator. Include first-attempt failures. Pin price and policy versions. Preserve the previous accepted snapshot.
- **TS-037** Apply the one-sided 95% Wilson lower bound from `docs/routing.md` at full precision. Require 100 matched distinct calibration cases per candidate and stratum and a lower bound of at least 0.90. During cold start or unknown classification use eligible fixed B without an alternate, otherwise abstain. Never use sparse data to reinstate a candidate already shown to fail.
- **TS-038** Rank qualifying candidates by calibration spend per verified first-attempt success, then lower p95, then stable ID. Count all attempts when evaluating the end-to-end policy.
- **TS-039** Extend explanations with sample counts, bounds, thresholds, scores and versions. Record the shadow proposal while the baseline serves the only live decision. No shadow calls or incremental charges.
- **TS-040** Validate, freeze the protocol and all policies, test atomic rollback and preserve eligibility checks across rollback. Recalibrate on changes to model behavior, prompt, parser or verifier. Revalue prices only with complete usage and a recorded version change.

**Verify** 99 matched cases use eligible B alone. At 100 cases, 94 successes fail the threshold and 95 pass. With 96 versus 99 at mock prices, A wins. A separate stratum may require B. A forbidden candidate never wins. Compare shadow-enabled and baseline-only call counts.

### M08 · v0.3 offline MVP

Use `tensorshift-evaluation`. Run the predeclared experiment independently of the routing implementation.

- **TS-041** Add `schemas/event-v1.json`. Preserve frozen pre-call features, candidates, constraints, versions and selection separately from attempt events, elapsed time, cost and eventual verification. Keep events sanitized.
- **TS-042** Implement `tensorshift replay` without network I/O. Reproduce the original decision from its snapshot. Mark unobserved alternatives unknown. Label counterfactual estimates and coverage. A direct call cannot establish a second attempt's latency on another path.
- **TS-043** Once frozen, run fixed, cheapest and adaptive independently on the same 200 held-out orders. Balance execution order. Use distinct logical keys by run, policy and case. Report all 600 jobs, actual attempts, rejections, failures, coverage and collection costs. Keep test results out of future tuning.
- **TS-044** Resample case IDs within strata with all paired outcomes intact. Use a fixed seed and 2,000 replicates for 95% intervals. Recompute ratios of totals and choose the cheaper qualifying baseline inside each replicate. Also compare to each qualifying baseline. Disclose undefined estimates.
- **TS-045** Package `reports/mock-v1/` with an input manifest, reproducible commands, environment, comparison script, reconciled totals, limitations and four demonstrations covering A, B, fallback and sparse evidence.

**Verify** the separate 100-order accounting fixture gives 104 calls and USD 0.340 for A-first, 101 calls and USD 1.003 for B-first, and 99 verified successes each. Removing an alternative observation increases unknowns. Run the named acceptance tests in `docs/routing.md` and reproduce the frozen experiment from a clean copy before introducing real providers.

#### Promotion decision

Use `docs/BUILD.md` and the predeclared protocol. Report success as verified jobs over all submitted jobs. A missing label stays unknown. Include every paid attempt in cost per verified job. Show nearest-rank p95 for all jobs from admission to terminal state and successful jobs separately. Keep the following proposed synthetic thresholds explicit.

| Dimension | Required evidence for a positive recommendation |
|---|---|
| Integrity | All charges and final outcomes accounted for, no privacy breach or cap violation |
| Quality | At least 90% verified success in each stratum and a paired 95% lower bound on overall adaptive minus fixed success of at least −2 percentage points |
| Latency | End-to-end p95 at most 10 seconds and at most 1.20 times fixed p95 |
| Cost | Upper paired 95% bound on adaptive cost per verified result minus the cheaper qualifying baseline strictly below zero |

When a condition fails, evidence is insufficient, a ratio is undefined or neither baseline qualifies, retain the last accepted policy and explain why. The offline MVP may still be a successful engineering deliverable. A new test-informed rule requires a new independent test set. Any real rollout needs fresh calibration, independent evaluation, passive shadow and an explicit operator decision.

### M09 · Real local inference and provider emulation

Use `tensorshift-gateway`. Proceed after M08 reproduces cleanly.

- **TS-046** Inspect local capacity and model terms. Select a suitable available Ollama model. Record hardware, revision, context and settings. Classify supported `ITEM` records in the final user message with the same versioned parser used in calibration. Test ambiguous and malformed inputs. Run a small synthetic local probe.
- **TS-047** Separate measured local runtime and resource use from estimated compute cost and provider invoices. State assumptions explicitly. Leave unavailable usage unknown.
- **TS-048** Implement one configurable compatible text adapter. Use a loopback HTTP emulator for request mapping, usage, timeout, cancellation, redirects, errors and missing fields. Keep credentials outside command arguments. No hidden retries.
- **TS-049** Verify allowlisting, strict locality, independent explicit enablement, bounded quotes and applicable budgets before any external use. Prove a failed local route cannot silently move externally. The emulator suffices for the external adapter contract.
- **TS-050** Record cold and warm runs on 20 public synthetic inputs with a real local model. Pair two models when available. Identify each result as emulator, actual local inference or separately authorized remote evidence.

**Verify** local-mode traffic stays local. A missing model leaves the real-inference requirement open. Never substitute mock results or activate an adaptive policy from a smoke test. Never require a paid API to finish the local product.

### R01 · Hardware, placement and energy

Read `docs/predictive.md` and use `tensorshift-hardware` with `tensorshift-observability`. Start from M09's real local model. Use sanitized fixtures and isolated emulators for unavailable targets.

- **TS-061** Version the execution target by model revision, runtime, precision, context, hardware and placement. Cover Apple Silicon acceleration, NVIDIA, CPU and APIs with unknown hardware. Confirm where processing occurs. A remote GPU remains external even when owned by the operator.
- **TS-062** Capture timestamped queue depth, service rate, waiting time, active work, utilization by resource and memory headroom per pool in bytes. Track both observation and availability times. Identify shared memory. Test a race for the last usable capacity, missing readings, clock order and stale signals.
- **TS-063** Measure energy from a valid cumulative counter or integrate power over elapsed time. Record device boundary, cadence, idle treatment, missing intervals and allocation method. Test concurrent workloads, sensor failure and reset. Reconcile allocated and unassigned energy to the whole interval.
- **TS-064** Report money and energy per timely verified result including failed and alternate work. Keep synthetic prices, local estimates and actual bills separate. Compare joules only at matching boundaries and coverage. Omit an inconsistent soft energy comparison. Reject candidates lacking a defensible bound under a hard energy limit.
- **TS-065** Produce a per-target evidence matrix with measured, modeled, emulated and unknown fields. Run at least one actual local resource trace. Exercise external profiles through the isolated test harness. A missing power meter leaves real joules unknown. Keep test-fixture arithmetic explicit.

**Verify** 20 W for 10 s gives a gross 200 J for a shared interval. Two timely verified jobs and one failure yield 100 J per success. Never compare whole-machine Mac readings directly with GPU-only NVIDIA readings. Under `local_only`, prove both remote GPU and cloud API are excluded.

### R02 · Forecast and verify the next five minutes

Use `tensorshift-forecasting`. Build a deterministic clock-driven test before selecting an estimator.

- **TS-066** Predeclare the 300-second horizon, overload and low-memory thresholds, cost basis, minimum observation coverage and expiration rule. Target peak queue, deadline risk, minimum memory headroom, time to threshold and spend under a stated allocation.
- **TS-067** Start with last-state persistence and recent spend rate. Challenge these with a trailing trend or exponentially smoothed estimate. Only use observations with event and availability times at or before issue time. Hide future arrivals, later labels and corrected readings from the decision.
- **TS-068** Persist an immutable versioned forecast before selection. Record the assumed allocation, target, time window, thresholds and snapshot. Link it to the actual decision, shadow proposal and later results separately. A prediction never settles a bill.
- **TS-069** Reconcile each mature window against matching target, version and conditions. Track delayed receipts and missing sensors per outcome. When a reroute changes the assumed load, retain the realized outcome and flag the intervention. Do not count an avoided peak as a demonstrated false alarm.
- **TS-070** Validate chronologically with later untouched periods and no target windows crossing split boundaries. Report forecast coverage, mean absolute error in each target's units, bias, event precision and recall, false alarms, missed breaches and warning lead time. Compare against persistence and report undefined metrics honestly.

**Verify** changing a future event or a late arrival cannot affect a 12:00 forecast. Use the 12:05 fixture in `docs/predictive.md` to recover absolute errors of 2 queued jobs, 0.5 GiB and 3,000,000 nUSD. A changed-allocation window stays visible with distinct scoring eligibility.

### R03 · Test proactive hybrid routing

Use `tensorshift-forecasting`, `tensorshift-routing`, `tensorshift-hardware` and `tensorshift-evaluation`. Keep R03 results independent from the original M08 benchmark.

- **TS-071** Implement local, API-only, reactive and predictive strategies under identical quality, placement, price, deadline, memory, energy and fallback rules. A private request to the API-only arm stays in the denominator as a rejection. The reactive and predictive arms differ only in forecast use.
- **TS-072** After hard filters, apply forecast risk to new work only. Rank feasible candidates by expected comparable cost per timely verified success, then compatible energy, latency and ID. Declare entry and recovery thresholds and dwell time to avoid oscillation. Revert to eligible reactive selection when signals expire. Never bypass current eligibility or start a retry on a forecast.
- **TS-073** Run passive shadow and offline replay first. Demonstrate a MacBook at 78% accelerator utilization with a growing queue, remote NVIDIA and a faster but more expensive API. Compare private and allowed synthetic profiles. Show decisions before the peak and independent observations afterward. Log no additional sends or reservations for shadow.
- **TS-074** Implement `tensorshift bench --suite predictive`. Execute the four policies on identical steady, short-burst and sustained-overload traces with fresh state, matched arrivals and independent budgets. Freeze the protocol, use independent time periods and replace any test data used for tuning. Label simulated, emulated, local and remote results separately.
- **TS-075** Save the manifest and comparison under `reports/predictive-v1/`. Show p95, denials, timely verified rate, all-attempt cost, comparable energy, forecast errors and uncertainty. Compare predictive minus reactive using paired independent trace repetitions and `docs/predictive.md` gates. Retain the accepted default on an inconclusive or negative result. Exercise manual rollback.

**Verify** all 12 strategy and workload combinations per repeat. Stale input reproduces reactive behavior. An eligible emulated GPU may receive new work before a peak when permitted. Private traffic stays on this host or is declined. No real external traffic is required. Separate forecast accuracy from the effect of rerouting and keep both conclusions in the report.

### M10 · v0.4 operator dashboard

Use `tensorshift-observability` and the available visualization and browser workflows in `SKILLS.md`.

- **TS-051** Build Grafana panels for jobs, attempts, verified successes, coverage, p95, known spend, unresolved amounts and last successful refresh. Separate mock, local estimate and billed data. Add queue pressure and minimum memory headroom.
- **TS-052** Compare by policy and stratum. Expose denominators, failures, version boundaries and cost per verified result. Suppress misleading aggregates across incompatible cohorts. Include reactive versus predictive outcomes, energy scope and coverage.
- **TS-053** Connect a signal to the affected route and a protected request lookup. Show the forecast as issued, the served action, mature observation, error and intervention flag. Use a read-only role with sanitized views. Avoid prompt text, tokens and request IDs as metric labels.
- **TS-054** Test local alerts for 80% of the daily allowance, an unresolved charge older than 15 minutes and elevated failures above a declared minimum volume. Inject a memory false alarm and a missed peak. Verify deduplication and recovery with external notifications disabled.
- **TS-055** Exercise rendered workflows at 390 and 1440 px, keyboard navigation, contrast, empty data, collector outage and reconnection. Refresh every 15 seconds for the demo. Mark data stale after 45 seconds. Keep important values available without hover. Distinguish stale forecasts from a disconnected sensor.

**Verify** the same fixed window in Grafana, PostgreSQL and CSV. On outage, show the last good timestamp and source state. Record whether an operator can trace a failure to its receipt and diagnostic command. Keep the current CLI and Grafana unless a documented unmet need justifies a new frontend.

### M11 · Local v1.0 release candidate

Use `tensorshift-release` and involve the ledger and observability workflows where needed. Keep fault injection and restore work isolated from existing user data.

- **TS-056** Run three mock series at each concurrency level of 1, 10 and 30 clients. Report hardware, warm-up, duration, workload, p95, throughput, memory, errors, database connections and outstanding holds. Assess measured limits.
- **TS-057** Interrupt before and after sending, during settlement and output, at UTC rollover and under connection pressure. Exercise an encrypted backup and actually restore to an empty isolated PostgreSQL target with providers disabled. Verify receipt totals, held amounts, constraints, duplicates and the links between issued forecasts and observations. Measure elapsed restore time and data gap.
- **TS-058** Test application, migration, estimator and policy rollbacks on a copy. Check missing telemetry cannot change data permissions. Review access, secrets, licenses, dependency risks, privacy, retention and unsupported functionality. Document unresolved restrictions and any missing release decision.
- **TS-059** Stage the wheel, source archive, local Compose setup, English README, changelog, reproduction guide, operator runbooks, test reports, one architecture diagram and a short synthetic demo recording. Inspect artifact contents. Verify registry name and license before any separately requested distribution.
- **TS-060** Follow the README in a clean directory as a new user. Run install, `doctor`, `demo`, `serve`, an authenticated synthetic submission, `explain`, `bench` and `replay`. Reproduce the R03 experiment and explain a completed forecast. Verify the same protected history after restart. Record the exact candidate identity and every remaining gap.

**Verify** a clean local installation can reproduce the demonstration without a paid account. Do not claim v1.0 readiness if any required proof is missing, a restore was only described, or leakage, double dispatch or accounting loss remains unresolved. Leave the candidate local. A single trusted workspace is the supported deployment model.

## Verification and handoff

For each change, show that a test detects the relevant failure and passes after implementation where practical. Run focused tests first, then affected integration checks and the project's quality checks. With a uv-managed project after the first lockfile has been generated, the intended base sequence is below. Use actual checked-in commands when they differ.

```sh
uv sync --frozen
uv run --frozen ruff format --check .
uv run --frozen ruff check .
uv run --frozen mypy src
uv run --frozen pytest -q
uv run --frozen tensorshift doctor
uv build
```

Follow with an isolated install of the new wheel outside the source tree. Run only the stage-specific commands that exist. Inspect test skips and failures. Base checks alone cannot prove database isolation, provider behavior, browser layout, load handling or restore safety. Never count prepared CI configuration as a completed run.

Update `STATUS.md` for each completed or blocked task. Include a revision or working-tree identity, versions, conditions, exact sanitized commands, exit codes, actual outcomes, evidence paths, limits, next task and requested target. Use repository-relative paths for evidence. For an experiment, preserve the protocol, immutable versions, seed, sample counts, comparison scripts, assumptions and cost categories. Keep machine-specific secrets and personal progress out of the repository.

At the requested endpoint, give a concise Ukrainian handoff. State what now works and what the owner can run, which tasks have evidence, what failed or remains unknown, which policy is active, whether any external traffic occurred and the next useful action. Explain one engineering decision using a concrete example from this build. Never imply that a later milestone, remote integration, independent review or publication happened without evidence.
