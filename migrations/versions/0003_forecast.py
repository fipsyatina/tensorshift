"""Append-only forecast, actual decision and independently mature observations."""

from alembic import op

revision = "0003_forecast"
down_revision = "0002_hardware"


def upgrade() -> None:
    op.execute("""
      CREATE TABLE forecasts (
        forecast_id uuid PRIMARY KEY,
        target varchar(64) NOT NULL,
        issued_at timestamptz NOT NULL,
        horizon_end timestamptz NOT NULL,
        valid_until timestamptz NOT NULL,
        estimator varchar(48) NOT NULL,
        payload jsonb NOT NULL,
        recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        CHECK(horizon_end=issued_at+interval '300 seconds'),
        CHECK(valid_until<=horizon_end),
        CHECK(payload->>'forecast_id'=forecast_id::text),
        CHECK(payload#>>'{context,target}'=target),
        UNIQUE(forecast_id,target)
      );
      CREATE INDEX forecasts_by_time ON forecasts(target,issued_at);
      CREATE TABLE forecast_decisions (
        request_id uuid NOT NULL REFERENCES requests,
        forecast_id uuid NOT NULL REFERENCES forecasts,
        attempt_id uuid REFERENCES attempts,
        served varchar(64),
        shadow varchar(64),
        reason varchar(60) NOT NULL,
        resource jsonb NOT NULL,
        recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY(request_id,forecast_id)
      );
      CREATE INDEX decisions_by_forecast ON forecast_decisions(forecast_id);
      CREATE TABLE forecast_outcomes (
        forecast_id uuid NOT NULL,
        target varchar(64) NOT NULL,
        version integer NOT NULL CHECK(version>0),
        outcome jsonb NOT NULL,
        recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY(forecast_id,target,version),
        FOREIGN KEY(forecast_id,target) REFERENCES forecasts(forecast_id,target),
        CHECK(outcome->>'status' IN ('mature','abstained')),
        CHECK(outcome->>'forecast_id'=forecast_id::text)
      );
      GRANT SELECT, INSERT ON forecasts, forecast_decisions, forecast_outcomes TO ts_app;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE forecast_outcomes, forecast_decisions, forecasts")
