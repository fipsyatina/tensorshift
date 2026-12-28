"""Stop and restart a real loopback collector on disposable ports and database."""

import json
import os
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from tensorshift.adapters.mock import Mock
from tensorshift.api import create_app
from tensorshift.services.workspace import Workspace

OTELCOL = Path(os.getenv("TS_OTELCOL", ".tools/monitor/otelcol/otelcol"))
CONFIG = Path("ops/otel/collector.yaml")


@contextmanager
def collector(port, monitor_port):
    env = {
        "TS_OTLP_LISTEN": f"127.0.0.1:{port}",
        "TS_COLLECTOR_METRICS_PORT": str(monitor_port),
        "PATH": os.environ["PATH"],
    }
    with tempfile.TemporaryFile() as logs:
        proc = subprocess.Popen(
            [OTELCOL, "--config", CONFIG], env=env, stdout=logs, stderr=logs
        )
        try:
            with httpx.Client(timeout=0.5, trust_env=False) as client:
                for _ in range(100):
                    if proc.poll() is not None:
                        raise RuntimeError("Collector startup failed")
                    try:
                        response = client.get(
                            f"http://127.0.0.1:{monitor_port}/metrics"
                        )
                        if response.status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.05)
                else:
                    raise RuntimeError("Collector startup timeout")
                yield client
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def metrics(client, config):
    response = client.get(
        "/metrics", headers={"Authorization": "Bearer " + config.client}
    )
    assert response.status_code == 200
    return {
        (s.name, *s.labels.values()): s.value
        for group in text_string_to_metric_families(response.text)
        for s in group.samples
    }


def main():
    if not os.getenv("TS_TEST_DATABASE_URL") or os.getenv(
        "TS_TEST_DATABASE_URL"
    ) != os.getenv("TS_DATABASE_URL"):
        raise SystemExit("Use scripts/postgres.py run with a disposable database")
    with socket.socket() as a, socket.socket() as b:
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        port, monitor_port = a.getsockname()[1], b.getsockname()[1]
    os.environ["TS_OTLP_PORT"] = str(port)
    config = Workspace.load()
    backend = Mock("mock-b")
    app = create_app(config, (backend,))
    report = {
        "started_utc": datetime.now(UTC).isoformat(),
        "version": subprocess.check_output([OTELCOL, "--version"], text=True).strip(),
        "evidence": "synthetic fixed-v1 mock-b-v1, real OTLP and PostgreSQL",
    }
    exporter = app.state.telemetry.exporter
    report["queue_limit"] = exporter.queue.maxsize
    with TestClient(app) as client:
        for phase in ("before", "interrupted", "restored"):
            ctx = (
                nullcontext()
                if phase == "interrupted"
                else collector(port, monitor_port)
            )
            with ctx as probe:
                before = metrics(client, config)
                called = backend.calls
                for _ in range(4):
                    result = client.post(
                        "/v1/chat/completions",
                        headers={
                            "Authorization": "Bearer " + config.client,
                            "X-TS-Task": "extract_order",
                            "Idempotency-Key": uuid4().hex,
                        },
                        json={
                            "model": "tensorshift/auto",
                            "messages": [
                                {
                                    "role": "user",
                                    "content": "Order TS-101 contains one notebook. Total USD 12.50.",
                                }
                            ],
                        },
                    )
                    assert result.status_code == 200
                end = time.monotonic() + 3
                while exporter.queue.unfinished_tasks and time.monotonic() < end:
                    time.sleep(0.01)
                assert not exporter.queue.unfinished_tasks
                after = metrics(client, config)

                def delta(*key):
                    return int(after.get(key, 0) - before.get(key, 0))

                row = {
                    "backend_calls": backend.calls - called,
                    "jobs": delta("ts_jobs"),
                    "attempts": delta("ts_attempts"),
                    "known_synthetic_nusd": delta("ts_known_nusd", "synthetic"),
                    "held_nusd": delta("ts_held_nusd"),
                    "exported_spans": delta("ts_trace_sent_total"),
                    "dropped_spans": delta("ts_trace_dropped_total", "transport"),
                }
                if probe:
                    received = probe.get(
                        f"http://127.0.0.1:{monitor_port}/metrics"
                    ).text
                    row["collector_received"] = int(
                        sum(
                            s.value
                            for g in text_string_to_metric_families(received)
                            for s in g.samples
                            if s.name
                            in {
                                "otelcol_receiver_accepted_spans_total",
                                "otelcol_receiver_accepted_spans",
                            }
                        )
                    )
                report[phase] = row
                print(json.dumps({phase: row}), flush=True)
                assert row["backend_calls"] == row["jobs"] == row["attempts"] == 4
                assert (
                    row["known_synthetic_nusd"] == 40_000_000 and row["held_nusd"] == 0
                )
                assert row["exported_spans"] + row["dropped_spans"] == 20
                if phase == "interrupted":
                    assert row["dropped_spans"] == 20
                else:
                    assert row["exported_spans"] == row["collector_received"] == 20
    report["finished_utc"] = datetime.now(UTC).isoformat()
    dest = Path("reports/diagnostics/outage.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
