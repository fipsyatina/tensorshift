"""Conservative workspace leases. No provider I/O or accounting side effects."""

import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from tensorshift.storage import Ledger
from tensorshift.storage.journal import DB

from .profiles import Reading, Target, guard


@dataclass(frozen=True)
class Limits:
    privacy: str
    budget_nusd: int
    remaining_ms: float
    allow_external: bool = False
    context_units: int = 128
    energy_cap_j: float | None = None
    max_age_s: float = 15
    quality_floor: float = 0.90
    task: str = "extract_order"


@dataclass(frozen=True)
class Lease:
    lease_id: UUID
    job_id: UUID
    target: Target


class Denied(ValueError):
    """Stable exclusion reason with no raw sensor data."""


def _lock(db: DB) -> None:
    # A single transaction-scoped lock serializes even disjoint device IDs
    # sharing a physical memory pool. The workspace has one admission domain.
    db.execute("SELECT pg_advisory_xact_lock(876745, 1)")


def _check(
    db: DB, lease: Lease, sample: Reading, limits: Limits, clock: Callable[[], float]
) -> None:
    target = lease.target
    prior = db.execute(
        """
        SELECT * FROM hardware_leases WHERE job_id=%s AND lease_id<>%s
    """,
        (lease.job_id, lease.lease_id),
    ).fetchall()
    if len(prior) >= 2 or any(
        row["target_id"] == target.target_id or row["state"] != "released"
        for row in prior
    ):
        raise Denied("active_or_repeated")
    energy = limits.energy_cap_j
    if energy is not None and prior:
        # Keep the prior upper bound, even after its capacity has been released.
        bound = prior[0]["energy_bound_j"]
        if bound is None:
            raise Denied("energy_unknown")
        energy = float(Decimal(str(energy)) - Decimal(str(bound)))
    pending = 0
    outstanding: Counter[str] = Counter()
    for row in db.execute(
        """
        SELECT lease_id,target_id,pool_bytes FROM hardware_leases
        WHERE state<>'released' AND lease_id<>%s
    """,
        (lease.lease_id,),
    ).fetchall():
        if str(row["lease_id"]) not in sample.reflected:
            outstanding.update(row["pool_bytes"])
            pending += int(row["target_id"] == target.target_id)
    memory = tuple(
        (pool, max(0, free - outstanding[pool]) if free is not None else None)
        for pool, free in sample.memory
    )
    active, queue, wait = sample.active, sample.queue, sample.wait_ms
    if active is not None and queue is not None and pending:
        busy = active + pending
        active = min(target.max_active, busy)
        queue += max(0, busy - target.max_active)
        if wait is not None and sample.service_ms is not None:
            wait += pending * sample.service_ms
    current = replace(sample, memory=memory, active=active, queue=queue, wait_ms=wait)
    reason = guard(
        target,
        current,
        now=clock(),
        privacy=limits.privacy,
        budget_nusd=limits.budget_nusd,
        remaining_ms=limits.remaining_ms,
        allow_external=limits.allow_external,
        context_units=limits.context_units,
        energy_cap_j=energy,
        max_age_s=limits.max_age_s,
        quality_floor=limits.quality_floor,
        task=limits.task,
    )
    if reason is not None:
        raise Denied(reason)


class Capacity:
    """One bounded pool for the journal and an independent durable capacity guard."""

    def __init__(self, ledger: Ledger, clock: Callable[[], float] = time.time):
        self._pool = ledger.pool
        self._clock = clock

    def reserve(
        self, job_id: UUID, target: Target, reading: Reading, limits: Limits
    ) -> Lease:
        lease = Lease(uuid4(), job_id, target)
        with self._pool.connection() as db:
            _lock(db)
            _check(db, lease, reading, limits, self._clock)
            db.execute(
                """
                INSERT INTO hardware_leases(lease_id,job_id,target_id,pool_bytes,energy_bound_j,state)
                VALUES (%s,%s,%s,%s,%s,'reserved')
            """,
                (
                    lease.lease_id,
                    job_id,
                    target.target_id,
                    Jsonb(dict(target.requirements)),
                    target.energy_bound_j,
                ),
            )
        return lease

    def dispatch(self, lease: Lease, reading: Reading, limits: Limits) -> bool:
        with self._pool.connection() as db:
            _lock(db)
            row = db.execute(
                "SELECT * FROM hardware_leases WHERE lease_id=%s FOR UPDATE",
                (lease.lease_id,),
            ).fetchone()
            if (
                not row
                or row["state"] != "reserved"
                or row["job_id"] != lease.job_id
                or row["target_id"] != lease.target.target_id
                or row["pool_bytes"] != dict(lease.target.requirements)
                or row["energy_bound_j"] != lease.target.energy_bound_j
            ):
                return False
            try:
                _check(db, lease, reading, limits, self._clock)
            except Denied:
                state = "released"
            else:
                state = "running"
            db.execute(
                "UPDATE hardware_leases SET state=%s WHERE lease_id=%s",
                (state, lease.lease_id),
            )
        return state == "running"

    def recover(self, lease_id: UUID) -> None:
        """For an abandoned owner. Keep possibly running work until confirmed idle."""
        with self._pool.connection() as db:
            _lock(db)
            db.execute(
                """
                UPDATE hardware_leases SET state=CASE WHEN state='reserved'
                THEN 'released' ELSE 'uncertain' END
                WHERE lease_id=%s AND state IN ('reserved','running')
            """,
                (lease_id,),
            )

    def confirm_stopped(self, lease_id: UUID) -> None:
        """Only after positive completion or independent stop confirmation."""
        with self._pool.connection() as db:
            _lock(db)
            db.execute(
                """
                UPDATE hardware_leases SET state='released'
                WHERE lease_id=%s AND state IN ('running','uncertain')
            """,
                (lease_id,),
            )
