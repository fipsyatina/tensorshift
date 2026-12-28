# Local alert drill

The [five rules](../../ops/prometheus/rules/local.yml) evaluate protected PostgreSQL-backed gauges. No Alertmanager or outward notification receiver is configured. The normal scrape and evaluation period is 15 seconds. The private integration fixture accelerates this to one second and never connects to a shared workspace.

| Alert | Trigger | Recovery or diagnosis |
|---|---|---|
| Daily allowance | Settled spend reaches 80% of today's UTC cap | Review known receipts and the approved next budget. Holds stay separate. |
| Unresolved charge | An unknown reservation is older than 900 seconds, or a dispatched job is past deadline with no settlement and its reservation exceeds that age | Inspect the original attempt and reconcile its bill. Do not retry. |
| Terminal failures | At least 20 jobs finished in the last five minutes and at least 20% failed delivery | Inspect grouped delivery reasons and an affected request with protected `tensorshift explain`. Active requests and later quality labels are separate. |
| Memory false alarm | A comparable mature forecast predicted low headroom but observed no breach | Check the protected issue, observation and intervention history. |
| Missed queue peak | A comparable mature forecast missed an observed queue crossing | Inspect the target, queue and available sample times before deciding on rollback. |

Forecast alerts use the latest recorded version per forecast, recorded within the past five minutes. A revised outcome replaces the preceding version in the count. The window is open on its left boundary and closed on the right. Future horizons, pending windows, missing readings and affected interventions never count as a false alarm or missed peak. Aggregate alerts contain no request or forecast identifiers.

## Reproduction

Use the locked checkout and private PostgreSQL tooling from [ledger-run.md](../../docs/ledger-run.md). The native drill used Prometheus 3.17.0 on macOS arm64. Set `TS_PROMETHEUS` to an existing local executable if installed elsewhere.

```sh
.tools/monitor/prometheus/promtool check config --syntax-only ops/prometheus/prometheus.yml
.tools/monitor/prometheus/promtool check rules ops/prometheus/rules/local.yml
.tools/monitor/prometheus/promtool test rules ops/prometheus/tests/alerts.yml
.venv/bin/python scripts/postgres.py run -- .venv/bin/pytest -q tests/test_alerts.py tests/test_telemetry.py tests/test_history.py --tb=short
.venv/bin/python scripts/postgres.py run -- .venv/bin/python scripts/alerts.py
```

## Observed results

2026-12-28 UTC. Before instrumentation the two gauge tests failed on missing metric keys. After implementation nine isolated database and telemetry tests passed. All three promtool checks exited 0. The virtual 15-second rules test produced 0, 5, 5 and 0 active alerts, exercising the 900 versus 901 second boundary.

The [native run](alerts.json) checked the installed service over loopback, the protected metrics route, and Prometheus rule state. No alerts fired below minimum volume at five failures in 17 jobs. The fixture backdated one unresolved attempt and its job by 16 minutes on a disposable database. Four failures in 20 recent jobs and 200,000,000 settled nUSD of a 250,000,000 nUSD allowance met the alert thresholds. One memory false alarm and one missed queue peak counted. A separate diverted window was excluded. Each of the five rules kept a single active identity across two evaluations.

To exercise recovery, the fixture resolved the outstanding synthetic bill, increased the disposable allowance, completed another successful job and appended two corrected intervention records. All five alerts cleared, the ledger reconciled and there were no notification targets. The drill tests local alert state only. It does not send notifications or establish notification delivery.
