"""One fixed synthetic population, provider spy, telemetry and SQL receipts."""

import logging
import os
from collections import Counter
from dataclasses import replace
from math import ceil
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import generate_latest
from prometheus_client.parser import text_string_to_metric_families

from tensorshift.adapters.mock import Mock
from tensorshift.api import create_app
from tensorshift.services.workspace import Workspace
from tensorshift.telemetry import Telemetry


def test_cardinality(monkeypatch):
    monkeypatch.delenv("TS_OTLP_PORT", raising=False)
    telemetry = Telemetry()
    for i in range(10_000):
        rid = "req_" + str(uuid4())
        with telemetry.job(rid, "chat", rid) as trace:
            with trace.stage("call", rid):
                pass
            trace.finish(rid, 1)
        if i in (0, 9999):
            samples = generate_latest(telemetry.registry).decode()
            series = {
                row.split(" ")[0]
                for row in samples.splitlines()
                if not row.startswith("#")
            }
            if i == 0:
                before = series
            else:
                assert series == before and not any("req_" in row for row in series)
                assert len(telemetry.recent) == 1024
    telemetry.close()


def metrics(client, auth):
    reply = client.get("/metrics", headers=auth)
    assert reply.status_code == 200
    return Counter(
        {
            (s.name, *s.labels.values()): s.value
            for family in text_string_to_metric_families(reply.text)
            for s in family.samples
        }
    )


@pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs disposable PostgreSQL"
)
def test_private_cohort(caplog, capsys, monkeypatch):
    monkeypatch.delenv("TS_OTLP_PORT", raising=False)
    caplog.set_level(logging.INFO, logger="tensorshift.telemetry")
    config = Workspace.load()
    auth = {"Authorization": "Bearer " + config.client}
    verifier = {"Authorization": "Bearer " + config.verifier}
    prompt, output, error = (uuid4().hex for _ in range(3))

    class Spy(Mock):
        permitted = True

        def capabilities(self):
            return replace(super().capabilities(), permitted=self.permitted)

        def complete(self, request, timeout_ms):
            if self.fault == "lost":
                self.calls += 1
                raise RuntimeError(error)
            reply = super().complete(request, timeout_ms)
            if self.fault == "invalid":
                return replace(reply, content=output)
            return reply

    b = Spy("mock-b")
    app = create_app(config, (b,))
    exporter = InMemorySpanExporter()
    app.state.telemetry.provider.add_span_processor(SimpleSpanProcessor(exporter))
    expected = {
        ("ts_jobs",): 7,
        ("ts_attempts",): 6,
        ("ts_failures",): 4,
        ("ts_labels",): 2,
        ("ts_incorrect",): 1,
        ("ts_verified",): 1,
        ("ts_orders_delivered",): 3,
        ("ts_schema_failures",): 1,
        ("ts_unknown_holds",): 2,
        ("ts_held_nusd",): 20_000_000,
        ("ts_known_nusd", "synthetic"): 40_000_000,
        ("ts_call_seconds_count", "mock-b"): 6,
    }
    diagnostics = []
    with TestClient(app) as client:
        assert client.get("/metrics").status_code == 401
        assert client.get("/metrics", headers=verifier).status_code == 403
        before = metrics(client, auth)
        for fault, status, verdict in [
            ("deny", 503, None),
            ("wrong_total", 200, "fail"),
            ("valid", 200, "pass"),
            ("valid", 200, None),
            ("invalid", 502, None),
            ("delay", 504, None),
            ("lost", 502, None),
        ]:
            b.fault = fault
            b.permitted = fault != "deny"
            result = client.post(
                "/v1/chat/completions",
                headers={
                    **auth,
                    "X-TS-Task": "extract_order",
                    "Idempotency-Key": uuid4().hex,
                },
                json={
                    "model": "tensorshift/auto",
                    "messages": [
                        {
                            "role": "user",
                            "content": f"Order TS-101 contains {prompt}. Total USD 12.50.",
                        }
                    ],
                },
            )
            assert result.status_code == status
            rid = result.headers["X-Request-ID"]
            detail = client.get("/v1/requests/" + rid, headers=auth)
            diagnostics.append(detail.text)
            if verdict:
                label = {
                    "request_id": rid,
                    "attempt_id": detail.json()["attempts"][0]["attempt_id"],
                    "dataset_version": "orders-v1",
                    "validator_version": "exact-v1",
                    "verdict": verdict,
                }
                for new in (True, False):
                    assert (
                        client.post(
                            "/v1/outcomes", headers=verifier, json=label
                        ).json()["new"]
                        is new
                    )
        assert b.calls == 6
        after = metrics(client, auth)
        diagnostics.append(client.get("/metrics", headers=auth).text)
        for key, delta in expected.items():
            assert after[key] - before[key] == delta, key
        with app.state.ledger.pool.connection() as db:
            rows = db.execute(
                "SELECT elapsed_ms,outcome,row_to_json(r) FROM requests r ORDER BY elapsed_ms"
            ).fetchall()
            diagnostics.extend(
                [
                    str(rows),
                    str(db.execute("SELECT * FROM attempts").fetchall()),
                    str(db.execute("SELECT * FROM settlements").fetchall()),
                ]
            )
            for group in ("all", "verified"):
                latencies = [
                    r["elapsed_ms"]
                    for r in rows
                    if r["elapsed_ms"] is not None
                    and (group == "all" or r["outcome"] == "pass")
                ]
                for q in (0.50, 0.95):
                    assert (
                        after["ts_duration_seconds", group, str(q)]
                        == latencies[ceil(len(latencies) * q) - 1] / 1000
                    )

    spans = exporter.get_finished_spans()
    stages = Counter(span.name for span in spans)
    assert stages["tensorshift.job"] == 7
    assert stages["tensorshift.call"] == stages["tensorshift.validation"] == 6
    assert stages["tensorshift.verdict"] == 2
    roots = [s.context for s in spans if s.name == "tensorshift.job"]
    for span in spans:
        if span.name == "tensorshift.verdict":
            assert span.parent is None and span.links[0].context in roots
        elif span.name != "tensorshift.job":
            assert span.parent in roots
    assert caplog.text.count("TensorShift job ended") == 7
    diagnostics.extend(s.to_json() for s in spans)
    diagnostics.extend([caplog.text, *capsys.readouterr()])
    joined = "".join(diagnostics)
    if any(
        value in joined
        for value in (
            config.client,
            config.verifier,
            config.secret.decode(),
            prompt,
            output,
            error,
        )
    ):
        pytest.fail("Sensitive marker in diagnostic surface", pytrace=False)


def test_full_queue_never_blocks_calls(monkeypatch):
    from threading import Event

    from tensorshift.telemetry.export import HTTPConnection

    started, release = Event(), Event()

    def stalled(*args, **kwargs):
        started.set()
        release.wait(5)
        raise TimeoutError

    monkeypatch.setattr(HTTPConnection, "request", stalled)
    monkeypatch.setenv("TS_OTLP_PORT", "4318")
    telemetry = Telemetry()
    try:
        with telemetry.job("first", "chat", "fixed"):
            pass
        assert started.wait(1)
        for _ in range(300):
            with telemetry.job("later", "chat", "fixed"):
                pass
        assert telemetry.exporter.queue.qsize() == 256
        assert (
            telemetry.registry.get_sample_value(
                "ts_trace_dropped_total", {"cause": "full"}
            )
            == 44
        )
    finally:
        release.set()
        telemetry.close()


def test_malformed_export_target(monkeypatch):
    monkeypatch.setenv("TS_OTLP_PORT", "https://invalid.invalid")
    telemetry = Telemetry()
    try:
        assert telemetry.exporter is None
        assert (
            telemetry.registry.get_sample_value("ts_export_configuration_errors_total")
            == 1
        )
        with telemetry.job("first", "chat", "fixed") as trace:
            trace.finish("succeeded", 5)
    finally:
        telemetry.close()


@pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs disposable PostgreSQL"
)
def test_charged_fallback_counted_once():
    config = replace(Workspace.load(), policy="cheapest")
    a, b = Mock("mock-a", "invalid"), Mock("mock-b")
    app = create_app(config, (a, b))
    with TestClient(app) as client:
        auth = {"Authorization": "Bearer " + config.client}
        before = metrics(client, auth)
        payload = {
            "model": "tensorshift/auto",
            "messages": [
                {
                    "role": "user",
                    "content": "Order TS-101 contains one notebook. Total USD 12.50.",
                }
            ],
        }
        result = client.post(
            "/v1/chat/completions",
            headers={
                **auth,
                "X-TS-Task": "extract_order",
                "Idempotency-Key": uuid4().hex,
            },
            json=payload,
        )
        assert result.status_code == 200
        after = metrics(client, auth)
        assert a.calls == b.calls == 1
        for key, delta in {
            ("ts_jobs",): 1,
            ("ts_attempts",): 2,
            ("ts_fallbacks", "schema"): 1,
            ("ts_known_nusd", "synthetic"): 13_000_000,
            ("ts_held_nusd",): 0,
        }.items():
            assert after[key] - before[key] == delta
