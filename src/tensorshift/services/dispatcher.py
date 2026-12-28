"""Single owner of admission, calls, checks and durable settlement."""

from __future__ import annotations

import time
from contextlib import nullcontext
from dataclasses import asdict, replace
from threading import Event
from typing import TYPE_CHECKING
from uuid import uuid4

from tensorshift.domain import (
    Adapter,
    Attempt,
    Decision,
    Outcome,
    Reply,
    Request,
    Usage,
)
from tensorshift.evaluation import parse_order
from tensorshift.routing.filters import choose, input_units

if TYPE_CHECKING:
    from tensorshift.storage import Ledger
    from tensorshift.telemetry import Trace


def checked_reply(reply: Reply) -> Reply:
    """Only locally checked, complete buffered text can produce a schema failure."""
    usage = reply.usage
    if usage.source not in {
        "synthetic",
        "no_send",
        "local_estimate",
        "provider_usage",
        "invoice",
        "unknown",
    }:
        usage = replace(usage, source="unknown")
    if usage.cost_nusd is not None and (
        type(usage.cost_nusd) is not int or not 0 <= usage.cost_nusd < 2**63
    ):
        usage = Usage(None, "unknown")
    error = reply.error
    if error not in {
        None,
        "pre_dispatch",
        "deadline",
        "outcome_unknown",
        "cancelled",
        "partial_output",
    } or (
        error == "pre_dispatch" and (usage.cost_nusd != 0 or reply.content is not None)
    ):
        error = "outcome_unknown"
    return replace(reply, usage=usage, error=error)


def dispatch(
    request: Request,
    adapters: tuple[Adapter, ...],
    *,
    baseline: str = "mock-b",
    ledger: Ledger | None = None,
    policy: str = "fixed",
    ranked: tuple[str, ...] = (),
    fallback: bool = True,
    allow_external: bool = False,
    started: float | None = None,
    trace: Trace | None = None,
    cancelled: Event | None = None,
) -> Outcome:
    """The durable caller has already won the idempotency claim."""
    start = time.monotonic() if started is None else started
    rid = request.request_id
    attempts: list[Attempt] = []
    decisions: list[Decision] = []

    def elapsed() -> int:
        clock = sum(a.reply.elapsed_ms for a in attempts)
        return max(clock, int((time.monotonic() - start) * 1000)) if ledger else clock

    def finish(status: str) -> Outcome:
        snapshot = {"decisions": [asdict(d) for d in decisions]}
        if ledger:
            ledger.finish(rid, status, snapshot=snapshot, elapsed_ms=elapsed())
        return Outcome(rid, status, tuple(decisions), tuple(attempts), elapsed())

    while len(attempts) < 2:
        if cancelled and cancelled.is_set():
            return finish("cancelled")
        with trace.stage("selection") if trace else nullcontext():
            candidates = tuple(
                replace(a.capabilities(), price_nusd=a.quote(request)) for a in adapters
            )
            catalog = {c.backend: a for c, a in zip(candidates, adapters, strict=True)}
            decision = choose(
                candidates,
                task=request.task,
                privacy=request.privacy,
                input_units=input_units(request),
                max_tokens=request.max_tokens,
                remaining_ms=10000 - elapsed(),
                budget=request.cap_nusd
                - sum(a.reply.usage.cost_nusd or 0 for a in attempts),
                policy=policy,
                baseline=baseline,
                ranked=ranked,
                attempted=tuple(a.candidate.backend for a in attempts),
                allow_external=allow_external,
            )
            decisions.append(decision)
        if decision.backend is None:
            if attempts and decision.reason == "no_route":
                return finish(attempts[-1].reason)
            return finish(decision.reason)
        adapter = catalog[decision.backend]
        candidate = next(c for c in candidates if c.backend == decision.backend)
        assert candidate.price_nusd is not None
        with trace.stage("reservation", candidate.backend) if trace else nullcontext():
            if ledger:
                from tensorshift.storage import LedgerError

                try:
                    aid = ledger.reserve(
                        rid,
                        candidate.backend,
                        candidate.revision,
                        candidate.price_nusd,
                        reason=decision.reason,
                        external=candidate.external,
                        snapshot=asdict(decision),
                    )
                    if cancelled and cancelled.is_set():
                        return finish("cancelled")
                    if min(5000, 10000 - elapsed()) < max(1, candidate.min_ms):
                        return finish("deadline")
                    if not ledger.dispatch(rid, aid):
                        return finish("deadline")
                except LedgerError as exc:
                    return finish(exc.code)
            else:
                aid = "att_" + str(uuid4())
        timeout = min(5000, 10000 - elapsed())
        with trace.stage("call", candidate.backend) if trace else nullcontext():
            before = time.monotonic()
            try:
                if cancelled and cancelled.is_set():
                    reply = Reply(None, Usage(0, "no_send"), 0, "cancelled")
                elif timeout < max(1, candidate.min_ms):
                    reply = Reply(None, Usage(0, "synthetic"), 0, "deadline")
                else:
                    current = replace(
                        adapter.capabilities(), price_nusd=adapter.quote(request)
                    )
                    if current != candidate:
                        reply = Reply(None, Usage(0, "no_send"), 0, "pre_dispatch")
                    else:
                        reply = checked_reply(adapter.complete(request, timeout))
            except Exception:
                reply = Reply(
                    None,
                    Usage(None, "unknown"),
                    int((time.monotonic() - before) * 1000),
                    "outcome_unknown",
                )
        with trace.stage("validation", candidate.backend) if trace else nullcontext():
            valid = None
            if (
                reply.error is None
                and reply.content is not None
                and request.task == "extract_order"
            ):
                valid = parse_order(reply.content) is not None
            status = reply.error or ("schema" if valid is False else "succeeded")
            if reply.elapsed_ms > timeout or time.monotonic() - before > timeout / 1000:
                status = "deadline"
            if not reply.content and status == "succeeded":
                status = "outcome_unknown"
            if cancelled and cancelled.is_set():
                status = "cancelled"
        attempts.append(Attempt(aid, candidate, reply, valid, status))
        if ledger:
            ledger.settle(
                rid,
                aid,
                reply.usage.cost_nusd,
                reason=status,
                elapsed_ms=reply.elapsed_ms,
                schema_ok=valid,
                delivered=status == "succeeded",
                usage=asdict(reply.usage),
                source=reply.usage.source,
                ttft_ms=reply.ttft_ms,
            )
        if (
            not fallback
            or status not in ("pre_dispatch", "schema")
            or reply.usage.cost_nusd is None
            or len(attempts) == 2
            or len(candidates) < 2
        ):
            return finish(status)
    raise AssertionError("Unreachable attempt limit")
