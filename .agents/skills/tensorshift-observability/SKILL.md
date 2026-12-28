---
name: tensorshift-observability
description: Instrument TensorShift with OpenTelemetry and Prometheus, review privacy and label cardinality, or verify Grafana drill-down, alerts and stale data.
---

# Follow one job from signal to evidence

Read the telemetry and retention section of `docs/operations.md` and the relevant M04 or M10 requirements in `docs/PLAN-UA.md`. Work with a reproducible synthetic cohort and a fixed UTC window. Record policy, price and model versions and the data source.

## Trace and reconcile

- Use one logical request span, with stages for filters, reservation, each actual attempt and validation. Link a later verifier event by protected ID. Record the semantic convention version. Use monotonic durations and UTC timestamps.
- At M04, build a known cohort with a rejection, a valid but incorrect answer, an unverified delivery, a charged single-attempt schema failure and an ambiguous timeout. At M05 and later, add a charged schema failure followed by success on a different backend. Derive expected request, attempt, verdict, receipt and open-hold totals before comparing metrics. A repeated label cannot increase successes.
- Keep histogram units in seconds. Show all-job p50 and p95 separately from successful jobs. Only show time to first token when observed directly. Keep billed charges, simulated costs and local estimates separate. A missing cost or zero verified denominator must remain visible.
- Limit metric labels to bounded categories. Send 10,000 varying synthetic IDs through a fixed set of categories and compare series counts. Search database rows, logs, traces, metric exports, exceptions and dashboard payloads for unique synthetic markers from inputs, outputs, credentials and provider errors. Report location and category without copying a secret.
- Interrupt the collector. Confirm the export queue stays bounded, drops are observable, dispatch count is unchanged and the ledger remains authoritative. Restore it and observe recovery.

## Operator walkthrough

Use sanitized, read-only views. Match dashboard totals to PostgreSQL and CSV in the same time window. Check policy, stratum, sample size, uncertainty, source and update time. Trace a signal to a permitted `tensorshift explain` lookup without exposing content.

Test local alert transitions at 80% of the daily budget, an unresolved charge older than 15 minutes, and a high failure rate with a declared minimum volume. Include deduplication and recovery with external notifications disabled. At 390 and 1440 px check keyboard navigation, contrast, readable values without hover, empty results and reconnection. For a 15-second refresh, show the last good timestamp and a stale state after 45 seconds. Record actual rendered evidence, console failures and any untested states.

## Forecast and energy views

For R01–M11 reconcile dashboard queries with `docs/predictive.md`. Display forecast issue time, age, target, 300-second horizon, observed outcome, error, intervention and resource scope. Keep queue, remaining bytes, nUSD and joules in labeled units. Distinguish stale dashboards, expired forecasts, unavailable sensors and unmatured windows. Isolate whole-host and GPU-only energy. Trace a false alert, missed event and diverted load to protected records without adding machine, request or forecast IDs to metric labels.
