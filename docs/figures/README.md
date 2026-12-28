# TensorShift figures

Run from the checkout root after the quickstart. The [generator](render.py) uses only the Python standard library. The SVGs use local fonts and have no external dependencies. No restored runs or model access are needed.

```sh
.venv/bin/python docs/figures/render.py --check
```

Omit `--check` to replace the three SVGs. Check mode recalculates the displayed comparisons from the archived JSON, checks the reported values and compares each generated file byte for byte. It does not rerun a study.

## Request path

![The in-memory CLI demo and the PostgreSQL-backed API call the same dispatcher. Verification runs separately.](architecture.svg)

The [demo](../../src/tensorshift/evaluation/demo.py) exercises mock adapters in memory. [FastAPI](../../src/tensorshift/api/__init__.py) calls [submit](../../src/tensorshift/services/jobs.py), which claims the request in PostgreSQL before entering the [dispatcher](../../src/tensorshift/services/dispatcher.py). The optional [MCP bridge](../../integrations/multica/src/ts_multica/gateway.py) is an HTTP client of the API.

Arrows indicate calls. The dispatcher applies [policy checks](../../src/tensorshift/routing/filters.py) before sending. On the persistent path it reserves credit and marks dispatch before adapter I/O, then records the cost or keeps an unresolved hold. [Telemetry](../../src/tensorshift/telemetry/__init__.py) observes the work. A separate verifier can check the answer after delivery. Generic chat has no automatic correctness score. The studies below cannot change this path.

## R04 cost per timely verified answer

![Reactive defines zero. The simulated premium fell from 15.59% in v1 to 0.44% in v2. Both cost more.](r04.svg)

Read `comparison.totals.mix` in the [R04 data](../../reports/predictive-v2/report.json). Each arm saw 47,242 submissions on 36 matched traces. Using the profile weights in the [protocol](../../reports/predictive-v2/protocol.md), the premium is `100 × (arm cost / Reactive cost − 1)` with unrounded costs. Costs include paid failures. The 95% intervals in `comparison.effects` are paired differences in simulated nano-US dollars per timely verified success across 2,000 whole-run bootstrap draws.

| Arm | Premium | Added nUSD | 95% interval in nUSD |
|---|---:|---:|---:|
| Reactive | 0% | 0 | Reference |
| v1, trend and original controller | +15.59% | +177,887 | 168,216 to 186,489 |
| v2, flow and selective controller | +0.44% | +4,983 | 4,628 to 5,374 |

In the [matched comparisons](../../reports/predictive-v2/report.md), switching controllers reduced the premium with either estimator. Adding the forecast to the selective controller still increased cost relative to disabling it. The upper cost bound for v2 against Reactive exceeded zero.

## R07 surprise alarms

![The faster observer cut mean capped delay by four seconds but missed the improvement threshold. Both schedules exceeded four unmatched clusters per hour.](r07.svg)

The [summary](../../reports/r07/summary.json) contains 144 paired families. The chart uses only the 72 surprise families for the frozen `dual-2-4-4` observer. The [configuration](../../reports/r07/config.json) fixes the 300-second forecast horizon, 60-second miss penalty and alarm limits.

| Check every | Mean capped delay on injections | Unmatched clusters across both twins | Clusters per hour |
|---|---:|---:|---:|
| 15 s | 15.24 s | 204 | 9.44 |
| 5 s | 11.24 s | 206 | 9.54 |

The delay change was −4.00 s. Its adjusted 97.5% interval was −6.24 to −1.35 s over 2,400 paired draws. The upper bound failed the [required improvement](../../reports/r07/protocol.md) of more than two seconds. Each schedule covered 21.6 hours across injected and placebo twins. The increase of 0.093 clusters per hour had a descriptive 97.5% interval of −0.88 to +1.06. The dashed line marks the absolute limit of four per hour. The [study](../../reports/r07/report.md) did not support a routing trial.
