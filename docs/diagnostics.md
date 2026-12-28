# Local diagnostics

The only mandatory diagnostic endpoint is the client-protected `/metrics`.
The application starts without an exporter. A verifier token cannot read
metrics or request history. Never use a request ID as a metric label.

## Follow one failure

1. Inspect `ts_schema_failures`, `ts_budget_denials`, `ts_unknown_holds` and
   `ts_fallbacks{reason="schema"}`. Use the same retained ledger for totals.
   A charged schema failure can precede a delivered answer.
2. Take the affected client's `X-Request-ID` or the protected trace's
   `tensorshift.request_id`. With the client token in the environment, run
   `tensorshift explain "$REQUEST_ID"`. Inspect the ordered attempt reasons,
   `receipt`, `known_nusd`, `held_nusd` and independent outcome.
3. A null total and a remaining hold require reconciliation. Run
   `tensorshift reconcile`. Do not issue another billable request to recover
   text. A known receipt is final even when the answer failed validation.

## Boundaries and units

- Each scrape uses one read-only repeatable-read transaction over retained
  PostgreSQL history. Durable gauges survive restart. `ts_jobs` includes
  rejections. `ts_known_nusd` groups receipts by cost source.
  `ts_held_nusd` includes pending work. `ts_unknown_nusd` counts only unresolved
  reservations. Neither amount estimates a missing invoice.
- `ts_duration_seconds` uses nearest-rank p50 and p95 over finished jobs and
  separately over verified passes. It uses recorded elapsed time, including
  synthetic adapter time. `ts_verification_ratio` divides labeled orders by
  delivered orders. `ts_chat_delivered` is separate. A missing denominator or
  absent time-to-first-token event produces NaN. Buffered mock calls have no
  first-token event.
- Process-local `ts_job_seconds` and `ts_call_seconds` histograms distinguish
  end-to-end logical time from adapter wall time. HTTP status classes describe
  responses reaching the protected route handler. Process metrics reset on
  restart.
- OpenTelemetry SDK spans use [semantic conventions 1.46.0](https://opentelemetry.io/schemas/1.46.0)
  and custom `tensorshift.*` attributes. Job roots are created only after the
  idempotency claim wins. Selection, reservation, call and validation spans
  belong to that root. Verification is separate. The most recent 1,024 job
  contexts support explicit links. After eviction or restart use the private
  request ID for correlation. No raw exceptions or baggage enter the spans.
- Set `TS_OTLP_PORT=4318` before starting the service to enable a trusted
  loopback OTLP HTTP receiver. The process ignores external OTLP URLs. One
  worker handles batches of up to 64 spans, with 256 queued and a 500 ms
  socket timeout. Export failures and queue overflow increment
  `ts_trace_dropped_total`. They cannot schedule attempts or update a bill.
  Restricted aggregate collector logging is the default. Keep any detailed
  local tracing private and expire diagnostic events within seven days.

## Optional monitoring

`ops/compose.yaml` contains an optional profile for hosts with Docker host
networking. Set `TS_SECRET_DIR` to a protected directory outside the checkout
with `client` containing the configured client token and `grafana` containing a
separate Grafana admin password. Both files must be readable by the intended
container user. Keep access confined to this trusted local workstation.

```sh
docker compose -f ops/compose.yaml --profile monitor up -d
docker compose -f ops/compose.yaml --profile monitor down
```

Open Grafana at `http://127.0.0.1:3000/d/ts-overview` while the profile runs.
The latest 15-second scrape presents retained totals. Prometheus runs on
loopback 9090 and the collector exposes its own metrics on loopback 8888.
The optional Compose deployment has not been run on this Mac. The native
collector drill below uses disposable ports and the same receiver config.

## Reproduce the interruption

Use a private PostgreSQL installation supported by `scripts/postgres.py`.
Set `TS_OTELCOL` to a local collector executable or install it under
`.tools/monitor/otelcol/otelcol`. A separate database is created and removed
per command. No provider credentials are needed.

```sh
.venv/bin/python scripts/postgres.py run .venv/bin/pytest -q tests/test_telemetry.py
.venv/bin/python scripts/postgres.py run python scripts/diagnostics.py
```

The first command checks synthetic canaries, verdict linkage, query scopes,
10,000 varying IDs, the full-queue case and charged fallback. The second runs
four B jobs in each phase and writes `reports/diagnostics/outage.json`.
The collector itself reports accepted spans independently of the exporter.
The initial drill detected a valid non-empty protobuf acknowledgment that
the client counted as rejection. Decoding the OTLP response fixed this
counter. The rerun matched all 20 spans before and after the interruption.
