import os
from uuid import uuid4

import pytest

from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.services.dispatcher import dispatch


def test_provider_boundary():
    if not os.getenv("TS_TEST_DATABASE_URL"):
        pytest.skip("Requires private PostgreSQL")
    from tensorshift.storage import Ledger

    ledger = Ledger(
        os.environ["TS_TEST_DATABASE_URL"],
        os.environ["TS_HMAC_SECRET"].encode(),
        1_000_000_000,
        max_size=1,
    )
    key = str(uuid4())
    claim = ledger.claim(key, {"case": 42})
    marks = []

    class Probe(Mock):
        def complete(self, request, timeout_ms):
            # Using the only pool slot here proves it is free during I/O.
            with ledger.pool.connection() as conn:
                marks.append(
                    conn.execute(
                        "SELECT state FROM attempts WHERE request_id=%s",
                        (request.request_id[4:],),
                    ).fetchone()["state"]
                )
            raise RuntimeError("PRIVATE_PROVIDER_BODY")

    adapter = Probe("mock-b")
    try:
        result = dispatch(
            Request("private", request_id=claim.request_id), (adapter,), ledger=ledger
        )
        assert result.status == "outcome_unknown" and result.cost_nusd is None
        assert marks == ["dispatching"]
        duplicate = ledger.claim(key, {"case": 42})
        assert not duplicate.owner and duplicate.status != "active"
        explanation = ledger.explain(claim.request_id)
        assert "PRIVATE_PROVIDER_BODY" not in str(explanation)
        assert explanation["cost_nusd"] is None
    finally:
        ledger.close()


def test_migration_boundary():
    import psycopg

    if not os.getenv("TS_TEST_DATABASE_URL"):
        pytest.skip("Requires private PostgreSQL")
    with psycopg.connect(os.environ["TS_TEST_DATABASE_URL"]) as connection:
        assert connection.execute("""
            SELECT current_user, has_schema_privilege('public','create'),
                   has_table_privilege('settlements','UPDATE'),
                   has_table_privilege('attempts','DELETE'),
                   has_table_privilege('requests','SELECT')
        """).fetchone() == ("ts_app", False, False, False, True)
        assert connection.execute("""
            SELECT COUNT(*) FROM pg_tables WHERE tableowner='ts_owner'
            AND tablename IN ('requests','attempts','settlements','budgets')
        """).fetchone() == (4,)


def test_atomic_claim_with_in_flight_provider():
    from concurrent.futures import ThreadPoolExecutor
    from dataclasses import replace
    from threading import Event

    if not os.getenv("TS_TEST_DATABASE_URL"):
        pytest.skip("Requires private PostgreSQL")
    from tensorshift.services.jobs import submit
    from tensorshift.services.workspace import Workspace
    from tensorshift.storage import LedgerError

    entered = Event()
    release = Event()
    key = str(uuid4())

    class Blocking(Mock):
        def complete(self, request, timeout_ms):
            entered.set()
            assert release.wait(4)
            return super().complete(request, timeout_ms)

    adapter = Blocking("mock-b")
    config = Workspace.load()
    ledger = config.ledger()

    def send(text="test", options=config):
        return submit(
            options,
            ledger,
            (adapter,),
            key=key,
            payload={"messages": [{"role": "user", "content": text}]},
            task="chat",
            privacy="allowed",
            request_id="req_" + str(uuid4()),
        )

    try:
        with ThreadPoolExecutor() as pool:
            first = pool.submit(send)
            try:
                assert entered.wait(3)
                duplicate = send()
                assert not duplicate.owner and duplicate.status == "active"
                with pytest.raises(LedgerError) as err:
                    send("changed")
                assert err.value.code == "conflict"
            finally:
                release.set()
            served = first.result()
            assert served.content
            after = send(options=replace(config, default_tokens=512))
            assert served.request_id == duplicate.request_id == after.request_id
            assert not after.owner and after.status == "succeeded"
            assert adapter.calls == 1
    finally:
        ledger.close()
