"""Durable leases for independently measured resource pools."""

from alembic import op

revision = "0002_hardware"
down_revision = "0001_ledger"


def upgrade() -> None:
    op.execute("""
        CREATE TABLE hardware_leases (
            lease_id uuid PRIMARY KEY,
            job_id uuid NOT NULL,
            target_id varchar(64) NOT NULL,
            pool_bytes jsonb NOT NULL,
            energy_bound_j double precision CHECK(energy_bound_j>=0 AND energy_bound_j<'Infinity'::float),
            state text NOT NULL CHECK(state IN ('reserved','running','uncertain','released')),
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX hardware_lease_job ON hardware_leases(job_id);
        CREATE INDEX hardware_open ON hardware_leases(target_id) WHERE state <> 'released';
        GRANT SELECT, INSERT, UPDATE(state) ON hardware_leases TO ts_app;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE hardware_leases")
