# Inspect the predictive study

Keep the service on fixed mock-b. These commands exercise simulated routing only. Run at the checkout root with the installed virtual environment on PATH.

```sh
python -m tensorshift.routing.hybrid
tensorshift bench --suite predictive
python reports/predictive-v1/compare.py
cmp reports/predictive-v1/report.json runs/predictive-v1/report.json
python scripts/postgres.py run -- python scripts/forecast-demo.py
```

The example shows the fresh and stale choices at 78% utilization. An emulated GPU can accept a new allowed order under pressure. No provider receives a shadow submission. The last command prints a protected identifier in an ephemeral database. For interactive inspection start the service and run that example *inside the same* disposable session. Run `tensorshift explain "$id"` with the printed value. Inspect issued inputs, cutoff, chosen attempt and shadow, receipt, latest mature outcome, and `eligible` by target. The test clock is independent from wall time.

For an audit start with the [manifest](../../reports/predictive-v1/manifest.json) and its seed and arrival digest. Join synthetic logs by run and case, then by run and forecast_id. Each run has an independent virtual budget. An absent forecast before the first sample, a warm-up abstention and an expired forecast all use the current eligible choice. A changed allocation removes affected targets from forecast scoring. It preserves all charges and jobs for policy comparison. Keep R02 and the separate local model measurement distinct. No amount in R03 is an invoice.

The [manual rollback drill](../../reports/predictive-v1/rollback.md) exercises the proposed snapshot on an isolated copy. Recheck a private arrival, a stale forecast and zero budget after restoring the predecessor. Never activate these pins on service traffic. The mixed cost gate failed. A new estimator requires a new temporal split, fresh synthetic arrivals and another passive comparison.
