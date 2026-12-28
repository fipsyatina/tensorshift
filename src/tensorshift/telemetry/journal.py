"""Recompute exact durable totals, independent of process or exporter restarts."""

from prometheus_client import CollectorRegistry, Gauge, generate_latest

from tensorshift.storage import Ledger


def history(ledger: Ledger) -> bytes:
    registry = CollectorRegistry()

    def gauge(name: str, *labels: str) -> Gauge:
        return Gauge(
            "ts_" + name,
            "Retained journal, " + name.replace("_", " "),
            labels,
            registry=registry,
        )

    with ledger.pool.connection() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        jobs = db.execute("""
            SELECT count(*) AS jobs, count(*) FILTER(WHERE status='budget') AS budget_denials,
            count(*) FILTER(WHERE outcome='pass') AS verified,
            count(*) FILTER(WHERE outcome='fail') AS incorrect,
            count(*) FILTER(WHERE status='succeeded' AND task='chat') AS chat_delivered,
            count(*) FILTER(WHERE status='succeeded' AND task='extract_order') AS orders_delivered,
            count(outcome) AS labels,
            count(*) FILTER(WHERE finished_at>now()-interval '5 minutes'
                AND finished_at<=now()) AS recent_terminal_jobs,
            count(*) FILTER(WHERE finished_at>now()-interval '5 minutes'
                AND finished_at<=now() AND status<>'succeeded') AS recent_failures,
            count(*) FILTER(WHERE status NOT IN ('active','succeeded')) AS failures,
            percentile_disc(ARRAY[0.50,0.95]) WITHIN GROUP (ORDER BY elapsed_ms) AS all_pct,
            percentile_disc(ARRAY[0.50,0.95]) WITHIN GROUP (ORDER BY elapsed_ms)
                FILTER(WHERE outcome='pass') AS verified_pct
            FROM requests""").fetchone()
        assert jobs is not None
        for key in (
            "jobs",
            "budget_denials",
            "verified",
            "incorrect",
            "chat_delivered",
            "orders_delivered",
            "labels",
            "recent_terminal_jobs",
            "recent_failures",
            "failures",
        ):
            gauge(key).set(jobs[key])
        coverage = gauge("verification_ratio")
        coverage.set(
            jobs["labels"] / jobs["orders_delivered"]
            if jobs["orders_delivered"]
            else float("nan")
        )
        duration = gauge("duration_seconds", "cohort", "quantile")
        for cohort in ("all", "verified"):
            for quantile, value in zip(
                ("0.5", "0.95"), jobs[cohort + "_pct"] or [None, None], strict=True
            ):
                duration.labels(cohort, quantile).set(
                    value / 1000 if value is not None else float("nan")
                )
        attempts = db.execute("""
            SELECT count(*) AS attempts,
            count(*) FILTER (WHERE state='unknown') AS unknown_holds,
            coalesce(sum(reserved_nusd) FILTER (WHERE state='unknown'),0) AS unknown_nusd,
            coalesce(sum(reserved_nusd) FILTER (WHERE cost_nusd IS NULL),0) AS held_nusd,
            coalesce(max(extract(epoch FROM now()-reserved_at)) FILTER (
                WHERE state='unknown' OR (state='dispatching' AND EXISTS (
                    SELECT 1 FROM requests r WHERE r.request_id=attempts.request_id
                    AND r.deadline_at <= now()))),0) AS oldest_unknown_seconds,
            count(*) FILTER(WHERE schema_ok IS FALSE) AS schema_failures,
            count(ttft_ms) AS ttft_events, avg(ttft_ms)/1000 AS ttft_seconds
            FROM attempts""").fetchone()
        assert attempts is not None
        for key, value in attempts.items():
            gauge(key).set(value if value is not None else float("nan"))
        fallback = gauge("fallbacks", "reason")
        for row in db.execute("""
            SELECT a.reason, count(*) AS n FROM attempts a JOIN attempts b
              ON a.request_id=b.request_id AND a.ordinal=1 AND b.ordinal=2
            WHERE a.reason IN ('schema','pre_dispatch') GROUP BY a.reason"""):
            fallback.labels(row["reason"]).set(row["n"])
        charges = gauge("known_nusd", "source")
        for row in db.execute("""
            SELECT CASE WHEN source IN ('synthetic','no_send','invoice','local_estimate','provider_usage')
                    THEN source ELSE 'other' END AS category,
                sum(cost_nusd) AS cost FROM settlements GROUP BY 1"""):
            charges.labels(row["category"]).set(row["cost"])
        # Select the latest revision before checking comparability. An intervention
        # can invalidate an earlier alarm even when no replacement alert is due.
        errors = db.execute("""
            WITH latest AS (
                SELECT DISTINCT ON (o.forecast_id) o.outcome, o.recorded_at
                FROM forecast_outcomes o JOIN forecasts f USING(forecast_id)
                WHERE o.recorded_at<=now() AND f.horizon_end<=now()
                ORDER BY o.forecast_id, o.version DESC
            )
            SELECT count(*) FILTER (
                WHERE outcome#>>'{eligible,memory}'='true'
                AND NOT ((outcome->'intervened') ? 'memory')
                AND outcome#>'{predicted_breach_s,memory}' <> 'null'::jsonb
                AND outcome#>'{breach_s,memory}' = 'null'::jsonb
            ) AS forecast_memory_false_alarms,
            count(*) FILTER (
                WHERE outcome#>>'{eligible,queue}'='true'
                AND NOT ((outcome->'intervened') ? 'queue')
                AND outcome#>'{predicted_breach_s,queue}' = 'null'::jsonb
                AND outcome#>'{breach_s,queue}' <> 'null'::jsonb
            ) AS forecast_queue_misses
            FROM latest WHERE recorded_at > now()-interval '5 minutes'
            AND outcome->>'status'='mature'
            """).fetchone()
        assert errors is not None
        for key, value in errors.items():
            gauge(key).set(value)
        daily = db.execute("""
            SELECT cap_nusd, spent_nusd FROM budgets
            WHERE budget_day=(now() AT TIME ZONE 'UTC')::date""").fetchone()
        gauge("daily_spend_ratio").set(
            daily["spent_nusd"] / daily["cap_nusd"]
            if daily and daily["cap_nusd"]
            else float("nan")
        )
    return generate_latest(registry)
