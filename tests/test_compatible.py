"""A real HTTP server representing an external provider on a private test socket."""

import json
import os
import secrets
import time
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from types import SimpleNamespace
from uuid import uuid4

import pytest

from tensorshift.adapters.compatible import Compatible
from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.orders import classify
from tensorshift.services.dispatcher import dispatch
from tensorshift.services.workspace import Workspace

REV = "extract-emulator-v1"
ORDER = "Order TS-101\nITEM 1 notebook USD 12.50\nTotal USD 12.50."
CONTENT = '{"order_id":"TS-101","currency":"USD","total_cents":1250}'
REQUEST = Request(
    ORDER,
    privacy="allowed",
    stratum=classify(ORDER),
    messages=(("system", "Extract a JSON order."), ("user", ORDER)),
)


@pytest.fixture
def emulator():
    secret = secrets.token_hex(32)
    state = SimpleNamespace(
        status=200,
        received=[],
        cancelled=None,
        delay=0,
        payload={
            "model": REV,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": CONTENT},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 15, "completion_tokens": 9, "total_tokens": 24},
        },
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state.received.append(
                (
                    self.path,
                    self.headers.get("Authorization") == "Bearer " + secret,
                    data,
                )
            )
            if state.cancelled is not None:
                state.cancelled.set()
            time.sleep(state.delay)
            try:
                self.send_response(state.status)
                self.send_header("Content-Type", "application/json")
                if state.status == 307:
                    self.send_header("Location", "/moved")
                self.end_headers()
                self.wfile.write(json.dumps(state.payload).encode())
            except (BrokenPipeError, ConnectionResetError):
                pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        try:
            origin = "http://127.0.0.1:" + str(server.server_port)
            adapter = Compatible(
                origin,
                origin,
                REV,
                secret,
                enabled=True,
                input_nusd=1000,
                output_nusd=2000,
            )
            assert secret not in repr(adapter)
            yield adapter, state
        finally:
            server.shutdown()
            worker.join(timeout=3)


def run(adapter, request=REQUEST, **kwargs):
    return dispatch(
        request,
        (adapter, Mock("mock-b")),
        baseline="compatible",
        allow_external=True,
        **kwargs,
    )


def test_mapping_and_usage(emulator, monkeypatch):
    adapter, state = emulator
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "")
    result = run(adapter)
    assert result.content == CONTENT
    (attempt,) = result.attempts
    assert attempt.candidate.revision == REV and attempt.candidate.external
    assert attempt.reply.usage.cost_nusd == 33000
    assert attempt.reply.usage.source == "synthetic"
    assert attempt.reply.ttft_ms is None
    assert REQUEST.stratum == "single"
    assert state.received == [
        (
            "/v1/chat/completions",
            True,
            {
                "messages": [
                    {"role": "system", "content": "Extract a JSON order."},
                    {"role": "user", "content": ORDER},
                ],
                "model": REV,
                "max_completion_tokens": 128,
                "stream": False,
            },
        )
    ]


def test_permission_price_and_locality(emulator):
    adapter, state = emulator
    for target in (
        "https://example.invalid",
        "http://localhost:9000",
        adapter.origin + "/x",
        adapter.origin + "@example.invalid",
    ):
        with pytest.raises(ValueError):
            replace(adapter, origin=target, allowed_origin=target)
    with pytest.raises(ValueError):
        replace(adapter, allowed_origin="http://127.0.0.1:1")
    assert run(replace(adapter, enabled=False)).status == "no_route"
    assert run(replace(adapter, token="")).status == "no_route"
    for price in (None, True, -1, 2**63):
        assert run(replace(adapter, input_nusd=price)).status == "budget"
    assert (
        run(adapter, replace(REQUEST, cap_nusd=adapter.quote(REQUEST) - 1)).status
        == "budget"
    )
    assert run(adapter, replace(REQUEST, privacy="local_only")).status == "no_route"
    assert dispatch(REQUEST, (adapter,), baseline="compatible").status == "no_route"
    for fault in ("invalid", "pre_dispatch", "lost", "delay"):
        private = replace(REQUEST, privacy="local_only")
        local = Mock("mock-b", fault)
        result = dispatch(private, (local, adapter), allow_external=True)
        assert not result.content and local.calls == 1
    assert not state.received


@pytest.mark.parametrize("code", [307, 401, 429, 500, 503])
def test_failure_never_retries(emulator, code):
    adapter, state = emulator
    state.status = code
    marker = uuid4().hex
    state.payload = {"error": marker}
    result = run(adapter)
    assert result.status == "outcome_unknown"
    assert result.cost_nusd is None
    assert len(result.attempts) == len(state.received) == 1
    assert marker not in repr(result)


@pytest.mark.parametrize(
    "fault",
    [
        "revision",
        "truncated",
        "missing",
        "invalid_tokens",
        "missing_usage",
        "overcharge",
    ],
)
def test_partial_results(emulator, fault):
    adapter, state = emulator
    if fault == "revision":
        state.payload["model"] = "changed-v2"
    elif fault == "truncated":
        state.payload["choices"][0]["finish_reason"] = "length"
    elif fault == "missing":
        del state.payload["choices"]
    elif fault == "invalid_tokens":
        state.payload["usage"]["prompt_tokens"] = True
    elif fault == "missing_usage":
        del state.payload["usage"]
    elif fault == "overcharge":
        state.payload["usage"] = {"prompt_tokens": 5000, "completion_tokens": 0}
    result = run(adapter)
    if fault in ("missing_usage", "invalid_tokens"):
        assert result.content == CONTENT and result.cost_nusd is None
        assert result.attempts[0].reply.usage.prompt_tokens is None
    elif fault == "overcharge":
        assert result.cost_nusd == 5_000_000 > adapter.quote(REQUEST)
    else:
        assert result.status == "outcome_unknown" and result.content is None
        assert result.cost_nusd == 33000
    assert len(result.attempts) == len(state.received) == 1


def test_timeout_and_cancellation(emulator):
    adapter, state = emulator
    state.delay = 0.25
    reply = adapter.complete(REQUEST, 120)
    assert reply.error == "deadline" and reply.usage.cost_nusd is None
    assert len(state.received) == 1
    cancelled = Event()
    state.delay = 0
    state.cancelled = cancelled
    result = run(adapter, cancelled=cancelled)
    assert result.status == "cancelled" and not result.content
    assert result.cost_nusd == 33000
    assert run(adapter, cancelled=cancelled).status == "cancelled"
    assert len(state.received) == 2


@pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs disposable PostgreSQL"
)
def test_unknown_receipt_and_daily_denial(emulator):
    adapter, state = emulator
    del state.payload["usage"]
    config = Workspace.load()
    ledger = config.ledger()
    key = uuid4().hex
    try:
        # A logically external emulator must respect journal privacy too.
        private = ledger.claim(uuid4().hex, {"case": 0}, privacy="local_only")
        run(adapter, replace(REQUEST, request_id=private.request_id), ledger=ledger)
        assert not state.received
        claim = ledger.claim(key, {"case": 1}, privacy="allowed")
        result = run(
            adapter, replace(REQUEST, request_id=claim.request_id), ledger=ledger
        )
        assert result.content == CONTENT and result.cost_nusd is None
        saved = ledger.explain(claim.request_id)
        assert saved["held_nusd"] == adapter.quote(REQUEST)
        assert saved["attempts"][0]["model_revision"] == REV
        assert not ledger.claim(key, {"case": 1}, privacy="allowed").owner
    finally:
        ledger.close()
    ledger = replace(config, daily_cap=1).ledger()
    try:
        claim = ledger.claim(uuid4().hex, {"case": 2}, privacy="allowed")
        result = run(
            adapter, replace(REQUEST, request_id=claim.request_id), ledger=ledger
        )
        assert result.status == "budget"
        assert len(state.received) == 1
    finally:
        ledger.close()
