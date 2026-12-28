import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from psycopg.conninfo import make_conninfo

from tensorshift.billing.ledger import MAX_NUSD, amount, quote
from tensorshift.storage import Ledger, LedgerError

UNIT = 10_000_000


@pytest.fixture
def journal():
    """Never clear another test's state or the persistent workspace."""
    if not os.getenv("TS_TEST_DATABASE_URL") or not os.getenv("TS_ADMIN_URL"):
        pytest.skip("Needs isolated PostgreSQL via scripts/postgres.py run")
    database = "test_" + uuid4().hex
    name = sql.Identifier(database)
    dsn = make_conninfo(os.environ["TS_TEST_DATABASE_URL"], dbname=database)
    owner = make_conninfo(os.environ["TS_MIGRATION_URL"], dbname=database)
    clients = []

    def create(cap=100_000_000, secret=b"test", **kwargs):
        client = Ledger(dsn, secret, cap, **kwargs)
        clients.append(client)
        return client

    with psycopg.connect(os.environ["TS_ADMIN_URL"], autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {} OWNER ts_owner").format(name))
        try:
            cfg = Config("alembic.ini")
            cfg.attributes["dsn"] = owner
            command.upgrade(cfg, "head")
            with psycopg.connect(owner, autocommit=True) as control:
                yield create, control
        finally:
            for client in clients:
                client.close()
            db.execute(sql.SQL("DROP DATABASE {}").format(name))


def race(fn):
    barrier = Barrier(2, timeout=4)

    def contender(n):
        barrier.wait()
        try:
            return fn(n)
        except LedgerError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(contender, range(2), timeout=10))


def test_budget_race(journal):
    create, _ = journal
    clients = [create(UNIT), create(UNIT)]
    assert all(c.ready() for c in clients)
    requests = [c.claim(str(i), {}).request_id for i, c in enumerate(clients)]
    attempts = race(lambda i: clients[i].reserve(requests[i], "mock-b", "v1", UNIT))
    assert attempts.count("budget") == 1
    winner = 1 - attempts.index("budget")
    rid, aid = requests[winner], attempts[winner]
    assert clients[0].reconcile()["days"][0]["held_nusd"] == UNIT
    assert sorted(race(lambda i: clients[i].dispatch(rid, aid))) == [False, True]
    paid = dict(reason="succeeded", elapsed_ms=10, schema_ok=True, delivered=True)
    assert sorted(race(lambda i: clients[i].settle(rid, aid, UNIT, **paid))) == [
        False,
        True,
    ]
    assert not clients[1].settle(rid, aid, UNIT, **paid)
    with pytest.raises(LedgerError, match="conflict"):
        clients[1].settle(rid, aid, 0, **paid)
    report = clients[0].reconcile()
    assert report["balanced"]
    day = report["days"][0]
    assert (day["spent_nusd"], day["held_nusd"], day["receipts_nusd"]) == (
        UNIT,
        0,
        UNIT,
    )
    with clients[0].pool.connection() as db:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute("UPDATE settlements SET cost_nusd=0")


def test_key_race_rotation_duplicate_label(journal):
    create, _ = journal
    clients = [create(), create()]
    claimed = race(lambda i: clients[i].claim("same", {"text": "private"}))
    assert sum(c.owner for c in claimed) == 1
    assert claimed[0].request_id == claimed[1].request_id
    clash = race(lambda i: clients[i].claim("other", {"text": i}))
    assert clash.count("conflict") == 1
    rid = claimed[0].request_id
    aid = clients[0].reserve(rid, "mock-b", "v1", UNIT)
    assert clients[0].dispatch(rid, aid)
    clients[0].settle(
        rid,
        aid,
        UNIT,
        reason="succeeded",
        elapsed_ms=42,
        schema_ok=True,
        delivered=True,
    )
    # A committed receipt followed by a lost acknowledgement must survive a cold pool.
    clients[0].close()
    clients[0] = create(secret=b"new", previous_secrets=(b"test",))
    repeated = clients[0].claim("same", {"text": "private"}, policy_version="new")
    assert (
        not repeated.owner
        and repeated.request_id == rid
        and repeated.status == "succeeded"
    )
    verdicts = race(
        lambda i: clients[i].verify(rid, aid, "orders-v1", "exact-v1", "pass")
    )
    assert sorted(verdicts) == [False, True]
    with pytest.raises(LedgerError, match="conflict"):
        clients[0].verify(rid, aid, "orders-v1", "exact-v1", "fail")
    assert "private" not in str(clients[0].explain(rid))
    assert clients[0].reconcile()["days"][0]["spent_nusd"] == UNIT


@pytest.mark.parametrize("sent", [False, True])
def test_interrupt_and_recover(journal, sent):
    create, admin = journal
    first = create()
    rid = first.claim("work", {}).request_id
    aid = first.reserve(rid, "mock-b", "v1", UNIT)
    if sent:
        assert first.dispatch(rid, aid)
    first.close()
    second = create()
    assert second.recover() == 0
    admin.execute("UPDATE requests SET deadline_at=now()-interval '1 second'")
    assert second.recover() == 1 and second.recover() == 0
    assert not second.dispatch(rid, aid)
    assert not second.claim("work", {}).owner
    report = second.reconcile()
    assert report["balanced"]
    assert report["days"][0]["held_nusd"] == (UNIT if sent else 0)
    assert report["days"][0]["unknown"] == int(sent)
    record = second.explain(rid)
    assert record["cost_nusd"] == (None if sent else 0)
    if sent:
        paid = dict(reason="confirmed", source="invoice", schema_ok=None, elapsed_ms=1)
        assert second.settle(rid, aid, UNIT, **paid)
        assert not second.settle(rid, aid, UNIT, **paid)
        assert second.explain(rid)["status"] == "outcome_unknown"
        assert second.reconcile()["days"][0]["held_nusd"] == 0


def test_pin_original_day(journal):
    create, admin = journal
    ledger = create()
    rid = ledger.claim("x", {}).request_id
    aid = ledger.reserve(rid, "mock-b", "v1", UNIT)
    assert ledger.dispatch(rid, aid)
    # Move the synthetic hold to yesterday to model crossing UTC midnight.
    with admin.transaction():
        admin.execute(
            "INSERT INTO budgets(budget_day,cap_nusd,held_nusd) SELECT budget_day-1,cap_nusd,held_nusd FROM budgets"
        )
        admin.execute("UPDATE attempts SET budget_day=budget_day-1")
        admin.execute("UPDATE budgets SET held_nusd=0 WHERE budget_day=current_date")
    ledger.settle(rid, aid, UNIT, reason="schema", elapsed_ms=10, schema_ok=False)
    report = ledger.reconcile()
    assert report["balanced"]
    assert [day["spent_nusd"] for day in report["days"]] == [UNIT, 0]


def test_atomic_limits_overcharge_and_rollback(journal):
    create, admin = journal
    ledger = create()
    rid = ledger.claim("first", {}, cap_nusd=12_000_000).request_id
    with pytest.raises(LedgerError, match="budget"):
        create(None).reserve(rid, "mock-a", "v1", 1)
    with pytest.raises(LedgerError, match="budget"):
        ledger.reserve(rid, "mock-a", "v1", None)
    with pytest.raises(LedgerError, match="ineligible"):
        ledger.reserve(rid, "remote", "v1", 0, external=True)
    with pytest.raises(psycopg.errors.StringDataRightTruncation):
        ledger.reserve(rid, "x" * 101, "v1", UNIT)
    assert not ledger.reconcile()["days"]
    aid = ledger.reserve(rid, "mock-a", "v1", 3_000_000)
    assert ledger.dispatch(rid, aid)
    ledger.settle(rid, aid, 3_000_000, reason="schema", schema_ok=False, elapsed_ms=42)
    with pytest.raises(LedgerError, match="budget"):
        ledger.reserve(rid, "mock-b", "v1", UNIT)
    later = ledger.claim("second", {}).request_id
    other = ledger.reserve(later, "mock-b", "v1", UNIT)
    assert ledger.dispatch(later, other)
    # Force a constraint failure after receipt insertion and budget mutation.
    with pytest.raises(psycopg.errors.CheckViolation):
        ledger.settle(
            later, other, UNIT + 1, reason="error", schema_ok=None, elapsed_ms=-1
        )
    assert ledger.reconcile()["days"][0]["held_nusd"] == UNIT
    assert admin.execute("SELECT COUNT(*) FROM settlements").fetchone() == (1,)
    ledger.settle(later, other, UNIT + 1, reason="error", schema_ok=None, elapsed_ms=3)
    report = ledger.reconcile()
    assert report["balanced"] and report["days"][0]["blocked"]
    assert report["days"][0]["spent_nusd"] == 13_000_001
    with pytest.raises(LedgerError, match="budget"):
        ledger.reserve(rid, "mock-b", "v1", 1)


def test_exact_quote():
    assert quote(Decimal(".003"), 1) == 3_000_000
    assert quote(Decimal(".0000000001"), 3) == 1
    assert quote(Decimal(".00300000000000000000000000000001"), 1) == 3_000_001
    assert quote(Decimal(0), 2) == 0
    for bad in (
        None,
        Decimal(-1),
        Decimal("Infinity"),
        Decimal("NaN"),
        Decimal(MAX_NUSD),
    ):
        with pytest.raises(ValueError):
            quote(bad, 1)
    for invalid in (None, True, 1.0, -1, MAX_NUSD + 1):
        with pytest.raises(ValueError):
            amount(invalid)


def test_database_log_canary(caplog):
    from psycopg_pool import PoolTimeout

    poison = "DO_NOT_LOG_DSN"
    client = Ledger(f"{poison}=invalid", b"test", UNIT)
    try:
        with pytest.raises(PoolTimeout):
            with client.pool.connection(timeout=0.25):
                pytest.fail("Invalid connection accepted")
    finally:
        client.close()
    assert any(item.name == "psycopg.pool" for item in caplog.records)
    assert poison not in caplog.text


def test_dashboard_classifies_late_invoice_by_settlement(journal):
    create, admin = journal
    ledger = create()
    rid = ledger.claim("late-dashboard", {}).request_id
    aid = ledger.reserve(rid, "mock-b", "v1", UNIT)
    assert ledger.dispatch(rid, aid)
    ledger.settle(
        rid,
        aid,
        None,
        reason="outcome_unknown",
        source="unknown",
        elapsed_ms=1,
        schema_ok=None,
    )
    ledger.settle(
        rid,
        aid,
        250,
        reason="reconciled",
        source="invoice",
        elapsed_ms=1,
        schema_ok=None,
    )
    assert admin.execute(
        "SELECT mock_nusd, billed_nusd,held_nusd,unknowns FROM ops_jobs"
    ).fetchone() == (0, 250, 0, 0)
    assert admin.execute("SELECT usage_source FROM ops_routes").fetchone() == (
        "invoice",
    )
