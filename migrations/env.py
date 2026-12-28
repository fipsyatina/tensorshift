"""Use an explicit migration owner, never the application's connection."""

import os

import psycopg
from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

dsn = context.config.attributes.get("dsn") or os.environ["TS_MIGRATION_URL"]
engine = create_engine(
    "postgresql+psycopg://", creator=lambda: psycopg.connect(dsn), poolclass=NullPool
)
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
        connection.exec_driver_sql("GRANT SELECT ON alembic_version TO ts_app")
