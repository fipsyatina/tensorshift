"""Reproduce the installed service and offline evidence in a disposable workspace."""

import json
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx


def run(*cmd):
    return subprocess.check_output(cmd, text=True, timeout=120).strip()


@contextmanager
def serve():
    url = f"http://127.0.0.1:{os.environ['TS_PORT']}"
    service = subprocess.Popen(
        ["tensorshift", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        with httpx.Client(base_url=url, timeout=3, trust_env=False) as http:
            for _ in range(150):
                if service.poll() is not None:
                    raise RuntimeError("Service stopped")
                try:
                    if http.get("/readyz").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.04)
            else:
                raise RuntimeError("Service unavailable")
            assert (
                http.get(
                    "/v1/requests/req_00000000-0000-0000-0000-000000000000"
                ).status_code
                == 401
            )
            yield
    finally:
        service.terminate()
        service.wait(timeout=12)


def walkthrough():
    if (
        not os.getenv("TS_TEST_DATABASE_URL")
        or os.getenv("TS_DATABASE_URL") != os.environ["TS_TEST_DATABASE_URL"]
    ):
        raise SystemExit("Use scripts/postgres.py run")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        os.environ["TS_PORT"] = str(sock.getsockname()[1])
    doctor = run("tensorshift", "doctor")
    assert "fixed mock-b" in doctor and "local_only" in doctor
    assert (
        run("tensorshift", "demo")
        == Path("fixtures/smoke/expected.jsonl").read_text().strip()
    )
    with serve():
        first = run(sys.executable, "scripts/submit.py")
        second = run(sys.executable, "scripts/forecast-demo.py")
        history = [
            json.loads(run("tensorshift", "explain", rid)) for rid in (first, second)
        ]
        for record in history:
            assert record["outcome"] == "pass" and record["privacy"] == "local_only"
            (attempt,) = record["attempts"]
            assert attempt["receipt"]["cost_nusd"] == record["cost_nusd"] == 10_000_000
            assert attempt["backend"] == "mock-b" and record["held_nusd"] == 0
        (fc,) = history[1]["forecasts"]
        assert (
            fc["observation"]["status"] == "mature"
            and fc["decision"]["attempt_id"] == history[1]["attempts"][0]["attempt_id"]
        )
        errors = fc["observation"]["errors"]
        assert (errors["queue"], errors["memory"], errors["spend"]) == (
            2,
            536870912,
            3000000,
        )
    with serve():
        assert history == [
            json.loads(run("tensorshift", "explain", rid)) for rid in (first, second)
        ]
    check = json.loads(run("tensorshift", "reconcile"))
    assert (
        check["balanced"] and sum(d["spent_nusd"] for d in check["days"]) == 20_000_000
    )
    run("tensorshift", "bench")
    replay = json.loads(run("tensorshift", "replay"))
    assert replay["jobs"] == 600 and replay["decisions_reproduced"] == 608
    predictive = json.loads(run("tensorshift", "bench", "--suite", "predictive"))
    assert predictive["jobs"] == 136188 and predictive["failed_gates"] == [
        "cost_upper_bound"
    ]
    matches = {}
    for suite in ("mock-v1", "predictive-v1"):
        produced = Path("runs", suite)
        matches[suite] = []
        for path in sorted(produced.iterdir()):
            if path.is_file():
                assert (
                    path.read_bytes() == Path("reports", suite, path.name).read_bytes()
                ), path.name
                matches[suite].append(path.name)
    assert len(matches["mock-v1"]) >= 7 and len(matches["predictive-v1"]) == 8
    print(
        json.dumps(
            dict(
                package=run("tensorshift", "--version"),
                doctor=True,
                demo=10,
                unauthorized=401,
                service_starts=2,
                authenticated_jobs=1,
                synthetic_forecasts=1,
                receipt_total_nusd=20000000,
                held_nusd=0,
                forecast_errors=errors,
                history_unchanged=True,
                decisions=replay["decisions_reproduced"],
                predictive_jobs=predictive["jobs"],
                failed_gates=predictive["failed_gates"],
                byte_identical=matches,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    walkthrough()
