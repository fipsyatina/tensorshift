"""Typed append-only links. The forecast writer cannot change a receipt."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from tensorshift.forecasting.estimator import Forecast, Signal, issue
from tensorshift.forecasting.score import reconcile
from tensorshift.storage import Ledger, LedgerError


@dataclass(frozen=True)
class Resource:
    snapshot_id: str
    execution: str
    placement: str
    observed_age_s: int
    queue: int
    memory_bytes: int | None
    energy_scope: str | None = None
    energy_source: str | None = None
    energy_j: float | None = None
    energy_coverage: float = 0


class History:
    def __init__(self, ledger: Ledger):
        self.ledger = ledger

    def append(self, f: Forecast) -> bool:
        if issue(f.features, f.issued_at, f.context, estimator=f.estimator) != f:
            raise LedgerError("conflict")
        with self.ledger.pool.connection() as db:
            added = db.execute(
                """
                INSERT INTO forecasts(forecast_id,target,issued_at,horizon_end,valid_until,estimator,payload)
                VALUES (%s,%s,to_timestamp(%s),to_timestamp(%s),to_timestamp(%s),%s,%s)
                ON CONFLICT(forecast_id) DO NOTHING RETURNING forecast_id
            """,
                (
                    f.forecast_id,
                    f.context.target,
                    f.issued_at,
                    f.horizon_end,
                    f.valid_until,
                    f.estimator,
                    Jsonb(asdict(f)),
                ),
            ).fetchone()
            if (
                not added
                and not db.execute(
                    "SELECT 1 FROM forecasts WHERE forecast_id=%s AND payload=%s",
                    (f.forecast_id, Jsonb(asdict(f))),
                ).fetchone()
            ):
                raise LedgerError("conflict")
            return bool(added)

    def link(
        self,
        f: Forecast,
        rid: str,
        aid: str,
        served: str,
        shadow: str | None,
        reason: str,
        resource: Resource,
    ) -> None:
        if not rid.startswith("req_") or not aid.startswith("att_"):
            raise LedgerError("invalid")
        with self.ledger.pool.connection() as db:
            result = db.execute(
                """
                INSERT INTO forecast_decisions(request_id,forecast_id,attempt_id,served,shadow,reason,resource)
                SELECT a.request_id,f.forecast_id,a.attempt_id,a.backend,%s,%s,%s
                FROM attempts a JOIN forecasts f ON f.forecast_id=%s
                WHERE a.request_id=%s AND a.attempt_id=%s AND a.backend=%s
                AND f.recorded_at<=a.reserved_at AND f.payload=%s
                RETURNING request_id
            """,
                (
                    shadow,
                    reason,
                    Jsonb(asdict(resource)),
                    f.forecast_id,
                    UUID(rid[4:]),
                    UUID(aid[4:]),
                    served,
                    Jsonb(asdict(f)),
                ),
            ).fetchone()
            if not result:
                raise LedgerError("invalid")

    def mature(
        self,
        f: Forecast,
        signals: Sequence[Signal],
        now: int,
        *,
        version: int = 1,
        intervened: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        outcome = reconcile(f, signals, now, version=version, intervened=intervened)
        if now < f.horizon_end or outcome["status"] == "pending":
            raise LedgerError("invalid")
        with self.ledger.pool.connection() as db:
            # Serialize corrections without granting UPDATE on immutable source rows.
            db.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 731))",
                (f.forecast_id,),
            )
            issued = db.execute(
                "SELECT 1 FROM forecasts WHERE forecast_id=%s AND payload=%s",
                (f.forecast_id, Jsonb(asdict(f))),
            ).fetchone()
            if not issued:
                raise LedgerError("conflict")
            previous = db.execute(
                "SELECT version, outcome FROM forecast_outcomes WHERE forecast_id=%s ORDER BY version DESC LIMIT 1",
                (f.forecast_id,),
            ).fetchone()
            if previous and version <= previous["version"]:
                if not db.execute(
                    "SELECT 1 FROM forecast_outcomes WHERE forecast_id=%s AND version=%s AND outcome=%s",
                    (f.forecast_id, version, Jsonb(outcome)),
                ).fetchone():
                    raise LedgerError("conflict")
                return outcome
            if version != (previous["version"] if previous else 0) + 1:
                raise LedgerError("conflict")
            db.execute(
                "INSERT INTO forecast_outcomes(forecast_id,target,version,outcome) VALUES(%s,%s,%s,%s)",
                (f.forecast_id, f.context.target, version, Jsonb(outcome)),
            )
        return outcome
