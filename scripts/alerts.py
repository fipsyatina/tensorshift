"""Exercise local Prometheus rules over the protected API and a private database."""

import json
import os
import socket
import subprocess
import tempfile
import time
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
from prometheus_client.parser import text_string_to_metric_families
from psycopg.conninfo import conninfo_to_dict

from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.forecasting.demo import demonstration
from tensorshift.forecasting.estimator import Context, Signal, issue
from tensorshift.forecasting.history import History
from tensorshift.services.dispatcher import dispatch
from tensorshift.services.workspace import Workspace

PROM = Path(
    os.getenv("TS_PROMETHEUS", ".tools/monitor/prometheus/prometheus")
).resolve()
RULES = Path("ops/prometheus/rules/local.yml").resolve()
EXPECTED = {
    "TensorShiftDailyAllowance",
    "TensorShiftUnresolvedCharge",
    "TensorShiftTerminalFailures",
    "TensorShiftMemoryFalseAlarm",
    "TensorShiftMissedPeak",
}


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def process(command, env):
    with tempfile.TemporaryFile() as logs:
        child = subprocess.Popen(command, stdout=logs, stderr=logs, env=env)
        try:
            yield child
        finally:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def wait_for(child, check):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise RuntimeError("Local process stopped")
        try:
            result = check()
            if result:
                return result
        except httpx.HTTPError:
            pass
        time.sleep(0.15)
    raise RuntimeError("No matching local observation within 25 seconds")


def fixture(ledger, fault):
    rid = ledger.claim(str(uuid4()), {}).request_id
    return dispatch(
        Request("Order TS-101 contains one notebook. Total USD 12.50.", request_id=rid),
        (Mock("mock-b", fault),),
        ledger=ledger,
    )


def review(ledger, scenario):
    # A later operator observation identifies an intervention. Keep the original result.
    ctx = Context("mac", "unified", allocation=scenario, cadence_s=60)
    now = 1767268800
    missed = scenario == "missed"
    past = [
        Signal(
            t,
            t,
            1 if missed else 8,
            3 << 30 if missed else 3 << 29,
            10,
            10,
            2_400_000,
            850,
            ctx,
        )
        for t in (now - 120, now - 60, now)
    ]
    future = [
        Signal(
            t,
            t,
            10 if missed else 1,
            1 << 30 if missed else 3 << 30,
            10,
            10,
            3_000_000,
            850,
            ctx,
        )
        for t in range(now + 60, now + 301, 60)
    ]
    History(ledger).mature(
        issue(past, now, ctx),
        future,
        now + 301,
        version=2,
        intervened=("queue", "memory", "spend", "latency"),
    )


def drill(root):
    dsn = os.environ.get("TS_TEST_DATABASE_URL")
    if not dsn or dsn != os.getenv("TS_DATABASE_URL"):
        raise SystemExit("Use scripts/postgres.py run with a fresh disposable cluster")
    owner = os.environ["TS_MIGRATION_URL"]
    test = conninfo_to_dict(dsn)
    admin = conninfo_to_dict(owner)
    if not test["host"].startswith("/tmp/tspg-") or any(
        test[k] != admin[k] for k in ("dbname", "host", "port")
    ):
        raise SystemExit(
            "Expected the migration and app roles on a private test socket"
        )
    api_port = port()
    os.environ.update(TS_DAILY_CAP_NUSD="250000000", TS_PORT=str(api_port))
    cfg = Workspace.load()
    auth = root / "client"
    auth.write_text(cfg.client)
    auth.chmod(0o600)
    config = root / "prometheus.json"
    config.write_text(
        json.dumps(
            {
                "global": {
                    "scrape_interval": "1s",
                    "scrape_timeout": "800ms",
                    "evaluation_interval": "1s",
                },
                "rule_files": [str(RULES)],
                "scrape_configs": [
                    {
                        "job_name": "tensorshift",
                        "follow_redirects": False,
                        "authorization": {"credentials_file": str(auth)},
                        "static_configs": [{"targets": [f"127.0.0.1:{api_port}"]}],
                    }
                ],
            }
        )
    )
    report = {
        "fixture": "private PostgreSQL, loopback API and local Prometheus",
        "scrape_seconds": 1,
        "notification_targets": 0,
        "version": subprocess.check_output([PROM, "--version"], text=True)
        .splitlines()[0]
        .split(" (")[0],
        "phases": {},
    }
    with ExitStack() as stack:
        ledger = stack.enter_context(closing(cfg.ledger()))
        with ledger.pool.connection() as db:
            if db.execute("SELECT 1 FROM requests LIMIT 1").fetchone():
                raise SystemExit("Refusing nonempty workspace")
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("TS_")
            or k
            in {
                "TS_DATABASE_URL",
                "TS_DAILY_CAP_NUSD",
                "TS_PORT",
                "TS_CLIENT_TOKEN",
                "TS_VERIFIER_TOKEN",
                "TS_HMAC_SECRET",
            }
        }
        app = stack.enter_context(process(["tensorshift", "serve"], env))
        http = stack.enter_context(httpx.Client(trust_env=False, timeout=2))
        api = f"http://127.0.0.1:{api_port}"
        wait_for(app, lambda: http.get(api + "/readyz").status_code == 200)
        monitor_port = port()
        monitor = stack.enter_context(
            process(
                [
                    PROM,
                    "--config.file=" + str(config),
                    "--storage.tsdb.path=" + str(root / "data"),
                    "--web.listen-address=127.0.0.1:" + str(monitor_port),
                ],
                {"PATH": os.environ["PATH"], "HOME": str(root)},
            )
        )
        base = f"http://127.0.0.1:{monitor_port}/api/v1"

        def ready():
            response = (
                http.get(base + "/query", params={"query": 'up{job="tensorshift"}'})
                .raise_for_status()
                .json()
            )
            results = response["data"]["result"]
            return results and results[0]["value"][1] == "1"

        wait_for(monitor, ready)
        assert (
            not http.get(base + "/alertmanagers")
            .raise_for_status()
            .json()["data"]["activeAlertmanagers"]
        )

        def observe(expected, previous=None):
            data = http.get(base + "/rules").raise_for_status().json()["data"]
            rules = [r for g in data["groups"] for r in g["rules"]]
            assert {r["name"] for r in rules} == EXPECTED
            if any(r["health"] != "ok" for r in rules):
                return None
            active = {}
            for r in rules:
                if r["state"] != "firing":
                    continue
                assert len(r["alerts"]) == 1
                active[r["name"]] = r["alerts"][0]["activeAt"]
            if set(active) != expected:
                return None
            stamp = data["groups"][0]["lastEvaluation"]
            if previous and stamp == previous[0]:
                return None
            return stamp, active

        def snapshot(phase, expected, prior=None):
            stamp, active = wait_for(monitor, lambda: observe(expected, prior))
            reply = http.get(
                api + "/metrics", headers={"Authorization": "Bearer " + cfg.client}
            ).raise_for_status()
            metrics = {
                s.name: s.value
                for family in text_string_to_metric_families(reply.text)
                for s in family.samples
                if not s.labels
            }
            report["phases"][phase] = {
                "firing": sorted(active),
                "spend_ratio": metrics["ts_daily_spend_ratio"],
                "unknown_over_15m": metrics["ts_oldest_unknown_seconds"] > 900,
                "jobs_5m": metrics["ts_recent_terminal_jobs"],
                "failures_5m": metrics["ts_recent_failures"],
                "false_memory": metrics["ts_forecast_memory_false_alarms"],
                "missed_queue": metrics["ts_forecast_queue_misses"],
            }
            return stamp, active

        for fault in ["valid"] * 12 + ["invalid"] * 4:
            fixture(ledger, fault)
        uncertain = fixture(ledger, "lost")
        assert uncertain.status == "outcome_unknown"
        aid = uncertain.attempts[0].attempt_id
        baseline = snapshot("below_volume", set())
        with psycopg.connect(owner) as db:
            db.execute(
                "UPDATE attempts SET reserved_at=now()-interval '16 minutes',dispatched_at=now()-interval '16 minutes',completed_at=now()-interval '16 minutes' WHERE state='unknown'"
            )
            db.execute(
                "UPDATE requests SET finished_at=now()-interval '16 minutes',created_at=now()-interval '16 minutes',deadline_at=now()-interval '16 minutes'+interval '10 seconds' WHERE status='outcome_unknown'"
            )
        for scenario in ("diverted", "false_alarm", "missed"):
            demonstration(ledger, scenario)
        fixture(ledger, "valid")
        firing = snapshot("thresholds", EXPECTED, baseline)
        duplicate = snapshot("repeat", EXPECTED, firing)
        assert duplicate[1] == firing[1]
        report["stable_identity_on_repeat"] = True
        # Simulate an operator-approved larger allowance in this disposable fixture.
        with psycopg.connect(owner) as db:
            db.execute(
                "UPDATE budgets SET cap_nusd=500000000 WHERE budget_day=current_date"
            )
        assert ledger.settle(
            uncertain.request_id,
            aid,
            10_000_000,
            reason="confirmed",
            elapsed_ms=1,
            schema_ok=None,
        )
        fixture(ledger, "valid")
        for scenario in ("false_alarm", "missed"):
            review(ledger, scenario)
        snapshot("recovered", set(), duplicate)
        assert ledger.reconcile()["balanced"]
        assert report["phases"]["thresholds"]["spend_ratio"] == 0.8
        assert report["phases"]["thresholds"]["jobs_5m"] == 20
        assert report["phases"]["thresholds"]["failures_5m"] == 4
        assert report["phases"]["thresholds"]["false_memory"] == 1
        assert report["phases"]["thresholds"]["missed_queue"] == 1
        return report


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        result = drill(Path(work))
    evidence = Path("reports/operations/alerts.json")
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print("Five alerts fired once, remained stable and recovered locally.")
