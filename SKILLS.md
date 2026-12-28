# TensorShift skill selection

Choose a workflow for the behavior you are changing or reviewing. Start with one primary skill. Add another when a test crosses a boundary. A skill supplies a procedure. The owner's request determines scope and permissions.

## Included project skills

The ten workflows live in `.agents/skills/`. Read the linked file for the active task if the client does not discover it automatically. Each directory also contains interface metadata in `agents/openai.yaml`.

| Skill | Use it for | Evidence to bring back |
|---|---|---|
| [`tensorshift-delivery`](.agents/skills/tensorshift-delivery/SKILL.md) | Milestone selection, Python setup, CLI, wheel installation and handoff | Installed module path, exit codes, failed case, verified task and next command |
| [`tensorshift-ledger`](.agents/skills/tensorshift-ledger/SKILL.md) | PostgreSQL, idempotency, races, receipts and interruption | Concurrent histories, adapter count, reconciled spent and held amounts |
| [`tensorshift-gateway`](.agents/skills/tensorshift-gateway/SKILL.md) | API contract, authorization, privacy, Ollama and provider emulator | Wire matrix, route locality, evidence level and sanitized errors |
| [`tensorshift-routing`](.agents/skills/tensorshift-routing/SKILL.md) | Filters, baseline and adaptive rules, fallback, shadow and rollback | Candidate exclusions, score, deadline, attempts and final reason |
| [`tensorshift-evaluation`](.agents/skills/tensorshift-evaluation/SKILL.md) | Order verification, sealed data, paired runs, replay and promotion | Split manifest, denominators, intervals, unknowns and release recommendation |
| [`tensorshift-hardware`](.agents/skills/tensorshift-hardware/SKILL.md) | Device profiles, shared memory, capacity, energy and locality | Execution and placement evidence, scope, coverage, joules per timely verified result |
| [`tensorshift-forecasting`](.agents/skills/tensorshift-forecasting/SKILL.md) | Five-minute overload, memory and spend forecasts, temporal evaluation | Matched observations, late samples, missing targets, intervention flags and comparison against persistence |
| [`tensorshift-observability`](.agents/skills/tensorshift-observability/SKILL.md) | Tracing, metric labels, privacy, Grafana and alerts | Reconciled cohort, bounded cardinality, outage and browser observations |
| [`tensorshift-release`](.agents/skills/tensorshift-release/SKILL.md) | Mock load, recovery, rollback and local packaging | Measured runs, actual restore, fresh installation and release gaps |
| [`tensorshift-multica`](.agents/skills/tensorshift-multica/SKILL.md) | Scoped MCP stdio tools, synthetic launch and interruption | Task boundaries, duplicate state, HTTP and PostgreSQL reconciliation, live layer status |

## Stage selection

Use the delivery workflow when opening and closing an implementation target. Follow the table in order, even when ticket numbers differ. For R01–R03 use `docs/predictive.md`. In this table, short names refer to the included `tensorshift-` skills above. Plugin names are written in full below.

| Stage | Primary local workflow | Add for the relevant check |
|---|---|---|
| M00 | delivery | Clean wheel and CLI exit cases |
| M01 | routing | delivery for the demo, evaluation for hidden answers |
| M02 | ledger | PostgreSQL guidance for locks, constraints and access paths |
| M03 | gateway | ledger for duplicate submissions and outcome races |
| M04 | observability | ledger for totals, visualization for the initial view |
| M05 | routing | gateway for transport failures, ledger for charges |
| M06 | evaluation | ledger for the isolated experiment budget |
| M07 | routing | evaluation for matched calibration and frozen decisions |
| M08 | evaluation | routing for replay, visualization for the comparison report |
| M09 | gateway | routing for locality, evaluation for evidence levels |
| R01 | hardware | observability for sensor scope, ledger for reservations, gateway for placement and remote emulation |
| R02 | forecasting | hardware for observations, evaluation for temporal splits, ledger for mature spend |
| R03 | routing | forecasting for interventions, hardware for constraints, evaluation for paired runs, gateway for zero external sends |
| M10 | observability | forecasting for forecast drill-down, hardware for energy scope, visualization and browser testing for operator views |
| M11 | release | ledger for restore, forecasting for stale state, evaluation for R03 reproduction, browser testing for the clean run |
| R04 | forecasting and evaluation | Preserve the source snapshot and archived controls |
| R05 | routing and forecasting | hardware for eligibility, evaluation for allocation and paired shock audits |
| R06 | multica | gateway, ledger and observability for isolated receipts, delivery and release for integrity |
| R07 | forecasting and evaluation | delivery for freeze and audit, routing and hardware for unchanged Reactive execution and time boundaries |
| R08 | multica | gateway, ledger and observability for isolated task proof, delivery for local verification |
| P01 | delivery and release | evaluation for claims, gateway and ledger for the walkthrough, observability for visual evidence |
| P02 | delivery and release | evaluation for historical claims, gateway and ledger for restart, observability for visual review. Use the [subset procedure](evidence/README.md). |

## Optional plugin references

These four plugin skills were available in the authoring environment. They are separate from the ten included folders. Check the current inventory before using them. Read the installed version only for the relevant task. If absent, use the primary references in `docs/PLAN-UA.md` and the equivalent local check. Report missing execution capability when it prevents a test.

| Skill and package | When helpful | Boundary |
|---|---|---|
| `supabase-postgres-best-practices` in `build-web-apps` | M02 and M11, also query changes, connection pools, locks and index plans | Use ordinary local PostgreSQL. Verify with separate sessions and real plans. |
| `ai-gateway` in `vercel` | M03, M05, M09 and R03 if comparing gateway conventions, routing controls or provider behavior | Reference only. No account setup, provider discovery calls, hosted dependency or Vercel credentials are needed. |
| `data-visualization` in `build-web-data-visualization` | M04, M08, R02, R03 and M10 for forecast versus actual, energy scope, uncertainty and freshness | Preserve denominators, units, unknowns and the distinction between simulated and billed cost. |
| `frontend-testing-debugging` in `build-web-apps` | M10 and M11 for actual browser behavior, resize, outages, recovery and console errors | Use a local test surface with synthetic data. Report rendered behavior or state that browser proof is missing. |

## Example requests

Use the relevant example as a standalone task. Selecting a skill for review does not authorize implementation.

```text
Use $tensorshift-delivery to inspect STATUS.md and show the next unverified task. Do not edit files.
```

```text
Use $tensorshift-ledger and $tensorshift-routing to test whether a charged A failure can cause B to exceed a 12,000,000 nUSD request cap. Work only in a disposable local test environment.
```

```text
Use $tensorshift-evaluation to review the paired benchmark report. Recompute the denominators and identify missing observations. Do not rerun inference or change the default policy.
```

```text
Use $tensorshift-hardware and $tensorshift-routing to check a synthetic private job at 78% accelerator utilization. Consider a remote GPU and an API with unknown energy. Show the eligible routes and explain why without sending a request.
```

```text
Use $tensorshift-forecasting and $tensorshift-evaluation to audit a 12:00 prediction when traffic was moved at 12:02. Show what remains scorable at 12:05 and compare forecast accuracy separately from policy benefit.
```

```text
Use $tensorshift-release to review the current candidate against M11. Return the smallest set of missing proofs. Do not run a restore or publish anything.
```
