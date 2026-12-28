"""Black-box contract against two installed CLI processes and real PostgreSQL."""

import json
import os
import secrets
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from uuid import UUID, uuid4

import psycopg
import pytest

CHAT = "/v1/chat/completions"
OUTCOMES = "/v1/outcomes"


def private(data, markers):
    """Do not let pytest's assertion rewriter print the evidence on a leak."""
    if any(value.encode() in data for value in markers):
        pytest.fail("Protected material in diagnostics", pytrace=False)


def request(port, route, expected, headers=None, body=None, markers=()):
    __tracebackhide__ = True
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    payload = json.dumps(body).encode() if body is not None else None
    try:
        connection.request(
            "GET" if payload is None else "POST",
            route,
            payload,
            {"Content-Type": "application/json", **(headers or {})},
        )
        reply = connection.getresponse()
        data = reply.read()
        private(data + str(reply.headers).encode(), markers)
        if reply.status != expected:
            pytest.fail(
                f"{route} expected {expected}, got {reply.status}", pytrace=False
            )
        result = json.loads(data)
        if expected >= 400:
            identity = reply.getheader("X-Request-ID")
            assert identity and identity.startswith("req_")
            assert result["request_id"] == identity
            assert result["error"]["code"]
        if route == CHAT and expected == 200:
            assert reply.getheader("X-Request-ID") == result.get(
                "id", result.get("request_id")
            )
        return result
    finally:
        connection.close()


@contextmanager
def serve(env, markers):
    __tracebackhide__ = True
    # Never shut down an existing service or pass credentials to an occupied port.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env["TS_PORT"] = str(port)
    with tempfile.TemporaryFile() as logs:
        child = subprocess.Popen(
            ["tensorshift", "serve"],
            env=env,
            stdout=logs,
            stderr=logs,
        )
        try:
            end = time.monotonic() + 10
            while time.monotonic() < end:
                if child.poll() is not None:
                    pytest.fail(
                        "Installed service exited before readiness", pytrace=False
                    )
                try:
                    health = request(port, "/healthz", 200)
                except ConnectionRefusedError:
                    time.sleep(0.05)
                    continue
                assert health == {"status": "ok"}
                request(port, "/readyz", 200)
                assert child.poll() is None
                break
            else:
                pytest.fail("Local service did not become ready")
            yield port
        finally:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                pytest.fail("Shutdown timed out")
            logs.seek(0)
            private(logs.read(), markers)


def test_installed_service_restart():
    if not os.getenv("TS_TEST_DATABASE_URL"):
        pytest.skip("Needs disposable PostgreSQL via scripts/postgres.py run")
    env = {k: v for k, v in os.environ.items() if not k.startswith("TS_")}
    env.update(
        TS_DATABASE_URL=os.environ["TS_TEST_DATABASE_URL"],
        TS_DAILY_CAP_NUSD="1000000000",
        TS_CLIENT_TOKEN=secrets.token_hex(32),
        TS_VERIFIER_TOKEN=secrets.token_hex(32),
        TS_HMAC_SECRET=secrets.token_hex(32),
    )
    client = {"Authorization": "Bearer " + env["TS_CLIENT_TOKEN"]}
    verifier = {"Authorization": "Bearer " + env["TS_VERIFIER_TOKEN"]}
    key = secrets.token_hex(24)
    headers = {
        **client,
        "Idempotency-Key": key,
        "X-TS-Task": "extract_order",
        "X-TS-Privacy": "allowed",
    }
    marker = "input-" + uuid4().hex
    markers = [
        marker,
        key,
        env["TS_CLIENT_TOKEN"],
        env["TS_VERIFIER_TOKEN"],
        env["TS_HMAC_SECRET"],
        "one notebook",
        "TS-101",
        "total_cents",
    ]
    order = {
        "model": "tensorshift/auto",
        "messages": [
            {"role": "system", "content": marker},
            {
                "role": "user",
                "content": "Order TS-101 contains one notebook. Total USD 12.50.",
            },
        ],
        "max_completion_tokens": 128,
        "stream": False,
    }
    with serve(env, markers) as port:
        request(port, "/openapi.json", 401)
        schema = request(port, "/openapi.json", 200, client)
        assert {CHAT, OUTCOMES, "/v1/requests/{request_id}"} <= schema["paths"].keys()
        missing = "/v1/requests/req_" + str(uuid4())
        request(port, missing, 404, client)
        request(port, CHAT, 401, body=order, markers=markers)
        request(port, CHAT, 403, verifier, order, markers=markers)
        request(port, OUTCOMES, 403, client, {}, markers=markers)
        for missing_header in ("Idempotency-Key", "X-TS-Task"):
            broken = headers.copy()
            del broken[missing_header]
            request(port, CHAT, 422, broken, order, markers=markers)
        for override in [
            {"model": "mock-a"},
            {"max_tokens": 128},
            {"max_completion_tokens": True},
            {"max_completion_tokens": 0},
            {"max_completion_tokens": 1025},
            {"messages": [{"role": "user", "content": "    "}]},
            {"stream": True},
            {"tools": []},
            {"n": 2},
            {"difficulty": marker},
            {"messages": []},
            {"messages": [{"role": "user", "content": [{"type": "image"}]}]},
            {"messages": [{"role": "assistant", "content": marker}]},
            {"messages": [{"role": "tool", "content": marker}, order["messages"][-1]]},
        ]:
            request(port, CHAT, 422, headers, order | override, markers=markers)
        for name in ("X-TS-Task", "X-TS-Privacy"):
            request(port, CHAT, 422, headers | {name: marker}, order, markers=markers)
        large = {"extra": "x" * 65537}
        request(port, CHAT, 401, body=large, markers=markers)
        request(port, CHAT, 413, headers, large, markers=markers)
        # Reuse the rejected probes' key. None of those probes may have claimed it.
        reply = request(port, CHAT, 200, headers, order, markers=markers[:6])
        identity = reply["id"]
        assert identity.startswith("req_")
        uid = UUID(identity.removeprefix("req_"))
        assert reply["model"] == "tensorshift/auto"
        assert reply["object"] == "chat.completion"
        (choice,) = reply["choices"]
        assert choice["message"]["role"] == "assistant"
        assert json.loads(choice["message"]["content"]) == {
            "order_id": "TS-101",
            "total_cents": 1250,
            "currency": "USD",
        }
        usage = reply["usage"]
        assert (
            usage["total_tokens"] == usage["completion_tokens"] + usage["prompt_tokens"]
        )
        lookup = "/v1/requests/" + identity
        detail = request(port, lookup, 200, client, markers=markers)
        assert detail["privacy"] == "local_only"
        assert "key_hmac" not in detail and "payload_hmac" not in detail
        assert detail["policy_version"] and detail["price_version"]
        assert detail["outcome"] is None
        assert detail["cost_nusd"] == 10_000_000
        (attempt,) = detail["attempts"]
        assert attempt["attempt_id"].startswith("att_")
        assert attempt["backend"] == "mock-b"
        assert attempt["schema_ok"] is True
        label = {
            "request_id": identity,
            "attempt_id": attempt["attempt_id"],
            "dataset_version": "orders-v1",
            "validator_version": "exact-v1",
            "verdict": "pass",
        }
        for override in [
            {"dataset_version": "orders-v2"},
            {"validator_version": "exact-v2"},
            {"attempt_id": "att_" + str(uuid4())},
        ]:
            request(port, OUTCOMES, 409, verifier, label | override, markers=markers)
        request(
            port, OUTCOMES, 422, verifier, label | {"verdict": marker}, markers=markers
        )
        request(port, OUTCOMES, 200, verifier, label)
    with serve(env, markers) as port:
        alias = order.copy()
        del alias["stream"]
        alias["max_tokens"] = alias.pop("max_completion_tokens")
        duplicate = request(port, CHAT, 200, headers, alias, markers=markers)
        assert duplicate == {"request_id": identity, "status": "succeeded"}
        request(
            port,
            CHAT,
            409,
            headers,
            order | {"max_completion_tokens": 64},
            markers=markers,
        )
        request(port, OUTCOMES, 200, verifier, label)
        request(port, OUTCOMES, 409, verifier, label | {"verdict": "fail"})
        detail = request(port, lookup, 200, client, markers=markers)
        assert detail["outcome"] == "pass"
        assert detail["attempts"] == [attempt]
        cli = subprocess.run(
            ["tensorshift", "explain", identity],
            env=env,
            capture_output=True,
            timeout=10,
        )
        private(cli.stdout + cli.stderr, markers)
        assert cli.returncode == 0
        assert json.loads(cli.stdout) == detail
    with psycopg.connect(env["TS_DATABASE_URL"]) as db:
        rows = db.execute(
            """SELECT row_to_json(r), row_to_json(a), row_to_json(s)
               FROM requests r LEFT JOIN attempts a USING (request_id)
               LEFT JOIN settlements s USING (attempt_id)
               WHERE r.request_id = %s""",
            [uid],
        ).fetchall()
        private(json.dumps(rows).encode(), markers)
        ((saved, dispatch, receipt),) = rows
        assert saved["outcome"] == "pass"
        assert dispatch["delivered"]
        assert receipt["cost_nusd"] == 10_000_000
