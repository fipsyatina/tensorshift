"""Run every provisioned query against the real restricted PostgreSQL views."""

import json
import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest


def test_all_panels():
    if "TS_TEST_DATABASE_URL" not in os.environ:
        pytest.skip("Private PostgreSQL required")
    board = json.loads(Path("ops/grafana/dashboards/operations.json").read_text())
    assert (
        board["refresh"] == "15s"
        and board["timepicker"]["refresh_intervals"][0] == "15s"
    )
    for _ in range(2):
        subprocess.run([sys.executable, "scripts/dashboard-study.py"], check=True)
    with psycopg.connect(os.environ["TS_READER_URL"]) as db:
        assert db.execute("SELECT count(*) FROM ops_study").fetchone() == (36,)
        for panel in board["panels"]:
            assert panel["datasource"]["uid"] == "ts-reader"
            query = panel["targets"][0]["rawSql"]
            results = db.execute(
                query.replace("$__timeFilter(created_at)", "TRUE")
            ).fetchall()
            if "R03" in panel["title"]:
                assert len(results) == 12
            if panel["type"] == "stat":
                assert len(results) == 1
        assert db.execute("SELECT state FROM ops_source").fetchone() == ("NO SIGNAL",)
    with psycopg.connect(os.environ["TS_MIGRATION_URL"]) as db:
        with db.transaction(force_rollback=True):
            db.execute(
                "INSERT INTO collector_health VALUES(TRUE,now()-interval '46 seconds')"
            )
            assert db.execute("SELECT state FROM ops_source").fetchone() == ("STALE",)
            db.execute("UPDATE collector_health SET last_ok=now()")
            assert db.execute("SELECT state FROM ops_source").fetchone() == ("LIVE",)
