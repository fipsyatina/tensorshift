# TensorShift

TensorShift routes LLM requests under privacy, deadline and budget constraints, then checks whether the extra spend bought more correct answers on time.

## Try the routing lab

Open [routing_lab/index.html](routing_lab/index.html) **from a local checkout** in your browser. The lab works offline without a server or installation. It compares eight routing policies on the same 47,242 simulated requests per policy from [R04](reports/predictive-v2/report.md).

Keep **Equal mix**, **All requests** and a **5,000 ms** p95 limit. Focus the quality slider and press the right arrow seven times. The cheapest qualifying policy changes as the target rises.

| Minimum timely and correct | Lowest-cost qualifying policy | Simulated USD per 1,000 timely, correct answers | All-request p95 |
|---|---|---:|---:|
| 94.0% | Reactive | $1.14123 | 4,849 ms |
| 94.7% | Predictive v2 | $1.14622 | 4,770 ms |
| 95.0% | Predictive v1 | $1.31912 | 3,709 ms |
| 97.0% | None | — | — |

Select a policy for its Mac, GPU, API and denial shares. Switch to **Private requests** to see why API only has zero spend and no price per success. Export all eight rows as CSV or [pack the lab into one HTML file](routing_lab/README.md#portable-copy). Changing the mix reweights archived runs. No new requests are sent.

**Why keep the predictor offline?** In a [historical simulation](docs/evidence-index.md#r07-observer-study), checking the five-minute forecast every 5 seconds instead of 15 cut mean capped surprise detection delay by **4 seconds**. The faster observer still raised **9.54 unmatched alarm clusters per hour** against a limit of 4. The service stays on `fixed mock-b` with `local_only` privacy.

## Quick start

From the checkout root on macOS or Linux, use [uv](https://docs.astral.sh/uv/) and CPython **3.13.18**. The first sync may download Python and locked dependencies. The ten synthetic orders then run in memory without a provider key, database, model or historical files.

```sh
uv sync --frozen
uv run --frozen tensorshift doctor --profile config/offline.toml
uv run --frozen tensorshift demo
```

Doctor prints `OK offline | fixed mock-b | local_only | 127.0.0.1:8787`. The demo deliberately exercises both mock adapters. Compare these fields from its [first two rows](fixtures/smoke/expected.jsonl).

| Order | Backend | Schema valid | Verified | Simulated nUSD |
|---|---|---|---|---:|
| TS-101 | mock-b | true | true | 10,000,000 |
| TS-102 | mock-a | true | false | 3,000,000 |

Both answers arrived. Only one was correct. For TS-102, the mock returned 1,351 cents for a $13.50 order. The format was valid and the total was one cent too high. Generic chat stays ungraded.

## Local API walkthrough

Use PostgreSQL 16 binaries as a non-root user. Set `TS_PGBIN` to their directory if `pg_ctl` is outside PATH. Start in a fresh checkout after the quick start. This [walkthrough](scripts/walkthrough.py) creates a disposable cluster, runs the API on a free loopback port, checks two receipts across a restart and compares two benchmarks. It writes `runs/mock-v1` and `runs/predictive-v1`. Use a fresh copy for another run.

```sh
uv run --frozen python scripts/postgres.py run -- .venv/bin/python scripts/walkthrough.py
```

Look for `receipt_total_nusd` of **20,000,000** and `held_nusd` of **0** for the order and forecast fixture together. One USD equals a billion nUSD. [Submit one order and inspect its receipt](docs/research.md#inspect-a-receipt) in a persistent local workspace.

1. **Claim.** FastAPI accepts buffered text at `POST /v1/chat/completions`. PostgreSQL claims one logical request per workspace and idempotency key. A repeat with identical input gets the original ID and status. A changed payload gets 409.
2. **Admit.** The dispatcher filters routes by privacy, time and budget. It reserves a conservative cost bound and commits a dispatch marker before sending. The adapter runs outside the transaction.
3. **Settle.** A known charge creates one receipt on the original UTC budget day. A lost provider response leaves the cost unknown and the hold open. Sending again could double the charge.
4. **Verify.** A separate verifier checks the delivered order and posts a verdict against its attempt. A failed verdict never triggers a retry. The protected `explain` command shows attempts, receipts, outstanding holds and the verdict.

![The CLI demo and FastAPI share a dispatcher. Only persistent jobs use PostgreSQL. Verification, telemetry and offline research are separate.](docs/figures/architecture.svg)

[Wire contract](docs/contract.md) · [Ledger and recovery](docs/operations.md) · [Routing rules](docs/routing.md) · [Observability](docs/runbooks/dashboard.md)

## Did forecasting pay for itself?

Each row is a separate synthetic experiment. The cost metric includes paid failures and divides spend by timely verified successes. Reactive uses the current queue. It is an experimental baseline, separate from the gateway default.

| Study and sample | Comparison | Result |
|---|---|---|
| [R03](reports/predictive-v1/report.md) · 144 runs | Predictive vs Reactive, equal profile weights | Timely correctness rose from 94.09% to 96.11%. Cost per timely success rose 15.9%. |
| [R04](reports/predictive-v2/report.md) · 36 new traces per arm | Original v1 and selective v2 vs Reactive | Cost premiums were +15.59% and +0.44% on the same arrivals. |
| [R05](reports/r05/allocation/report.md) · 1,162 simulated GPU exchanges | Reassignment vs the same wait at equal spend | Multi-item orders gained 13 timely successes. Singles lost 10. The paired 95% interval for the equal-profile rate difference included zero. |
| [R07](docs/evidence-index.md#r07-observer-study) · 144 paired families | 5 s vs 15 s observations on 72 surprise pairs | Mean delay capped at 60 s fell from 15.24 s to 11.24 s. Both alarm rates exceeded the limit. |

### A smaller premium still costs more

![R04 simulated cost per timely verified answer above Reactive on 36 matched traces. Original +15.59%, selective +0.44%.](docs/figures/r04.svg)

Changing the controller reduced the premium with either estimator. Enabling the forecast within the selective controller still added **4,590 simulated nUSD** per timely success compared with disabling it. [Protocol](reports/predictive-v2/protocol.md) · [Raw summary](reports/predictive-v2/report.json)

### Faster detection still missed the decision threshold

![R07 surprise delay improved by four seconds. The adjusted interval missed the required gain and 9.54 unmatched clusters per hour exceeded four.](docs/figures/r07.svg)

Across the surprise injections and their unchanged twins, the five-second observer produced 206 unmatched clusters in 21.6 simulated hours. The historical adjusted 97.5% interval for the −4.00 s change was **[−6.24, −1.35] s**. Its upper bound had to fall below −2 s. None of the 72 surprise injections allowed 30 seconds of warning after the change and before the first crossing. Observers had no control over dispatch. [Protocol](reports/r07/protocol.md) · [Raw summary](reports/r07/summary.json) · [Audit](reports/r07/audit.json)

## Check the evidence

Open [demo.html](reports/release/demo.html) from your local filesystem and press **Play**. The self-contained recording ends with this [R03 transcript](reports/release/demo.cast).

```text
reactive     94.09% timely and verified   1,149,302 nUSD each
predictive   96.11% timely and verified   1,331,578 nUSD each
Paired 95% interval   +168,941 to +195,388 nUSD per success
Active policy         fixed/mock-b
```

After sync, use a fresh working copy for [offline comparisons](docs/research.md#offline-reproduction). The [evidence index](docs/evidence-index.md) maps 25 historical links to 23 private run targets and points to available data. The [figures](docs/figures/README.md) can be checked before restoration.

| Scope | What can be verified |
|---|---|
| P02 public subset | 73 mappings, M08, R03, R04 and the R05 numerical replay. The recorded R07 result is readable. |
| Full P01 | Unavailable here. Fourteen dashboard images and their enclosing rc1 source archive stay private. The strict R05 inventory and full R07 check, audit and reproduction require those inputs. |

```sh
.venv/bin/python scripts/public-evidence.py --restore
.venv/bin/python scripts/public-evidence.py --check
.venv/bin/python docs/figures/render.py --check
```

## Status and layout

**Local release candidate 1.0.0rc1** with later research in this source tree. One trusted workspace, buffered text and synthetic costs. [Real local sampling](reports/forecast-v2/local/README.md) covered light load. GPU and API comparisons are simulated. Physical energy savings, external inference and production readiness remain unverified.

- [Gateway](src/tensorshift/) and [tests](tests/) cover dispatch, accounting and independent verification.
- [Research index](docs/research.md) links protocols, raw summaries, [frozen inputs](evidence/README.md) and [engineering history](STATUS.md).
- [Optional local inference](reports/local-smoke/README.md) and the [three-tool MCP bridge](reports/r06/report.md) have separate prerequisites. Discovery and a local Qwen tool turn ran separately. A [self-hosted Multica task with a delivered answer](docs/evidence-index.md#r08-local-evidence) remains unverified.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Ukrainian guide](docs/START-P02-UA.md)

## License and historical materials

[Apache-2.0](LICENSE) is the selected license for original TensorShift contributions. [Third-party notices](THIRD_PARTY_NOTICES.md) explain the separate terms for dependencies, product names and historical artifacts. The archived wheel, source distribution and four study ZIPs preserve the original evidence. Their inclusion does not change their license metadata.
