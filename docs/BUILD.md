# Build sequence and release decisions

Build one Python package, a CLI and a loopback FastAPI service on port 8787. Use PostgreSQL for accounting and an in-memory path only for the initial demonstration. The product focus is Predictive, Hardware-Aware LLM Routing. Follow table order. R01–R03 depend on M09 and precede M10. The original task identifiers stay stable. Estimates are proposed engineering hours for one assisted developer. Learning and waiting time are additional.

| Stage | Tasks | Hours | Acceptance evidence |
|---|---|---:|---|
| M00 | TS-001–005 | 5–8 | Installable wheel, `doctor`, safe local config, clean install and CLI error tests. |
| M01 | TS-006–010 | 9–14 | Two in-memory adapters and ten deterministic orders. Detect one-cent errors separately from JSON shape. |
| M02 | TS-011–015 | 14–22 | Migrations and accounting. Independent database sessions contest one remaining allowance. |
| M03 · v0.1 | TS-016–020 | 16–26 | Loopback API, protected outcome channel, duplicate handling, restart-safe explanations. |
| M04 | TS-021–025 | 14–22 | Traces, metrics and redaction. Collector outages cannot alter dispatch. |
| M05 · v0.2 | TS-026–030 | 16–26 | Fixed and cheapest policies, deadline and failure matrix, no hidden retries. |
| M06 | TS-031–035 | 18–30 | Versioned corpus, sealed split and validation report for baselines. |
| M07 | TS-036–040 | 18–30 | Adaptive eligibility tests, passive shadow comparison and rollback to a pinned snapshot. |
| M08 · v0.3 | TS-041–045 | 14–24 | Offline MVP. Test three frozen policies on 200 held-out cases, account for attempts and reproduce explanations. |
| M09 | TS-046–050 | 14–26 | One real local model, provider emulator, optional metered service under a separate explicit decision. |
| R01 | TS-061–065 | 16–26 | Measured local resource path, placement matrix, comparable energy accounting, explicit gaps. |
| R02 | TS-066–070 | 18–30 | Five-minute forecasts scored on later windows, including delayed samples and interventions. |
| R03 | TS-071–075 | 20–34 | Four strategies, three load profiles, matched arrivals and a separate decision on predictive benefit. |
| M10 · v0.4 | TS-051–055 | 16–26 | Forecast versus actual, energy scope, alert and stale-state tests, drill-down at mobile and desktop widths. |
| M11 · v1.0 | TS-056–060 | 20–32 | Load and recovery evidence, isolated restore, fresh installation and locally staged release artifacts. |

**Total estimate** is 228–376 active hours for 15 stages and 75 tasks. The original offline MVP through M08 is still 124–202 hours. The new research stages add an estimated 54–90 hours with unavailable external targets emulated. Hardware procurement and a physical multi-host study are outside this estimate.

## Boundaries and storage

- Keep transport in `api/` and `cli.py`. Use a shared dispatcher for time budgets, atomic admission, adapter calls and settlement. Neither transport selects a model.
- Keep decisions in `routing/` independent of I/O. Pass an immutable candidate snapshot and policies. Keep costs and reservations in `billing/` with PostgreSQL transactions in `storage/`.
- Isolate mock, Ollama and optional compatible HTTP clients in `adapters/`. Clip timeouts to the request deadline and disable provider-library retries.
- Keep data generation, verification, calibration and replay in `evaluation/`. Provide synthetic fixtures independently of logs. Keep current and previous snapshots available.
- Add `hardware/` and `forecasting/` as producers of immutable inputs to `routing/`. Use `docs/predictive.md` for the new protocols and metrics. Keep every forecast independent of the actual receipt and eventual label.
- Supply optional collector, Prometheus and Grafana profiles under `ops/`. Dashboard queries read only sanitized views. Avoid a second source of truth for billing.

## M08 policy promotion

Predeclare thresholds before looking at held-out outcomes. Proposed synthetic criteria follow. The offline MVP can ship as an experiment even if its adaptive rule loses. Keep the synthetic ledger in an isolated profile with enough daily budget to cover every planned experiment, for example $100 in simulated credit only. Never copy a synthetic allowance to a metered provider. A failed or inconclusive comparison keeps the last acceptable policy in place.

1. Require complete cost and outcome accounting, no locality breach and no cap violation. Include failed submissions in success rates.
2. Require at least 90% verified success per stratum. The lower bound of the overall paired 95% interval on adaptive success minus fixed success must reach −2 percentage points.
3. Require end-to-end p95 at most ten seconds and at most 1.20 times fixed p95.
4. Among eligible baselines choose the lower cost per verified success. Require the upper paired 95% bound of adaptive cost per success minus that baseline to be below zero. If neither baseline qualifies, a denominator is zero or evidence is incomplete, investigate before promotion.
5. Bootstrap paired case IDs within strata, preserving all policy results for each case. Use a fixed seed and 2,000 replicates for the demonstration. Report limitations. Evaluate data-driven baseline selection conservatively by comparing against each qualifying baseline, using the cheaper one within each replicate.
6. Real model changes require their own calibration and held-out verification. Run passive shadow before an explicitly approved limited rollout. Restore the last accepted snapshot if checks regress.

## R03 decision and local release

Preserve M08 as a separate experiment. In R03 compare predictive to reactive using paired independent workload runs. See `docs/predictive.md` for scoring, approval criteria and the distinctions between accuracy, decision benefit and deployment. Include a measured local profile and an isolated emulated hybrid demonstration. Block unsupported savings claims, including energy claims without comparable sensors. Validate forecast recovery, reactive fallback and manual rollback before v1.0. Full infrastructure planning and autonomous rollback remain optional.

## Reproduction packet

Store sanitized run metadata, versioned input manifest, aggregate results, per-case observations for synthetic cases only, comparison script, environment description and reproduction instructions. Separate active policy cost from the extra expense of benchmarking. Never reuse live request bodies as fixtures by default.
