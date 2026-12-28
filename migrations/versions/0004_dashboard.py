"""Grant the operator only bounded metadata, accounting and research aggregates."""

from alembic import op

revision = "0004_dashboard"
down_revision = "0003_forecast"


def upgrade() -> None:
    op.execute("""
    GRANT USAGE ON SCHEMA public TO ts_reader;
    CREATE TABLE collector_health (
        singleton boolean PRIMARY KEY CHECK(singleton),
        last_ok timestamptz NOT NULL
    );
    GRANT SELECT, INSERT, UPDATE(last_ok) ON collector_health TO ts_app;
    CREATE VIEW ops_source AS
      SELECT last_ok, CASE WHEN last_ok IS NULL THEN 'NO SIGNAL'
        WHEN last_ok < clock_timestamp()-interval '45 seconds' THEN 'STALE'
        ELSE 'LIVE' END AS state FROM (SELECT max(last_ok) last_ok FROM collector_health) clock;
    CREATE VIEW ops_jobs WITH (security_barrier) AS
      SELECT r.created_at,r.request_id,r.status,r.strategy,r.policy_version,r.price_version,r.dataset_version,r.validator_version,r.task,
        CASE WHEN r.snapshot->>'stratum' IN ('single','multi') THEN r.snapshot->>'stratum'
             ELSE 'unclassified' END AS stratum,
        r.outcome,r.elapsed_ms, a.*
      FROM requests r CROSS JOIN LATERAL (
        SELECT count(*) attempts,
          coalesce(sum(s.cost_nusd) FILTER (WHERE s.source='synthetic'),0)::bigint mock_nusd,
          sum(s.cost_nusd) FILTER (WHERE s.source='local_estimate') AS estimated_nusd,
          sum(s.cost_nusd) FILTER (WHERE s.source='invoice') AS billed_nusd,
          sum(s.cost_nusd) FILTER (WHERE s.source='provider_usage') AS provider_nusd,
          coalesce(sum(reserved_nusd) FILTER (WHERE state<>'resolved'),0)::bigint held_nusd,
          count(*) FILTER (WHERE state='unknown') unknowns
        FROM attempts LEFT JOIN settlements s USING(attempt_id) WHERE request_id=r.request_id
      ) a;
    CREATE VIEW ops_routes WITH (security_barrier) AS
      SELECT r.created_at,r.request_id,r.status,r.outcome,a.ordinal,a.backend,a.model_revision,
        a.state,coalesce(s.source,a.usage_source) AS usage_source,a.reserved_nusd,a.cost_nusd,a.schema_ok,a.reason
      FROM requests r JOIN attempts a USING(request_id) LEFT JOIN settlements s USING(attempt_id);
    CREATE VIEW ops_forecasts WITH (security_barrier) AS
      SELECT r.created_at,d.request_id,d.served,d.shadow,d.reason,
        f.target,f.estimator,f.issued_at,f.horizon_end,f.valid_until,
        CASE WHEN f.valid_until<clock_timestamp() THEN 'EXPIRED' ELSE 'CURRENT' END AS freshness,
        f.payload#>>'{context,allocation}' AS allocation,
        f.payload#>>'{context,pool}' AS pool,
        (f.payload->>'peak_queue')::int AS predicted_queue,
        (f.payload->>'min_headroom_bytes')::bigint AS predicted_bytes,
        (f.payload->>'spend_nusd')::bigint AS predicted_nusd,
        (o.outcome#>>'{observed,queue}')::int AS observed_queue,
        (o.outcome#>>'{observed,memory}')::bigint AS observed_bytes,
        (o.outcome#>>'{observed,spend}')::bigint AS observed_nusd,
        (o.outcome#>>'{errors,queue}')::int AS queue_error,
        (o.outcome#>>'{errors,memory}')::bigint AS memory_error,
        (o.outcome#>>'{errors,spend}')::bigint AS spend_error,
        jsonb_array_length(o.outcome->'intervened')>0 AS intervened,
        coalesce(o.outcome->>'status','pending') AS maturity
      FROM forecast_decisions d JOIN requests r USING(request_id)
      JOIN forecasts f USING(forecast_id)
      LEFT JOIN LATERAL (SELECT outcome FROM forecast_outcomes WHERE forecast_id=f.forecast_id
                          ORDER BY version DESC LIMIT 1) o ON true;
    CREATE TABLE study_totals (
        study text NOT NULL CHECK(study='predictive-v1'),
        profile text NOT NULL CHECK(profile IN ('steady','burst','overload')),
        policy text NOT NULL CHECK(policy IN ('local','api_only','reactive','predictive')),
        stratum text NOT NULL CHECK(stratum IN ('all','single','multi')),
        jobs integer NOT NULL CHECK(jobs>0), attempts integer NOT NULL,
        verified integer NOT NULL, denied integer NOT NULL, failures integer NOT NULL,
        p95_ms integer NOT NULL, spend_nusd bigint NOT NULL, per_success numeric,
        coverage numeric NOT NULL, energy_coverage numeric NOT NULL,
        energy_j numeric, energy_scope text, ci_low numeric, ci_high numeric,
        CHECK(jobs=attempts+denied AND jobs=verified+failures),
        PRIMARY KEY(study,profile,policy,stratum)
    );
    CREATE VIEW ops_study AS SELECT * FROM study_totals;
    GRANT SELECT ON ops_jobs,ops_routes,ops_source,ops_forecasts,ops_study TO ts_reader;
    """)


def downgrade() -> None:
    op.execute("""
    DROP VIEW ops_jobs,ops_routes,ops_source,ops_forecasts,ops_study;
    DROP TABLE study_totals,collector_health;
    """)
