"""Reinstall pinned builds and exercise rollback on an isolated PostgreSQL copy."""

import hashlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parents[1]
OLD = "93139f825378b293db1976f2ca773f4cda979e72"
CURRENT = "7439b14aeeba89a25e1b43a32157b21a0d7d20b7"
UV = ROOT / ".tools/bin/uv"
if not UV.exists():
    UV = Path(shutil.which("uv") or "/missing/uv")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(work, revision, env):
    source = work / revision
    source.mkdir()
    archive = source / "source.tar"
    subprocess.run(
        [
            "git",
            "archive",
            "--format=tar",
            "-o",
            archive,
            revision,
            "pyproject.toml",
            "uv.lock",
            ".python-version",
            "src",
            "migrations",
            "alembic.ini",
        ],
        cwd=ROOT,
        env=env,
        check=True,
    )
    with tarfile.open(archive) as inputs:
        inputs.extractall(source, filter="data")

    def uv(*args):
        subprocess.run([UV, "--offline", *args], cwd=source, env=env, check=True)

    uv("build", "--wheel", "--python", sys.executable)
    (wheel,) = (source / "dist").glob("*.whl")
    uv(
        "sync",
        "--frozen",
        "--no-dev",
        "--no-install-project",
        "--python",
        sys.executable,
    )
    python = source / ".venv/bin/python"
    uv("pip", "install", "--python", python, "--no-deps", wheel)
    subprocess.run(
        [
            python,
            "-I",
            "-c",
            "import sys,tensorshift; assert tensorshift.__file__.startswith(sys.prefix)",
        ],
        cwd=work,
        env=env,
        check=True,
    )
    return {
        "revision": revision,
        "wheel_sha256": digest(wheel),
        "lock_sha256": digest(source / "uv.lock"),
        "installed_module": "isolated site-packages",
        "wheel": wheel.name,
    }


def isolated_database():
    if not os.getenv("TS_TEST_DATABASE_URL") or os.getenv(
        "TS_TEST_DATABASE_URL"
    ) != os.getenv("TS_DATABASE_URL"):
        raise ValueError("A disposable database cluster is required")
    specs = [
        conninfo_to_dict(os.environ[key])
        for key in ("TS_ADMIN_URL", "TS_MIGRATION_URL", "TS_TEST_DATABASE_URL")
    ]
    socket_path = specs[0].get("host", "")
    if (
        not socket_path.startswith("/tmp/tspg-")
        or any(
            d.get("host") != socket_path or "hostaddr" in d or "service" in d
            for d in specs
        )
        or [d.get("user") for d in specs] != ["ts_admin", "ts_owner", "ts_app"]
    ):
        raise ValueError("Unexpected cluster")
    name = "rollback_" + uuid4().hex
    target = sql.Identifier(name)
    # The outer disposable launcher owns teardown, including on interruption.
    with psycopg.connect(os.environ["TS_ADMIN_URL"], autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} OWNER ts_owner").format(target))
        db.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(target))
        db.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO ts_app").format(target))
    return (
        make_conninfo(os.environ["TS_MIGRATION_URL"], dbname=name),
        make_conninfo(os.environ["TS_TEST_DATABASE_URL"], dbname=name),
    )


def exercise(work, cli, env, key, anchor):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {**env, "TS_PORT": str(port)}
    subprocess.run([cli, "doctor"], env=env, cwd=work, check=True)
    process = subprocess.Popen(
        [cli, "serve"],
        env=env,
        cwd=work,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", timeout=5, trust_env=False
        ) as http:
            for _ in range(150):
                if process.poll() is not None:
                    raise RuntimeError("CLI service exited early")
                try:
                    if http.get("/readyz").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.05)
            else:
                raise RuntimeError("Could not start the service")
            auth = {"Authorization": "Bearer " + env["TS_CLIENT_TOKEN"]}
            headers = {
                **auth,
                "X-TS-Task": "extract_order",
                "X-TS-Privacy": "allowed",
                "Idempotency-Key": key,
            }
            path = "/v1/chat/completions"
            payload = {
                "model": "tensorshift/auto",
                "messages": [
                    {
                        "role": "user",
                        "content": "Order TS-101 contains one notebook. Total USD 12.50.",
                    }
                ],
            }
            send = http.post(path, headers=headers, json=payload)
            assert send.status_code == 200
            if anchor is None:
                rid = send.json()["id"]
                assert (
                    json.loads(send.json()["choices"][0]["message"]["content"])[
                        "total_cents"
                    ]
                    == 1250
                )
            else:
                rid = anchor["request_id"]
                assert send.json() == {"request_id": rid, "status": "succeeded"}
            route = "/v1/requests/" + rid
            assert http.get(route).status_code == 401
            initial = http.get(route, headers=auth).json()
            if anchor is None:
                label = {
                    "request_id": rid,
                    "attempt_id": initial["attempts"][0]["attempt_id"],
                    "dataset_version": "orders-v1",
                    "validator_version": "exact-v1",
                    "verdict": "pass",
                }
                response = http.post(
                    "/v1/outcomes",
                    headers={"Authorization": "Bearer " + env["TS_VERIFIER_TOKEN"]},
                    json=label,
                )
                assert response.json()["new"] is True
            else:
                assert initial == anchor
            metadata = http.post(path, headers=headers, json=payload)
            assert metadata.json() == {"request_id": rid, "status": "succeeded"}
            assert (
                http.post(
                    path, headers=headers, json={**payload, "max_tokens": 64}
                ).status_code
                == 409
            )
            seen = http.get(route, headers=auth).json()
            cli_seen = json.loads(
                subprocess.check_output([cli, "explain", rid], cwd=work, env=env)
            )
            assert seen == cli_seen and seen["outcome"] == "pass"
            assert (
                seen["cost_nusd"] == 10_000_000
                and seen["held_nusd"] == 0
                and len(seen["attempts"]) == 1
            )
            if anchor:
                fresh = http.post(
                    path,
                    headers={**headers, "Idempotency-Key": uuid4().hex},
                    json=payload,
                )
                assert fresh.status_code == 200
                detail = http.get(
                    "/v1/requests/" + fresh.json()["id"], headers=auth
                ).json()
            else:
                detail = seen
            assert detail["privacy"] == "local_only"
            (attempt,) = detail["attempts"]
            assert not attempt["external"] and attempt["backend"] == "mock-b"
            for _ in range(30):
                scrape = http.get("/metrics", headers=auth)
                if 'ts_trace_dropped_total{cause="transport"}' in scrape.text:
                    break
                time.sleep(0.05)
            else:
                raise RuntimeError("Missing proof of collector interruption")
            return seen
    finally:
        process.terminate()
        process.wait(timeout=10)


def main():
    report = {
        "started_utc": datetime.now(UTC).isoformat(),
        "evidence": "Disposable PostgreSQL, synthetic fixed mock-b, disconnected collector. No live data or external services.",
        "builds": [],
        "steps": [],
    }
    owner, app = isolated_database()
    env = {
        k: v
        for k, v in os.environ.items()
        if k in ("PATH", "HOME", "TMPDIR", "UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR")
    }
    if (ROOT / ".tools/python").exists():
        env["UV_PYTHON_INSTALL_DIR"] = str(ROOT / ".tools/python")
    with (
        tempfile.TemporaryDirectory(prefix="ts-roll-", dir="/tmp") as tmp,
        socket.socket() as unreachable,
    ):
        work = Path(tmp)
        for revision in (OLD, CURRENT):
            report["builds"].append(build(work, revision, env))
        unreachable.bind(("127.0.0.1", 0))
        runtime = {
            **env,
            "TS_DATABASE_URL": app,
            "TS_DAILY_CAP_NUSD": "1000000000",
            "TS_OTLP_PORT": str(unreachable.getsockname()[1]),
            **{
                name: secrets.token_hex(32)
                for name in ("TS_CLIENT_TOKEN", "TS_VERIFIER_TOKEN", "TS_HMAC_SECRET")
            },
        }
        anchor = None
        key = uuid4().hex
        for n, (operation, schema, revision) in enumerate(
            (
                ("upgrade", "0003_forecast", OLD),
                ("upgrade", "0004_dashboard", CURRENT),
                ("downgrade", "0003_forecast", OLD),
                ("upgrade", "0004_dashboard", CURRENT),
            ),
            1,
        ):
            source = work / (OLD if n == 1 else CURRENT)
            subprocess.run(
                [source / ".venv/bin/alembic", operation, schema],
                cwd=source,
                env={**env, "TS_MIGRATION_URL": owner},
                check=True,
            )
            cli = work / revision / ".venv/bin/tensorshift"
            if n == 2:
                wrong = subprocess.run(
                    [work / OLD / ".venv/bin/tensorshift", "doctor"],
                    cwd=work,
                    env=runtime,
                    capture_output=True,
                )
                assert wrong.returncode == 1
                report["older_app_rejected_newer_schema_exit"] = 1
            anchor = exercise(work, cli, runtime, key, anchor)
            with psycopg.connect(app) as db:
                assert db.execute(
                    "SELECT version_num FROM alembic_version"
                ).fetchone() == (schema,)
                totals = db.execute("""SELECT count(*), count(DISTINCT r.request_id),count(s.attempt_id),
                    sum(s.cost_nusd), count(*) FILTER(WHERE a.external) FROM requests r JOIN attempts a USING(request_id)
                    LEFT JOIN settlements s USING(attempt_id)""").fetchone()
                assert totals == (n, n, n, n * 10_000_000, 0)
                assert db.execute(
                    "SELECT sum(held_nusd),sum(spent_nusd) FROM budgets"
                ).fetchone() == (0, n * 10_000_000)
            report["steps"].append(
                {
                    "revision": revision,
                    "migration": operation,
                    "schema": schema,
                    "jobs": n,
                    "attempts": n,
                    "receipts": n,
                    "known_nusd": n * 10_000_000,
                    "held_nusd": 0,
                    "external": 0,
                    "collector": "transport drops observed",
                    "anchor_replay": "metadata only",
                    "changed_payload": 409,
                    "protected_lookup": 401,
                    "explain": "same verified receipt",
                }
            )
    report["finished_utc"] = datetime.now(UTC).isoformat()
    dest = ROOT / "reports/release/application-rollback.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=2) + "\n")
    print(
        "Application and migration rollback passed. Four jobs, four receipts, zero outstanding holds."
    )


if __name__ == "__main__":
    main()
