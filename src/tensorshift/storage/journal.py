"""Short, independent PostgreSQL transactions. Never retain a connection for I/O."""

import hmac
import json
import logging
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool, PoolTimeout

from tensorshift.billing.ledger import amount

type Row = dict[str, Any]
type DB = Connection[Row]


def _safe_driver_record(record: logging.LogRecord) -> bool:
    """Driver connection errors can embed unparsed connection strings."""
    record.msg = "Database driver diagnostic"
    record.args = ()
    record.exc_info = record.exc_text = record.stack_info = None
    return True


class LedgerError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class Claim:
    request_id: str
    status: str
    owner: bool


def _uuid(value: str, prefix: str = "req_") -> UUID:
    try:
        uid = UUID(value.removeprefix(prefix))
    except ValueError:
        raise LedgerError("not_found") from None
    if str(uid) != value.removeprefix(prefix) or not value.startswith(prefix):
        raise LedgerError("not_found")
    return uid


def _request(db: DB, rid: UUID) -> Row:
    row = db.execute(
        "SELECT *, deadline_at <= clock_timestamp() AS expired "
        "FROM requests WHERE request_id=%s FOR UPDATE",
        (rid,),
    ).fetchone()
    if not row:
        raise LedgerError("not_found")
    return row


def _attempt(db: DB, rid: UUID, aid: UUID) -> Row:
    row = db.execute(
        "SELECT * FROM attempts WHERE request_id=%s AND attempt_id=%s FOR UPDATE",
        (rid, aid),
    ).fetchone()
    if not row:
        raise LedgerError("not_found")
    return row


def _receipt(db: DB, row: Row, cost: int, source: str, reason: str) -> None:
    db.execute(
        "INSERT INTO settlements(attempt_id,cost_nusd,source,resolution) VALUES (%s,%s,%s,%s)",
        (row["attempt_id"], cost, source, reason),
    )
    db.execute(
        """UPDATE budgets SET held_nusd=held_nusd-%s, spent_nusd=spent_nusd+%s,
           blocked=blocked OR %s WHERE budget_day=%s""",
        (row["reserved_nusd"], cost, cost > row["reserved_nusd"], row["budget_day"]),
    )
    db.execute(
        """UPDATE attempts SET state='resolved',cost_nusd=%s,reason=COALESCE(reason,%s),
           completed_at=COALESCE(completed_at,clock_timestamp()) WHERE attempt_id=%s""",
        (cost, reason, row["attempt_id"]),
    )


def _abandon(db: DB, attempt: Row) -> None:
    """Both the request and attempt are locked. Make future dispatch impossible."""
    if attempt["state"] == "reserved":
        _receipt(db, attempt, 0, "no_send", "abandoned")
    elif attempt["state"] == "dispatching":
        db.execute(
            "UPDATE attempts SET state='unknown',reason='outcome_unknown' WHERE attempt_id=%s",
            (attempt["attempt_id"],),
        )


class Ledger:
    def __init__(
        self,
        dsn: str,
        secret: bytes,
        daily_cap_nusd: int | None,
        *,
        previous_secrets: tuple[bytes, ...] = (),
        max_size: int = 8,
    ):
        if not secret or not all(previous_secrets):
            raise LedgerError("invalid")
        self._secrets = (secret, *previous_secrets)
        self._cap = amount(daily_cap_nusd) if daily_cap_nusd is not None else None
        for name in ("psycopg", "psycopg.pool"):
            logging.getLogger(name).addFilter(_safe_driver_record)
        self.pool: ConnectionPool[DB] = ConnectionPool(
            dsn,
            min_size=0,
            open=True,
            max_size=max_size,
            timeout=3,
            reconnect_timeout=3,
            kwargs={
                "row_factory": dict_row,
                "connect_timeout": 2,
                "options": "-c timezone=UTC -c lock_timeout=1500 -c statement_timeout=3000",
            },
        )

    def close(self) -> None:
        self.pool.close()

    def ready(self) -> bool:
        try:
            with self.pool.connection() as db:
                row = db.execute("SELECT version_num FROM alembic_version").fetchone()
                return bool(row and row["version_num"] == "0004_dashboard")
        except (psycopg.Error, PoolTimeout):
            return False

    def claim(
        self,
        key: str,
        payload: Row,
        *,
        task: str = "extract_order",
        privacy: str = "local_only",
        strategy: str = "fixed",
        cap_nusd: int = 20_000_000,
        snapshot: Row | None = None,
        policy_version: str = "fixed-v1",
        price_version: str = "mock-v1",
        dataset_version: str | None = "orders-v1",
        validator_version: str | None = "exact-v1",
        request_id: str | None = None,
    ) -> Claim:
        if not key:
            raise LedgerError("invalid")
        rid = _uuid(request_id) if request_id else uuid4()
        body = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
        pairs = [
            (
                hmac.digest(secret, b"local/key/" + key.encode(), "sha256"),
                hmac.digest(secret, b"local/body/" + body, "sha256"),
            )
            for secret in self._secrets
        ]
        if task == "chat":
            dataset_version = validator_version = None

        def duplicate(row: Row, digest: bytes) -> Claim:
            if not hmac.compare_digest(row["payload_hmac"], digest):
                raise LedgerError("conflict")
            return Claim("req_" + str(row["request_id"]), row["status"], False)

        with self.pool.connection() as db:
            for old_key, old_digest in pairs[1:]:
                previous = db.execute(
                    "SELECT * FROM requests WHERE key_hmac=%s", (old_key,)
                ).fetchone()
                if previous:
                    return duplicate(previous, old_digest)
            key_digest, payload_digest = pairs[0]
            inserted = db.execute(
                """
                INSERT INTO requests(request_id,key_hmac,payload_hmac,task,privacy,strategy,
                 cap_nusd,snapshot,policy_version,price_version,dataset_version,validator_version,deadline_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now()+interval '10 seconds')
                ON CONFLICT(key_hmac) DO NOTHING RETURNING request_id
            """,
                (
                    rid,
                    key_digest,
                    payload_digest,
                    task,
                    privacy,
                    strategy,
                    amount(cap_nusd),
                    Jsonb(snapshot or {}),
                    policy_version,
                    price_version,
                    dataset_version,
                    validator_version,
                ),
            ).fetchone()
            if inserted:
                return Claim("req_" + str(rid), "active", True)
            # A fresh statement sees the competing commit at READ COMMITTED.
            existing = db.execute(
                "SELECT * FROM requests WHERE key_hmac=%s", (key_digest,)
            ).fetchone()
            if existing is None:
                raise LedgerError("conflict")
            return duplicate(existing, payload_digest)

    def reserve(
        self,
        request_id: str,
        backend: str,
        model_revision: str | None,
        amount_nusd: int | None,
        *,
        reason: str = "selected",
        external: bool = False,
        snapshot: Row | None = None,
    ) -> str:
        try:
            reserved = amount(amount_nusd)
        except ValueError:
            raise LedgerError("budget") from None
        if self._cap is None:
            raise LedgerError("budget")
        rid, aid = _uuid(request_id), uuid4()
        with self.pool.connection() as db:
            req = _request(db, rid)
            if req["status"] != "active" or (
                external and req["privacy"] == "local_only"
            ):
                raise LedgerError("ineligible")
            if req["expired"]:
                raise LedgerError("deadline")
            rows = db.execute(
                "SELECT * FROM attempts WHERE request_id=%s ORDER BY ordinal FOR UPDATE",
                (rid,),
            ).fetchall()
            if len(rows) >= 2 or any(
                row["state"] != "resolved"
                or row["delivered"]
                or row["backend"] == backend
                or row["reason"] not in ("schema", "pre_dispatch")
                for row in rows
            ):
                raise LedgerError("ineligible")
            if sum(row["cost_nusd"] for row in rows) + reserved > req["cap_nusd"]:
                raise LedgerError("budget")
            db.execute(
                """INSERT INTO budgets(budget_day,cap_nusd) VALUES (current_date,%s)
                   ON CONFLICT(budget_day) DO NOTHING""",
                (self._cap,),
            )
            held = db.execute(
                """
                UPDATE budgets SET held_nusd=held_nusd+%s
                WHERE budget_day=current_date AND NOT blocked AND
                spent_nusd::numeric+held_nusd+%s<=least(cap_nusd,%s)
                RETURNING budget_day
            """,
                (reserved, reserved, self._cap),
            ).fetchone()
            if not held:
                raise LedgerError("budget")
            db.execute(
                """
                INSERT INTO attempts(attempt_id,request_id,ordinal,backend,model_revision,
                   external,selection_reason,snapshot,state,budget_day,reserved_nusd)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'reserved',%s,%s)
            """,
                (
                    aid,
                    rid,
                    len(rows) + 1,
                    backend,
                    model_revision,
                    external,
                    reason,
                    Jsonb(snapshot or {}),
                    held["budget_day"],
                    reserved,
                ),
            )
        return "att_" + str(aid)

    def dispatch(self, request_id: str, attempt_id: str) -> bool:
        rid, aid = _uuid(request_id), _uuid(attempt_id, "att_")
        with self.pool.connection() as db:
            req = _request(db, rid)
            row = _attempt(db, rid, aid)
            if row["state"] != "reserved":
                return False
            budget = db.execute(
                "SELECT blocked FROM budgets WHERE budget_day=%s FOR UPDATE",
                (row["budget_day"],),
            ).fetchone()
            if (
                not budget
                or budget["blocked"]
                or req["status"] != "active"
                or (row["external"] and req["privacy"] == "local_only")
            ):
                _abandon(db, row)
                return False
            result = db.execute(
                """
                UPDATE attempts SET state='dispatching',dispatched_at=clock_timestamp()
                WHERE attempt_id=%s AND state='reserved' AND clock_timestamp()<%s
                RETURNING attempt_id
            """,
                (aid, req["deadline_at"]),
            ).fetchone()
            if not result:
                _abandon(db, row)
            return result is not None

    def settle(
        self,
        request_id: str,
        attempt_id: str,
        cost_nusd: int | None,
        *,
        reason: str,
        elapsed_ms: int,
        schema_ok: bool | None,
        delivered: bool = False,
        usage: Row | None = None,
        source: str = "synthetic",
        ttft_ms: int | None = None,
    ) -> bool:
        rid, aid = _uuid(request_id), _uuid(attempt_id, "att_")
        usage = usage or {}
        with self.pool.connection() as db:
            req = _request(db, rid)
            row = _attempt(db, rid, aid)
            if row["state"] == "resolved":
                receipt = db.execute(
                    "SELECT * FROM settlements WHERE attempt_id=%s", (aid,)
                ).fetchone()
                if (
                    receipt
                    and receipt["cost_nusd"] == cost_nusd
                    and receipt["source"] == source
                    and receipt["resolution"] == reason
                ):
                    return False
                raise LedgerError("conflict")
            if row["state"] == "reserved":
                raise LedgerError("ineligible")
            if row["state"] == "unknown":
                if cost_nusd is None:
                    return False
                # Reconciliation resolves only the bill, never a new delivery or retry.
                _receipt(db, row, amount(cost_nusd), source, reason)
                return True
            if req["status"] != "active" or (
                delivered
                and (
                    reason != "succeeded"
                    or (req["task"] == "extract_order" and schema_ok is not True)
                )
            ):
                raise LedgerError("ineligible")
            if (reason == "pre_dispatch" and cost_nusd != 0) or (
                reason == "schema" and schema_ok is not False
            ):
                raise LedgerError("invalid")
            if cost_nusd is not None:
                _receipt(db, row, amount(cost_nusd), source, reason)
            db.execute(
                """
                UPDATE attempts SET state=%s,reason=%s,schema_ok=%s,usage_source=%s,
                    prompt_tokens=%s,completion_tokens=%s,elapsed_ms=%s,ttft_ms=%s,
                    delivered=%s,output_at=CASE WHEN %s THEN clock_timestamp() END,
                    completed_at=clock_timestamp() WHERE attempt_id=%s
            """,
                (
                    "unknown" if cost_nusd is None else "resolved",
                    reason,
                    schema_ok,
                    source,
                    usage.get("prompt_tokens"),
                    usage.get("completion_tokens"),
                    elapsed_ms,
                    ttft_ms,
                    delivered,
                    delivered,
                    aid,
                ),
            )
            if delivered or cost_nusd is None:
                db.execute(
                    """
                    UPDATE requests SET status=%s,finished_at=clock_timestamp(),
                        elapsed_ms=(extract(epoch FROM clock_timestamp()-created_at)*1000)::int
                    WHERE request_id=%s
                """,
                    (reason, rid),
                )
            return True

    def finish(
        self,
        request_id: str,
        status: str,
        *,
        snapshot: Row | None = None,
        elapsed_ms: int | None = None,
    ) -> None:
        rid = _uuid(request_id)
        with self.pool.connection() as db:
            req = _request(db, rid)
            if req["status"] not in ("active", status) or status == "active":
                raise LedgerError("conflict")
            if req["status"] == "active":
                if status == "succeeded":
                    raise LedgerError("ineligible")
                for row in db.execute(
                    "SELECT * FROM attempts WHERE request_id=%s ORDER BY ordinal FOR UPDATE",
                    (rid,),
                ).fetchall():
                    _abandon(db, row)
            db.execute(
                """
                UPDATE requests SET status=%s,finished_at=COALESCE(finished_at,clock_timestamp()),
                   result=COALESCE(result,%s),elapsed_ms=COALESCE(%s,elapsed_ms,
                   (extract(epoch FROM clock_timestamp()-created_at)*1000)::int)
                WHERE request_id=%s AND result IS NULL
            """,
                (status, Jsonb(snapshot or {}), elapsed_ms, rid),
            )

    def verify(
        self,
        request_id: str,
        attempt_id: str,
        dataset_version: str,
        validator_version: str,
        verdict: str,
    ) -> bool:
        rid, aid = _uuid(request_id), _uuid(attempt_id, "att_")
        if verdict not in ("pass", "fail"):
            raise LedgerError("invalid")
        with self.pool.connection() as db:
            req = _request(db, rid)
            if (
                req["status"] != "succeeded"
                or req["dataset_version"] != dataset_version
                or req["validator_version"] != validator_version
                or not db.execute(
                    "SELECT 1 FROM attempts WHERE request_id=%s AND attempt_id=%s AND delivered",
                    (rid, aid),
                ).fetchone()
            ):
                raise LedgerError("conflict")
            if req["outcome"] == verdict:
                return False
            if req["outcome"] is not None:
                raise LedgerError("conflict")
            db.execute(
                "UPDATE requests SET outcome=%s WHERE request_id=%s", (verdict, rid)
            )
            return True

    def explain(self, request_id: str) -> Row:
        rid = _uuid(request_id)
        with self.pool.connection() as db:
            row = db.execute(
                """
                SELECT to_jsonb(r)-'key_hmac'-'payload_hmac' AS metadata,
                    (SELECT jsonb_agg(jsonb_build_object(
                        'forecast', f.payload,
                        'decision',jsonb_build_object('served',d.served,'shadow',d.shadow,
                            'reason',d.reason,'resource',d.resource,
                            'attempt_id','att_'||d.attempt_id::text),
                        'observation',(SELECT outcome FROM forecast_outcomes o
                            WHERE o.forecast_id=f.forecast_id ORDER BY version DESC LIMIT 1))
                        ORDER BY f.issued_at, f.forecast_id)
                     FROM forecast_decisions d JOIN forecasts f USING(forecast_id)
                     WHERE d.request_id=r.request_id) AS forecasts,
                    (SELECT jsonb_agg((to_jsonb(a)-'request_id') || jsonb_build_object(
                        'receipt',to_jsonb(s)-'attempt_id') ORDER BY a.ordinal)
                     FROM attempts a LEFT JOIN settlements s USING(attempt_id)
                     WHERE a.request_id=r.request_id) AS attempts
                FROM requests r WHERE r.request_id=%s
            """,
                (rid,),
            ).fetchone()
        if not row:
            raise LedgerError("not_found")
        req: Row = row["metadata"]
        req["request_id"] = request_id
        req["attempts"] = row["attempts"] or []
        req["forecasts"] = row["forecasts"] or []
        known = held = 0
        complete = True
        for attempt in req["attempts"]:
            attempt["attempt_id"] = "att_" + attempt["attempt_id"]
            attempt["usage"] = {
                key: attempt[key]
                for key in ("prompt_tokens", "completion_tokens", "usage_source")
            }
            if attempt["cost_nusd"] is None:
                complete = False
                held += attempt["reserved_nusd"]
            else:
                known += attempt["cost_nusd"]
        req.update(
            held_nusd=held, known_nusd=known, cost_nusd=known if complete else None
        )
        return req

    def recover(self) -> int:
        """Expire only unfinished jobs past their deadline. Never send on restart."""
        count = 0
        while True:
            with self.pool.connection() as db:
                row = db.execute("""
                    SELECT request_id FROM requests WHERE finished_at IS NULL
                    AND deadline_at<=now() ORDER BY deadline_at
                    LIMIT 1 FOR UPDATE SKIP LOCKED
                """).fetchone()
                if not row:
                    return count
                rid = row["request_id"]
                attempts = db.execute(
                    "SELECT * FROM attempts WHERE request_id=%s ORDER BY ordinal FOR UPDATE",
                    (rid,),
                ).fetchall()
                status = "deadline"
                for attempt in attempts:
                    if attempt["state"] in ("unknown", "dispatching"):
                        status = "outcome_unknown"
                    _abandon(db, attempt)
                db.execute(
                    """
                    UPDATE requests SET status=%s,finished_at=clock_timestamp(),
                    elapsed_ms=(extract(epoch FROM clock_timestamp()-created_at)*1000)::int
                    WHERE request_id=%s
                """,
                    (status, rid),
                )
                count += 1

    def reconcile(self) -> Row:
        """Compare every UTC day to its receipts and outstanding reservations."""
        with self.pool.connection() as db:
            days = db.execute("""
                SELECT b.budget_day::text,b.cap_nusd,b.held_nusd,b.spent_nusd,b.blocked,
                 COALESCE(sum(s.cost_nusd),0)::bigint AS receipts_nusd,
                 COALESCE(sum(a.reserved_nusd) FILTER(WHERE s.attempt_id IS NULL),0)::bigint AS open_nusd,
                 count(*) FILTER(WHERE a.cost_nusd IS DISTINCT FROM s.cost_nusd) AS mismatches,
                 count(*) FILTER(WHERE a.state='unknown') AS unknown,
                 extract(epoch FROM now()-min(a.reserved_at) FILTER(WHERE s.attempt_id IS NULL))::int AS oldest_open_s
                FROM budgets b LEFT JOIN attempts a USING(budget_day)
                LEFT JOIN settlements s ON s.attempt_id=a.attempt_id
                GROUP BY b.budget_day ORDER BY b.budget_day
            """).fetchall()
        return {
            "days": days,
            "balanced": all(
                d["spent_nusd"] == d["receipts_nusd"]
                and d["held_nusd"] == d["open_nusd"]
                and not d["mismatches"]
                for d in days
            ),
        }
