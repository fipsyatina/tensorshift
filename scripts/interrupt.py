"""Stop real loopback workers at controlled points in a fresh test database."""

import json
import multiprocessing as mp
import os
import signal
import socket
import time
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from uuid import uuid4

import psycopg
import uvicorn
from fastapi.testclient import TestClient

from tensorshift.adapters.mock import Mock
from tensorshift.api import create_app
from tensorshift.services.workspace import Workspace
from tensorshift.storage import journal

PHASES = ("reserved", "marked", "sent", "settling", "pressure", "midnight", "output")
PATH = "/v1/chat/completions"
BODY = {
    "model": "tensorshift/auto",
    "messages": [
        {
            "role": "user",
            "content": "Order TS-101 contains one notebook. Total USD 12.50.",
        }
    ],
}
UNIT = 10_000_000


def headers(key):
    return {
        "Authorization": "Bearer " + os.environ["TS_CLIENT_TOKEN"],
        "Idempotency-Key": key,
        "X-TS-Task": "extract_order",
        "X-TS-Privacy": "allowed",
        "Content-Type": "application/json",
    }


def worker(sock, phase, events):
    """These hooks and the process are confined to the synthetic drill."""
    config = Workspace.load()
    mock = Mock("mock-b")
    api = create_app(config, (mock,))
    ledger = api.state.ledger

    def stop():
        events.send(phase)
        time.sleep(60)
        raise RuntimeError("Parent missed interruption")

    reserve = ledger.reserve
    mark = ledger.dispatch
    receipt = journal._receipt
    settle = ledger.settle
    call = mock.complete

    def reserve_hook(*args, **kw):
        aid = reserve(*args, **kw)
        events.send(("attempt", args[0], aid))
        if phase == "reserved":
            stop()
        return aid

    def mark_hook(*args):
        ok = mark(*args)
        if ok and phase == "marked":
            stop()
        return ok

    def call_hook(*args):
        reply = call(*args)
        events.send("send")
        if phase == "sent":
            stop()
        if phase == "midnight":
            with psycopg.connect(os.environ["TS_MIGRATION_URL"]) as db:
                db.execute("SET LOCAL TIME ZONE 'UTC'")
                db.execute(
                    "INSERT INTO budgets(budget_day,cap_nusd,held_nusd) SELECT current_date-1,cap_nusd,%s FROM budgets WHERE budget_day=current_date",
                    (UNIT,),
                )
                changed = db.execute(
                    "UPDATE attempts SET budget_day=current_date-1 WHERE request_id=%s AND state='dispatching'",
                    (args[0].request_id[4:],),
                ).rowcount
                assert changed == 1
                db.execute(
                    "UPDATE budgets SET held_nusd=held_nusd-%s WHERE budget_day=current_date",
                    (UNIT,),
                )
        return reply

    def receipt_hook(*args):
        receipt(*args)
        if phase == "settling":
            stop()

    def settle_hook(*args, **kw):
        if phase == "pressure":
            # Hold every slot. A separate observer waits for actual pool contention.
            import threading

            slots = [ledger.pool.getconn() for _ in range(ledger.pool.max_size)]

            def observe():
                while not ledger.pool.get_stats()["requests_waiting"]:
                    time.sleep(0.005)
                events.send("pressure")

            threading.Thread(target=observe, daemon=True).start()
            try:
                return settle(*args, **kw)
            finally:
                for slot in slots:
                    ledger.pool.putconn(slot)
        ok = settle(*args, **kw)
        if phase == "midnight":
            stop()
        return ok

    ledger.reserve = reserve_hook
    ledger.dispatch = mark_hook
    journal._receipt = receipt_hook
    mock.complete = call_hook
    ledger.settle = settle_hook

    async def transport(scope, receive, send):
        async def transmit(message):
            if (
                scope.get("path") == PATH
                and phase == "output"
                and message["type"] == "http.response.body"
                and message.get("body")
            ):
                await send(dict(message, body=message["body"][:1], more_body=True))
                stop()
            await send(message)

        await api(scope, receive, transmit)

    server = uvicorn.Server(
        uvicorn.Config(
            transport, log_level="critical", proxy_headers=False, access_log=False
        )
    )
    server.run(sockets=[sock])


def exercise(ctx, phase, key):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        receive, send = ctx.Pipe(duplex=False)
        process = ctx.Process(target=worker, args=(sock, phase, send))
        process.start()
        send.close()
        sock.close()
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            for _ in range(200):
                assert process.is_alive()
                try:
                    conn.request("GET", "/readyz")
                    response = conn.getresponse()
                    response.read()
                    if response.status == 200:
                        break
                except OSError:
                    conn.close()
                time.sleep(0.025)
            else:
                raise RuntimeError("Worker unavailable")
            conn.request("POST", PATH, body=json.dumps(BODY), headers=headers(key))
            assert receive.poll(7)
            what, rid, aid = receive.recv()
            assert what == "attempt"
            assert receive.poll(7)
            event = receive.recv()
            sent = int(event == "send")
            if sent:
                assert receive.poll(7)
                event = receive.recv()
            assert event == phase
            assert sent == int(phase not in ("reserved", "marked"))
            if phase == "output":
                reply = conn.getresponse()
                assert reply.status == 200 and len(reply.read(1)) == 1
        finally:
            process.kill()
            process.join(5)
            conn.close()
            receive.close()
        assert process.exitcode == -signal.SIGKILL
        return rid, aid, sent


def main():
    config = Workspace.load()
    if config.dsn != os.getenv("TS_TEST_DATABASE_URL"):
        raise SystemExit("Use the disposable PostgreSQL runner")
    with psycopg.connect(config.dsn, autocommit=True) as db:
        if (
            not db.info.host.startswith("/tmp/tspg-")
            or db.execute("SELECT count(*) FROM requests").fetchone()[0]
        ):
            raise SystemExit("A clean disposable database is required")
    ctx = mp.get_context("spawn")
    work = {}
    for phase in PHASES:
        key = str(uuid4())
        work[phase] = (key, *exercise(ctx, phase, key))
        print("Interrupted", phase, flush=True)
    evidence = {}
    with closing(config.ledger()) as ledger:
        with ledger.pool.connection() as db:
            remaining = db.execute(
                "SELECT extract(epoch from max(deadline_at)-clock_timestamp()) AS s FROM requests"
            ).fetchone()["s"]
        time.sleep(max(float(remaining), 0) + 0.1)
        ledger.recover()
        assert ledger.recover() == 0
        mock = Mock("mock-b")
        with TestClient(create_app(config, (mock,))) as client:
            for phase, (key, rid, aid, sent) in work.items():
                replay = client.post(PATH, headers=headers(key), json=BODY)
                meta = ledger.explain(rid)
                assert meta["privacy"] == "local_only" and len(meta["attempts"]) == 1
                a = meta["attempts"][0]
                assert a["attempt_id"] == aid and a["backend"] == "mock-b"
                expected = (
                    "succeeded"
                    if phase in ("output", "midnight")
                    else "deadline"
                    if phase == "reserved"
                    else "outcome_unknown"
                )
                assert meta["status"] == expected
                assert replay.status_code == 200 and replay.json() == dict(
                    request_id=rid, status=expected
                )
                assert mock.calls == 0
                unknown = expected == "outcome_unknown"
                assert meta["cost_nusd"] == (
                    None if unknown else UNIT if expected == "succeeded" else 0
                )
                assert meta["held_nusd"] == (UNIT if unknown else 0)
                assert (a["receipt"] is None) == unknown
                evidence[phase] = dict(
                    mock_calls=sent,
                    duplicate_calls=mock.calls,
                    status=expected,
                    cost_nusd=meta["cost_nusd"],
                    held_nusd=meta["held_nusd"],
                )
        audit = ledger.reconcile()
        assert audit["balanced"] and len(audit["days"]) == 2
        assert [(d["spent_nusd"], d["held_nusd"]) for d in audit["days"]] == [
            (UNIT, 0),
            (UNIT, 4 * UNIT),
        ]
        totals = dict(
            balanced=True,
            spent_nusd=2 * UNIT,
            held_nusd=4 * UNIT,
            yesterday_spent=UNIT,
            repeated_calls=0,
        )
        data = dict(
            exit="SIGKILL",
            synthetic=True,
            submitted=len(work),
            phases=evidence,
            rollover="Synthetic reservation moved to previous UTC day before settlement",
            summary=totals,
        )
        Path("reports/release/interrupt.json").write_text(
            json.dumps(data, indent=2) + "\n"
        )
        print(json.dumps(totals))


if __name__ == "__main__":
    main()
