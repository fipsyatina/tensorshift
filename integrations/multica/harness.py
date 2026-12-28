"""Real FastAPI and disposable PostgreSQL. All verifier logic stays here."""

import argparse
import contextlib
import hashlib
import io
import json
import logging
import os
import re
import socket
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from threading import Event, Thread

import httpx
import psycopg
import uvicorn
from tensorshift.adapters.mock import Mock
from tensorshift.api import create_app
from tensorshift.domain import Reply, Request
from tensorshift.services.workspace import Workspace

from client import EXTRACT, RECEIPT, SAMPLE, STUDY, connected, contract
from launcher import HERE, MULTI, ROOT, SINGLE, grant, scan
from ts_multica.evidence import fixture
from ts_multica.scope import ID, PRICE, STUDIES, Row, Scope, private, require


class Controlled(Mock):
    def __init__(self) -> None:
        super().__init__("mock-b")
        self.arrived = Event()
        self.proceed = Event()
        self.proceed.set()

    def pause(self) -> None:
        self.arrived.clear()
        self.proceed.clear()

    def complete(self, request: Request, timeout_ms: int) -> Reply:
        require(request.messages == (("user", request.text),))
        require(request.task == "extract_order" and request.privacy == "local_only")
        require(
            request.max_tokens == 128
            and request.text in {fixture(ROOT, k) for k in (SINGLE, MULTI)}
        )
        self.arrived.set()
        require(self.proceed.wait(4))
        return super().complete(request, timeout_ms)


@contextlib.contextmanager
def gateway(mock: Controlled) -> Iterator[tuple[int, httpx.Client, io.StringIO]]:
    config = Workspace.load()
    require(config.dsn == os.environ["TS_TEST_DATABASE_URL"])
    workspace = Workspace(
        config.dsn,
        config.secret,
        config.client,
        config.verifier,
        config.daily_cap,
        fallback=False,
        cap_nusd=PRICE,
    )
    app = create_app(workspace, (mock,))
    diagnostics = io.StringIO()
    handler = logging.StreamHandler(diagnostics)
    logger = logging.getLogger()
    logger.addHandler(handler)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                access_log=False,
                log_config=None,
                proxy_headers=False,
                ws="none",
                log_level="warning",
            )
        )
        runner = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        runner.start()
        try:
            until = time.monotonic() + 10
            while not server.started and time.monotonic() < until:
                require(runner.is_alive())
                time.sleep(0.01)
            require(server.started)
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}",
                trust_env=False,
                timeout=5,
                follow_redirects=False,
                headers=bearer(workspace.client),
            ) as http:
                require(http.get("/readyz").status_code == 200)
                yield port, http, diagnostics
        finally:
            mock.proceed.set()
            server.should_exit = True
            runner.join(10)
            logger.removeHandler(handler)
            require(not runner.is_alive())


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": "Bearer " + token}


def expected(case: str) -> Row:
    # Ignore the printed total. Only the trusted verifier recomputes quantities.
    lines = fixture(ROOT, case).splitlines()
    items = [s.split() for s in lines[1:-1]]
    require(len(items) == (1 if case == SINGLE else 2))
    currency = items[0][3]
    cents = 0
    for tag, quantity, _, unit, price in items:
        require(
            tag == "ITEM"
            and currency == unit
            and re.fullmatch(r"[0-9]+\.[0-9]{2}", price)
        )
        cents += int(quantity) * int(price.replace(".", ""))
    return dict(order_id=lines[0].split()[1], currency=currency, total_cents=cents)


def verify(http: httpx.Client, case: str, delivery: Row) -> str:
    rid = delivery["request_id"]
    detail = http.get("/v1/requests/" + rid).json()
    (attempt,) = detail["attempts"]
    require(attempt["delivered"] and detail["outcome"] is None)
    label = dict(
        request_id=rid,
        attempt_id=attempt["attempt_id"],
        dataset_version="orders-v1",
        validator_version="exact-v1",
        verdict="pass" if delivery["order"] == expected(case) else "fail",
    )
    require(http.post("/v1/outcomes", json=label).status_code == 403)
    for fresh in (True, False):
        response = http.post(
            "/v1/outcomes", headers=bearer(os.environ["TS_VERIFIER_TOKEN"]), json=label
        )
        require(response.json() == {"accepted": True, "new": fresh})
    return str(attempt["attempt_id"])


def ledger(mock: Controlled) -> Row:
    with psycopg.connect(os.environ["TS_TEST_DATABASE_URL"]) as db:
        records = db.execute("""
            SELECT count(DISTINCT r.request_id),count(DISTINCT a.attempt_id),count(s.attempt_id),
                   count(*) FILTER(WHERE r.outcome='pass'),
                   count(*) FILTER(WHERE r.outcome='fail'),
                   coalesce(sum(s.cost_nusd),0),
                   coalesce(sum(a.reserved_nusd) FILTER(WHERE a.state='unknown'),0),
                   count(*) FILTER(WHERE a.state NOT IN ('resolved','unknown')
                       OR (a.state='resolved')<>(s.attempt_id IS NOT NULL)
                       OR a.cost_nusd IS DISTINCT FROM s.cost_nusd
                       OR a.external OR a.backend<>'mock-b' OR r.privacy<>'local_only'
                       OR a.reserved_nusd<>10000000 OR r.strategy<>'fixed')
            FROM requests r LEFT JOIN attempts a USING(request_id)
            LEFT JOIN settlements s USING(attempt_id)
        """).fetchone()
        if records is None:
            raise RuntimeError
        jobs, attempts, settled, verified, failed, spend, held, bad = map(int, records)
        require(not bad and jobs == attempts == mock.calls and settled * PRICE == spend)
        require(spend + held == jobs * PRICE)
        require(
            db.execute("SELECT sum(spent_nusd),sum(held_nusd) FROM budgets").fetchone()
            == (spend, held)
        )
        require(
            not db.execute(
                "SELECT attempt_id FROM settlements GROUP BY attempt_id HAVING count(*)>1"
            ).fetchall()
        )
    return dict(
        orders=jobs,
        attempts=attempts,
        paid_receipts=settled,
        passed=verified,
        failed=failed,
        unverified=jobs - verified - failed,
        simulated_nusd=spend if not held else None,
        known_nusd=spend,
        held_nusd=held,
    )


def clean(scope: Scope, http: httpx.Client, logs: io.StringIO, report: Row) -> None:
    metrics = http.get("/metrics")
    require(metrics.status_code == 200 and b"ts_job_seconds" in metrics.content)
    require(
        not any(
            marker in metrics.content
            for marker in (b"req_", b"att_", b"order-0", b"c28458", b"c12171")
        )
    )
    scan(
        metrics.content + logs.getvalue().encode() + json.dumps(report).encode(), scope
    )
    with psycopg.connect(os.environ["TS_TEST_DATABASE_URL"]) as db:
        for record in db.execute("""SELECT row_to_json(r),row_to_json(a),row_to_json(s)
                FROM requests r JOIN attempts a USING(request_id) LEFT JOIN settlements s USING(attempt_id)"""):
            scan(json.dumps(record).encode(), scope)


def handle(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def demo(mock: Controlled, port: int, http: httpx.Client, logs: io.StringIO) -> Row:
    links: list[Row] = []
    studies: dict[str, Row] = {}
    with grant(port) as (scope, config):
        with connected(scope, config) as client:
            for step, case in scope.steps.items():
                delivery = client.call(EXTRACT, dict(case_id=case, step_id=step))
                require(
                    delivery["delivery"] == "first"
                    and delivery["verification"] == "unverified"
                )
                rid = delivery["request_id"]
                attempt = verify(http, case, delivery)
                receipt = client.call(RECEIPT, dict(request_id=rid))
                require(
                    receipt["verification"] == "pass"
                    and receipt["settlements"] == 1
                    and receipt["simulated_nusd"] == PRICE
                )
                links.append(
                    dict(
                        task=handle(scope.task),
                        step=step,
                        request=handle(rid),
                        attempt=handle(attempt),
                        verification=receipt["verification"],
                        simulated_nusd=receipt["simulated_nusd"],
                    )
                )
            for name in STUDIES:
                response = client.call(STUDY, dict(study=name))
                studies[name] = {
                    k: response[k]
                    for k in ("decision", "manifest_sha256", "status")
                    if k in response
                }
        with connected(scope, config) as restarted:
            replay = restarted.call(EXTRACT, SAMPLE)
            require(handle(replay["request_id"]) == links[0]["request"])
            require(
                replay["delivery"] == "metadata"
                and replay["verification"] == "pass"
                and "order" not in replay
            )
            changed = restarted.call(EXTRACT, SAMPLE | {"case_id": MULTI}, error=True)
            require(
                changed["error"] == "conflict"
                and changed["request_id"] == replay["request_id"]
            )
        totals = ledger(mock)
        require(totals["paid_receipts"] == totals["passed"] == 2)
        report = dict(
            first=links,
            studies=studies,
            restart="metadata",
            case_change="conflict",
            ledger=totals,
        )
        clean(scope, http, logs, report)
        return report


def wait_terminal(http: httpx.Client, rid: str) -> Row:
    end = time.monotonic() + 5
    while time.monotonic() < end:
        result: Row = http.get("/v1/requests/" + rid).json()
        if result["status"] != "active":
            return result
        time.sleep(0.02)
    raise RuntimeError("Still active")


def recovery(mock: Controlled, port: int, http: httpx.Client, logs: io.StringIO) -> Row:
    results: Row = {}
    before = mock.calls
    with tempfile.TemporaryDirectory(dir="/tmp") as name:
        private_root = Path(name)
        task = "synthetic-tombstone-test"
        prevent_reissue(private_root, task)
        try:
            prevent_reissue(private_root, task)
        except SystemExit:
            results["reissue"] = "blocked"
        require(results.get("reissue") == "blocked")
        stale = private_root / "reports/r05/allocation"
        stale.mkdir(parents=True)
        (stale / "manifest.json").write_text("{}")
        with (
            grant(port, root=private_root) as (scope, config),
            connected(scope, config) as child,
        ):
            require(
                child.call(STUDY, {"study": "allocation"})["status"] == "unavailable"
            )
            results["stale"] = "unavailable"
            (Path(scope.state).parent / "grant.sock").unlink()
            require(child.call(EXTRACT, SAMPLE, error=True)["error"] == "revoked")
            results["revocation"] = "blocked"
    with grant(port, ttl=3) as (scope, config), connected(scope, config) as child:
        time.sleep(max(0, scope.expires - time.time() + 0.02))
        require(child.call(EXTRACT, SAMPLE, error=True)["error"] == "expired")
        results["expired"] = "blocked"
    require(mock.calls == before)
    # Force a real 202 under an open PostgreSQL dispatch marker.
    with grant(port, cap=PRICE) as (scope, config):
        with connected(scope, config) as owner, connected(scope, config) as duplicate:
            mock.pause()
            owner.send("tools/call", dict(name=EXTRACT, arguments=SAMPLE))
            require(mock.arrived.wait(3))
            active = duplicate.call(EXTRACT, SAMPLE)
            require(
                active["http_status"] == 202
                and active["simulated_nusd"] is None
                and active["held_nusd"] == PRICE
            )
            require(
                duplicate.call(
                    EXTRACT, dict(case_id=MULTI, step_id="order-02"), error=True
                )["error"]
                == "budget"
            )
            mock.proceed.set()
            first = owner.receive(allow_result=True)["structuredContent"]
            require(
                first["delivery"] == "first"
                and first["request_id"] == active["request_id"]
            )
            results["concurrent_duplicate"] = 202
            results["blocked_exposure"] = True
        with connected(scope, config) as retry:
            require(
                retry.call(
                    EXTRACT, dict(case_id=MULTI, step_id="order-02"), error=True
                )["error"]
                == "budget"
            )
            require(retry.call(EXTRACT, SAMPLE)["request_id"] == active["request_id"])
        clean(scope, http, logs, results)
    with grant(port) as (other, cfg), connected(other, cfg) as foreign:
        require(
            foreign.call(RECEIPT, dict(request_id=active["request_id"]), error=True)[
                "error"
            ]
            == "unknown_request"
        )
        require(
            http.get(
                "/v1/requests/" + active["request_id"],
                headers=bearer(os.environ["TS_VERIFIER_TOKEN"]),
            ).status_code
            == 403
        )
        results["cross_task"] = "rejected"
    for fault in ("invalid", "lost", "delay", "cancelled", "wrong_total"):
        mock.fault = fault
        before = mock.calls
        with grant(port) as (scope, config), connected(scope, config) as client:
            first = client.call(EXTRACT, SAMPLE)
            if fault == "wrong_total":
                verify(http, SINGLE, first)
            else:
                require("order" not in first)
            duplicate_result = client.call(EXTRACT, SAMPLE)
            require(
                duplicate_result["delivery"] == "metadata"
                and "order" not in duplicate_result
            )
            require(
                first["request_id"] == duplicate_result["request_id"]
                and mock.calls == before + 1
            )
            if fault == "wrong_total":
                require(duplicate_result["verification"] == "fail")
            elif fault == "invalid":
                require(
                    first["status"] == "schema" and first["simulated_nusd"] == PRICE
                )
            else:
                require(
                    first["simulated_nusd"] is None
                    and duplicate_result["held_nusd"] == PRICE
                )
            results[fault] = dict(
                status=first["status"],
                settlements=first["settlements"],
                simulated_nusd=first["simulated_nusd"],
                verification=duplicate_result["verification"],
            )
            clean(scope, http, logs, results)
    mock.fault = "valid"
    for cut in ("disconnect", "timeout", "cancel"):
        with grant(port, timeout=0.5 if cut == "timeout" else 6) as (scope, config):
            before = mock.calls
            with connected(scope, config, killed=cut == "disconnect") as owner:
                mock.pause()
                serial = owner.send("tools/call", dict(name=EXTRACT, arguments=SAMPLE))
                require(mock.arrived.wait(3))
                if cut == "disconnect":
                    owner.process.kill()
                    owner.process.wait(timeout=2)
                elif cut == "timeout":
                    timeout = owner.receive()["structuredContent"]
                    require(
                        timeout["status"] == "uncertain"
                        and timeout["simulated_nusd"] is None
                    )
                else:
                    owner.send(
                        "notifications/cancelled", dict(requestId=serial), notify=True
                    )
                    stream = owner.process.stdout
                    if stream is None:
                        raise RuntimeError
                    import select

                    require(select.select([stream], [], [], 2)[0])
                    raw = stream.readline(4096)
                    scan(raw, scope)
                    require(
                        json.loads(raw)["id"] == serial and "error" in json.loads(raw)
                    )
                time.sleep(0.08)
                mock.proceed.set()
            with connected(scope, config) as retry:
                replay = retry.call(EXTRACT, SAMPLE)
                require(
                    replay["delivery"] in ("metadata", "active")
                    and "order" not in replay
                )
                terminal = wait_terminal(http, replay["request_id"])
                require(terminal["outcome"] is None and before + 1 == mock.calls)
                recovered = retry.call(RECEIPT, dict(request_id=replay["request_id"]))
                require(
                    recovered["verification"] == "unverified"
                    and recovered["settlements"] == 1
                )
                results[cut] = dict(
                    delivery=replay["delivery"],
                    status=terminal["status"],
                    verification="unverified",
                    settlements=recovered["settlements"],
                )
            clean(scope, http, logs, results)
    # A different normalized payload sharing the grant's key elicits a real HTTP 409.
    with grant(port) as (scope, config), connected(scope, config) as client:
        response = http.post(
            "/v1/chat/completions",
            headers={
                "Idempotency-Key": scope.key("order-01"),
                "X-TS-Task": "extract_order",
                "X-TS-Privacy": "local_only",
            },
            json=dict(
                model="tensorshift/auto",
                stream=False,
                max_completion_tokens=128,
                messages=[dict(role="user", content=fixture(ROOT, MULTI))],
            ),
        )
        require(response.status_code == 200)
        before = mock.calls
        scope.claim("order-01", SINGLE)
        scope.bind("order-01", response.json()["id"])
        conflict = client.call(EXTRACT, SAMPLE, error=True)
        require(
            conflict["status"] == "conflict"
            and conflict["request_id"] == response.json()["id"]
            and mock.calls == before
        )
        results["gateway_conflict"] = 409
        clean(scope, http, logs, results)
    totals = ledger(mock)
    require(
        totals["orders"] == 12
        and totals["attempts"] == 12
        and totals["paid_receipts"] == 9
    )
    require(
        totals["passed"] == 2 and totals["failed"] == 1 and totals["unverified"] == 9
    )
    require(
        totals["known_nusd"] == 9 * PRICE
        and totals["held_nusd"] == 3 * PRICE
        and totals["simulated_nusd"] is None
    )
    results["ledger"] = totals
    return results


def prevent_reissue(parent: Path, task: str) -> None:
    marker = parent / ("ts-r06-used-" + hashlib.sha256(task.encode()).hexdigest())
    try:
        marker.mkdir(mode=0o700)
    except FileExistsError:
        raise SystemExit("Task already used. Reconcile the original launch.") from None


def smoke(
    args: argparse.Namespace,
    mock: Controlled,
    port: int,
    http: httpx.Client,
    logs: io.StringIO,
) -> Row:
    require(args.isolated_local and args.workspace and args.agent and args.task)
    # A manual launch is a new task only. A second launcher cannot recreate
    # a lost grant, even with a new agent or workspace.
    require(re.fullmatch(ID, args.task))
    require(args.registry)
    registry = Path(args.registry)
    private(registry)
    require(not registry.resolve().is_relative_to(ROOT))
    prevent_reissue(registry, args.task)
    with grant(
        port,
        cap=PRICE,
        steps={"order-01": SINGLE},
        ids=(args.workspace, args.agent, args.task),
    ) as (scope, config):
        endpoint = Path(scope.state).parent
        print(json.dumps(config), flush=True)
        print(
            f"Teardown with ./integrations/multica/run teardown {endpoint.name}",
            flush=True,
        )
        print((HERE / "TASK.md").read_text(), flush=True)
        while time.time() < scope.expires - 1:
            if (endpoint / "stop").exists():
                return dict(smoke="closed")
            with scope.transaction() as db:
                seen = {row[0] for row in db.execute("SELECT action FROM observed")}
            if seen == {"extract", "receipt", *STUDIES}:
                report = dict(smoke="tool calls observed", ledger=ledger(mock))
                clean(scope, http, logs, report)
                return report
            time.sleep(0.25)
    raise RuntimeError("No complete synthetic tool sequence observed")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["demo", "test", "smoke"])
    parser.add_argument("--isolated-local", action="store_true")
    for option in ("workspace", "agent", "task", "registry"):
        parser.add_argument("--" + option)
    args = parser.parse_args()
    mock = Controlled()
    with gateway(mock) as (port, http, logs):
        if args.command == "smoke":
            output = smoke(args, mock, port, http, logs)
        else:
            output = dict(contract=contract(), demo=demo(mock, port, http, logs))
            if args.command == "test":
                output["recovery"] = recovery(mock, port, http, logs)
        print(json.dumps(output, sort_keys=True))


if __name__ == "__main__":
    main()
