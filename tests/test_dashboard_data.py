"""A fresh database per test. The dashboard role can only read approved projections."""

import csv
import json
import os
import runpy
import subprocess
import sys
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from tensorshift.api import create_app
from tensorshift.services.workspace import Workspace


def test_invalid_csv(tmp_path):
    seed = runpy.run_path("scripts/dashboard-seed.py")
    path = tmp_path / "jobs.csv"
    header = ",".join(seed["HEADERS"]) + "\n"
    for data in (
        "unexpected\n",
        header,
        header + "missing,columns\n",
        header + '"truncated',
    ):
        path.write_text(data)
        with pytest.raises((ValueError, csv.Error)):
            seed["_summarize"](path)


def test_dashboard_cohort(monkeypatch, tmp_path):
    if not os.getenv("TS_TEST_DATABASE_URL"):
        pytest.skip("Needs isolated PostgreSQL")
    dbname = "dashboard_" + uuid4().hex
    name = sql.Identifier(dbname)
    with psycopg.connect(os.environ["TS_ADMIN_URL"], autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} OWNER ts_owner").format(name))
        try:
            for key in (
                "TS_TEST_DATABASE_URL",
                "TS_DATABASE_URL",
                "TS_MIGRATION_URL",
                "TS_READER_URL",
            ):
                monkeypatch.setenv(key, make_conninfo(os.environ[key], dbname=dbname))
            cfg = Config("alembic.ini")
            cfg.attributes["dsn"] = os.environ["TS_MIGRATION_URL"]
            command.upgrade(cfg, "head")
            cmd = [
                sys.executable,
                "scripts/dashboard-seed.py",
                "--output",
                str(tmp_path),
            ]
            # A mistaken app-role URL must fail before any fixtures are written.
            wrong_env = {**os.environ, "TS_READER_URL": os.environ["TS_DATABASE_URL"]}
            wrong = subprocess.run(cmd, capture_output=True, timeout=20, env=wrong_env)
            assert wrong.returncode == 1 and not wrong.stdout
            assert json.loads(wrong.stderr) == {"error": "ValueError"}
            # SELECT * alone cannot detect an accidental single-column grant.
            with psycopg.connect(
                os.environ["TS_MIGRATION_URL"], autocommit=True
            ) as owner:
                owner.execute("GRANT SELECT(status) ON requests TO ts_reader")
                exposed = subprocess.run(cmd, capture_output=True, timeout=20)
                assert exposed.returncode == 1 and not exposed.stdout
                assert json.loads(exposed.stderr) == {"error": "RuntimeError"}
                owner.execute("REVOKE SELECT(status) ON requests FROM ts_reader")
            result = subprocess.run(cmd, capture_output=True, timeout=20)
            assert result.returncode == 0
            summary = json.loads(result.stdout)
            assert not result.stderr and summary == json.loads(
                (tmp_path / "summary.json").read_text()
            )
            assert (
                summary["jobs"],
                summary["attempts"],
                summary["verified"],
                summary["labeled"],
            ) == (6, 6, 4, 5)
            assert (
                summary["mock_nusd"],
                summary["held_nusd"],
                summary["unknowns"],
            ) == (50_000_000, 10_000_000, 1)
            assert (
                summary["reader_restricted"] and summary["from_ms"] < summary["to_ms"]
            )
            export = result.stdout + (tmp_path / "jobs.csv").read_bytes()
            markers = (
                b"TS-101",
                b"one notebook",
                b"total_cents",
                b"key_hmac",
                b"password=",
            )
            assert not any(marker in export for marker in markers)
            with (tmp_path / "jobs.csv").open() as f:
                rows = list(csv.DictReader(f, strict=True))
            assert (
                len(rows) == 6
                and max(int(r["elapsed_ms"]) for r in rows) == summary["p95_ms"]
            )
            assert sum(int(r["mock_nusd"] or 0) for r in rows) == summary["mock_nusd"]
            # The seeder refuses a dirty database to avoid accidental extra charges.
            second = subprocess.run(cmd, capture_output=True, timeout=20)
            assert second.returncode == 1 and not second.stdout
            assert json.loads(second.stderr) == {"error": "ValueError"}
            _lookups(summary)
        finally:
            db.execute(sql.SQL("DROP DATABASE {}").format(name))


def _lookups(summary):
    cfg = Workspace.load()
    auth = {"Authorization": "Bearer " + cfg.client}
    with TestClient(create_app(cfg)) as client:
        for scenario, rid in summary["request_ids"].items():
            path = "/v1/requests/" + rid
            assert client.get(path).status_code == 401
            response = client.get(path, headers=auth)
            assert response.status_code == 200
            job = response.json()
            assert job["request_id"] == rid
            (attempt,) = job["attempts"]
            if scenario == "unknown":
                assert job["cost_nusd"] is None and job["held_nusd"] == 10_000_000
                assert attempt["receipt"] is None and job["outcome"] is None
            else:
                assert job["cost_nusd"] == attempt["receipt"]["cost_nusd"] == 10_000_000
                assert job["held_nusd"] == 0 and attempt["schema_ok"] is True
                assert job["outcome"] == ("fail" if scenario == "wrong" else "pass")
            if scenario in ("unknown", "wrong"):
                assert not job["forecasts"]
            else:
                (linked,) = job["forecasts"]
                assert linked["decision"]["attempt_id"] == attempt["attempt_id"]
                assert linked["forecast"]["context"]["allocation"] == scenario
                observed = linked["observation"]
                assert observed["status"] == "mature"
                assert bool(observed["intervened"]) == (scenario == "diverted")
                if scenario == "missed":
                    assert (
                        observed["predicted"]["queue"]
                        < 8
                        <= observed["observed"]["queue"]
                    )
                if scenario == "false_alarm":
                    assert (
                        observed["predicted"]["memory"]
                        < 2**31
                        <= observed["observed"]["memory"]
                    )
