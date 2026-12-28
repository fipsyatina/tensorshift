"""Cross-process lease semantics via separate PostgreSQL pools and a controlled clock."""

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import uuid4

import pytest

from tensorshift.hardware import Reading, Target
from tensorshift.hardware.leases import Capacity, Denied, Limits
from tensorshift.storage import Ledger

pytestmark = pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Requires isolated PostgreSQL"
)

LIMITS = Limits("local_only", 1_000_000, 10_000)


def records(pool, name="apple"):
    return (
        Target(
            name + pool,
            name if name == "cpu" else "apple_silicon",
            "host",
            "mock-v1",
            500_000,
            quality=0.95,
            energy_scope="host",
            energy_bound_j=10,
            requirements=((pool, 100),),
        ),
        Reading(name + pool, 0, 1, 0, 0, 0, 100, memory=((pool, 100),)),
    )


@pytest.fixture
def actors():
    clients = []

    def create(now=2):
        ledger = Ledger(os.environ["TS_TEST_DATABASE_URL"], b"fixture", 10_000_000)
        clients.append(ledger)
        return Capacity(ledger, lambda: now)

    yield create
    for ledger in clients:
        ledger.close()


def test_last_shared_capacity_and_recovery(actors):
    pool = uuid4().hex
    clients = [actors(), actors()]
    targets = [records(pool), records(pool, "cpu")]
    barrier = Barrier(2, timeout=5)

    def contender(n):
        barrier.wait()
        try:
            return clients[n].reserve(uuid4(), *targets[n], LIMITS)
        except Denied as exc:
            assert str(exc) == "memory"
            return None

    with ThreadPoolExecutor(max_workers=2) as workers:
        leases = list(workers.map(contender, range(2), timeout=10))
    assert leases.count(None) == 1
    winner = 1 - leases.index(None)
    lease = leases[winner]
    target, reading = targets[winner]
    assert clients[winner].dispatch(lease, reading, LIMITS)
    assert not clients[1 - winner].dispatch(lease, reading, LIMITS)
    restarted = actors()
    restarted.recover(lease.lease_id)
    with pytest.raises(Denied, match="memory"):
        restarted.reserve(uuid4(), target, reading, LIMITS)
    restarted.confirm_stopped(lease.lease_id)
    new = restarted.reserve(uuid4(), target, reading, LIMITS)
    restarted.recover(new.lease_id)
    assert not restarted.dispatch(new, reading, LIMITS)


def test_reflected_lease_and_dispatch_recheck(actors):
    pool = uuid4().hex
    first, second, stale = actors(), actors(), actors(17)
    target, sample = records(pool)
    a = first.reserve(uuid4(), target, sample, LIMITS)
    assert first.dispatch(a, sample, LIMITS)
    with pytest.raises(Denied, match="memory"):
        second.reserve(uuid4(), target, sample, LIMITS)
    # A new sample already includes A. Its 100 bytes are still free.
    fresh = replace(sample, active=1, reflected=(str(a.lease_id),))
    b = second.reserve(uuid4(), target, fresh, LIMITS)
    assert not stale.dispatch(b, fresh, LIMITS)
    assert not second.dispatch(b, fresh, LIMITS)
    c = second.reserve(uuid4(), target, fresh, LIMITS)
    assert not second.dispatch(c, replace(fresh, memory=((pool, 99),)), LIMITS)
    first.confirm_stopped(a.lease_id)


def test_attempt_energy_remains_reserved(actors):
    pool = uuid4().hex
    job = uuid4()
    target, sample = records(pool)
    first, second = actors(), actors()
    cap = replace(LIMITS, energy_cap_j=19)
    lease = first.reserve(job, target, sample, cap)
    assert first.dispatch(lease, sample, cap)
    first.confirm_stopped(lease.lease_id)
    with pytest.raises(Denied, match="energy"):
        second.reserve(job, *records(pool, "cpu"), cap)
