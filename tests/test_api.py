import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tensorshift.adapters.mock import Mock
from tensorshift.api import create_app
from tensorshift.evaluation import verify
from tensorshift.services.workspace import Workspace

pytestmark = pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Requires private PostgreSQL"
)

CHAT = "/v1/chat/completions"
ORDER = {
    "model": "tensorshift/auto",
    "messages": [
        {
            "role": "user",
            "content": "Order TS-101 contains one notebook. Total USD 12.50.",
        }
    ],
}


def headers():
    return {
        "Authorization": "Bearer " + os.environ["TS_CLIENT_TOKEN"],
        "X-TS-Task": "extract_order",
        "Idempotency-Key": str(uuid4()),
    }


@pytest.mark.parametrize("limit,expected", [(1, 503), (2, 202)])
def test_active(limit, expected):
    entered, release = Event(), Event()

    class Block(Mock):
        def complete(self, request, timeout_ms):
            entered.set()
            assert release.wait(5)
            return super().complete(request, timeout_ms)

    b = Block("mock-b")
    with (
        TestClient(create_app(Workspace.load(), (b,), limit=limit)) as client,
        ThreadPoolExecutor() as pool,
    ):
        h = headers()
        first = pool.submit(client.post, CHAT, headers=h, json=ORDER)
        try:
            assert entered.wait(4)
            match = client.post(CHAT, headers=h, json=ORDER)
            assert match.status_code == expected
        finally:
            release.set()
        result = first.result()
        assert result.status_code == 200
        if expected == 202:
            assert match.json() == {
                "request_id": result.json()["id"],
                "status": "active",
            }
        assert b.calls == 1


def test_wrong_total_http_200():
    b = Mock("mock-b", "wrong_total")
    with TestClient(create_app(Workspace.load(), (b,))) as client:
        h = headers()
        response = client.post(CHAT, headers=h, json=ORDER)
        assert response.status_code == 200
        body = response.json()
        assert (
            verify(
                body["choices"][0]["message"]["content"],
                {"order_id": "TS-101", "currency": "USD", "total_cents": 1250},
            )
            is False
        )
        detail = client.get("/v1/requests/" + body["id"], headers=h).json()
        attempt = detail["attempts"][0]
        assert attempt["schema_ok"] and detail["outcome"] is None
        for expected in [True, False]:
            label = {
                "request_id": body["id"],
                "attempt_id": attempt["attempt_id"],
                "dataset_version": "orders-v1",
                "validator_version": "exact-v1",
                "verdict": "fail",
            }
            assert (
                client.post(
                    "/v1/outcomes",
                    headers={
                        "Authorization": "Bearer " + os.environ["TS_VERIFIER_TOKEN"]
                    },
                    json=label,
                ).json()["new"]
                is expected
            )
        assert b.calls == 1


def test_readiness(monkeypatch):
    b = Mock("mock-b")
    app = create_app(Workspace.load(), (b,))
    monkeypatch.setattr(app.state.ledger, "ready", lambda: False)
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").status_code == 503
        assert not b.calls


def test_ambiguous_timeout():
    b = Mock("mock-b", "delay")
    with TestClient(create_app(Workspace.load(), (b,))) as client:
        h = headers()
        response = client.post(CHAT, headers=h, json=ORDER)
        assert response.status_code == 504
        rid = response.json()["request_id"]
        assert client.post(CHAT, headers=h, json=ORDER).json() == {
            "request_id": rid,
            "status": "deadline",
        }
        detail = client.get("/v1/requests/" + rid, headers=h).json()
        assert (
            detail["cost_nusd"] is None
            and detail["held_nusd"] == 10_000_000
            and b.calls == 1
        )


def test_metrics_agree_with_receipts():
    from prometheus_client.parser import text_string_to_metric_families

    app = create_app(Workspace.load())
    with TestClient(app) as client:
        h = headers()
        assert client.get("/metrics").status_code == 401

        def read():
            report = client.get("/metrics", headers=h)
            assert report.status_code == 200
            assert h["Idempotency-Key"] not in report.text
            return {
                sample.name: sample.value
                for family in text_string_to_metric_families(report.text)
                for sample in family.samples
                if sample.labels.get("source", "synthetic") == "synthetic"
            }

        before = read()
        for _ in range(2):
            assert client.post(CHAT, headers=h, json=ORDER).status_code == 200
        after = read()
        for name, change in [
            ("ts_jobs", 1),
            ("ts_attempts", 1),
            ("ts_known_nusd", 10_000_000),
        ]:
            assert after[name] - before.get(name, 0) == change
        assert app.state.ledger.reconcile()["balanced"]
