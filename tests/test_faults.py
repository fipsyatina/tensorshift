import os
from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tensorshift.adapters.mock import Mock
from tensorshift.api import create_app
from tensorshift.domain import Request
from tensorshift.services.dispatcher import dispatch
from tensorshift.services.workspace import Workspace

TEXT = "Order TS-101 contains one notebook. Total USD 12.50."


@pytest.mark.parametrize(
    "event,status",
    [
        ("lost", "outcome_unknown"),
        ("429", "outcome_unknown"),
        ("5xx", "outcome_unknown"),
        ("cancelled", "cancelled"),
        ("delay", "deadline"),
        ("wrong_total", "succeeded"),
        ("output", "partial_output"),
    ],
)
def test_stop(event, status):
    a, b = Mock("mock-a", event), Mock("mock-b")
    result = dispatch(Request(TEXT), (a, b), policy="cheapest")
    assert result.status == status and a.calls == 1 and not b.calls


def test_double_failure_and_pre_dispatch():
    for fault in ("invalid", "pre_dispatch"):
        a, b = Mock("mock-a", fault), Mock("mock-b", "extra")
        outcome = dispatch(Request(TEXT), (a, b), policy="cheapest")
        assert outcome.status == "schema" and a.calls == b.calls == 1
        assert outcome.cost_nusd == 10_000_000 + (fault == "invalid") * 3_000_000


def test_no_switch_after_output():
    a, b = Mock("mock-a", "output"), Mock("mock-b")
    result = dispatch(Request(TEXT), (a, b), policy="cheapest")
    assert (
        result.status == "partial_output" and b.calls == 0 and result.cost_nusd is None
    )


def test_eligibility():
    class External(Mock):
        def capabilities(self):
            return replace(super().capabilities(), external=True)

    b = External("mock-b")
    a = Mock("mock-a", "invalid")
    assert dispatch(Request(TEXT), (a, b)).status == "no_route"
    result = dispatch(Request(TEXT), (a, b), policy="cheapest", allow_external=True)
    assert result.status == "schema" and not b.calls
    assert ("mock-b", "privacy") in result.decisions[-1].excluded
    assert dispatch(Request(TEXT, task="tools"), (a, b)).status == "no_route"
    assert dispatch(Request(TEXT, max_tokens=9000), (a, b)).status == "no_route"


@pytest.mark.skipif(not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs PostgreSQL")
@pytest.mark.parametrize(
    "cap,event,status,price,held",
    [
        (20, "invalid", 200, 13, 0),
        (12, "invalid", 429, 3, 0),
        (20, "lost", 502, None, 3),
        (20, "delay", 504, None, 3),
        (20, "pre_dispatch", 200, 10, 0),
        (20, "cancelled", 502, None, 3),
        (20, "output", 502, None, 3),
    ],
)
def test_receipts(cap, event, status, price, held):
    config = replace(Workspace.load(), policy="cheapest", cap_nusd=cap * 1_000_000)
    a, b = Mock("mock-a", event), Mock("mock-b")
    app = create_app(config, (a, b))
    with TestClient(app) as client:
        h = {
            "Authorization": "Bearer " + config.client,
            "X-TS-Task": "extract_order",
            "Idempotency-Key": str(uuid4()),
        }
        body = {
            "model": "tensorshift/auto",
            "messages": [{"role": "user", "content": TEXT}],
        }
        result = client.post("/v1/chat/completions", headers=h, json=body)
        assert result.status_code == status
        rid = result.headers["X-Request-ID"]
        item = client.get("/v1/requests/" + rid, headers=h).json()
        assert item["cost_nusd"] == (None if price is None else price * 1_000_000)
        assert item["held_nusd"] == held * 1_000_000
        assert len(item["attempts"]) == 1 + (status == 200)
        if status == 200:
            for new in (True, False):
                verdict = client.post(
                    "/v1/outcomes",
                    headers={"Authorization": "Bearer " + config.verifier},
                    json={
                        "request_id": rid,
                        "attempt_id": item["attempts"][-1]["attempt_id"],
                        "dataset_version": "orders-v1",
                        "validator_version": "exact-v1",
                        "verdict": "pass",
                    },
                )
                assert verdict.json()["new"] is new
        duplicate = client.post("/v1/chat/completions", headers=h, json=body)
        assert duplicate.json() == {"request_id": rid, "status": item["status"]}
        assert app.state.ledger.reconcile()["balanced"]
        assert a.calls == 1 and b.calls == (status == 200)


def test_cancel_before_alternate():
    from threading import Event

    flag = Event()

    class Interrupt(Mock):
        def complete(self, request, timeout_ms):
            reply = super().complete(request, timeout_ms)
            flag.set()
            return reply

    a, b = Interrupt("mock-a", "invalid"), Mock("mock-b")
    result = dispatch(Request(TEXT), (a, b), policy="cheapest", cancelled=flag)
    assert (
        result.status == "cancelled" and not b.calls and result.cost_nusd == 3_000_000
    )


def test_bad_bounds_and_stable_tie():
    class Special(Mock):
        def quote(self, request):
            return 3_000_000 if request.max_tokens == 128 else None

    a, b = Special("mock-a"), Special("mock-b")
    assert (
        dispatch(Request(TEXT), (b, a), policy="cheapest").decisions[0].backend
        == "mock-a"
    )
    assert (
        dispatch(Request(TEXT, max_tokens=127), (b, a), policy="cheapest").status
        == "budget"
    )


@pytest.mark.skipif(not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs PostgreSQL")
def test_adapter_codes_are_bounded():
    from tensorshift.domain import Reply, Usage

    class Corrupt(Mock):
        def complete(self, request, timeout_ms):
            return Reply(None, Usage(None, "source_marker"), 1, "body_marker")

    cfg = Workspace.load()
    app = create_app(cfg, (Corrupt("mock-b"),))
    with TestClient(app) as client:
        h = {
            "Authorization": "Bearer " + cfg.client,
            "X-TS-Task": "extract_order",
            "Idempotency-Key": str(uuid4()),
        }
        resp = client.post(
            "/v1/chat/completions",
            headers=h,
            json={
                "model": "tensorshift/auto",
                "messages": [{"role": "user", "content": TEXT}],
            },
        )
        record = client.get("/v1/requests/" + resp.headers["X-Request-ID"], headers=h)
        assert "_marker" not in resp.text + record.text
        assert resp.json()["error"]["code"] == "outcome_unknown"


@pytest.mark.skipif(not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs PostgreSQL")
def test_deadline_rechecked_after_reservation(monkeypatch):
    import time

    class Slow(Mock):
        def capabilities(self):
            return replace(super().capabilities(), min_ms=200)

    cfg = Workspace.load()
    ledger = cfg.ledger()
    try:
        rid = ledger.claim(str(uuid4()), {}).request_id
        reserve = ledger.reserve

        def congested(*args, **kwargs):
            aid = reserve(*args, **kwargs)
            time.sleep(0.18)
            return aid

        monkeypatch.setattr(ledger, "reserve", congested)
        b = Slow("mock-b")
        result = dispatch(
            Request(TEXT, request_id=rid),
            (b,),
            ledger=ledger,
            started=time.monotonic() - 9.7,
        )
        assert result.status == "deadline" and b.calls == 0
        assert ledger.explain(rid)["held_nusd"] == 0 and result.cost_nusd == 0
    finally:
        ledger.close()


def test_untrusted_error_cannot_claim_schema():
    from tensorshift.domain import Reply, Usage

    class Misreported(Mock):
        def complete(self, request, timeout_ms):
            return Reply(None, Usage(3_000_000, "synthetic"), 1, "schema")

    a, b = Misreported("mock-a"), Mock("mock-b")
    result = dispatch(Request(TEXT), (a, b), policy="cheapest")
    assert result.status == "outcome_unknown" and not b.calls
