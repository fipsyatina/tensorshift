"""Claim a normalized logical job once, then release the DB during provider I/O."""

import time
from contextlib import nullcontext
from dataclasses import asdict, replace
from threading import Event
from typing import TYPE_CHECKING, Any

from tensorshift.orders import PARSER_VERSION, classify
from tensorshift.routing.filters import input_units
from tensorshift.routing.shadow import propose

if TYPE_CHECKING:
    from tensorshift.telemetry import Telemetry

from tensorshift.domain import Adapter, Outcome, Request
from tensorshift.services.dispatcher import dispatch
from tensorshift.services.workspace import Workspace, normalized
from tensorshift.storage import Claim, Ledger


def submit(
    config: Workspace,
    ledger: Ledger,
    adapters: tuple[Adapter, ...],
    *,
    key: str,
    payload: dict[str, Any],
    task: str,
    privacy: str | None,
    request_id: str,
    telemetry: "Telemetry | None" = None,
    cancelled: Event | None = None,
) -> Claim | Outcome:
    started = time.monotonic()
    fields = normalized(payload, task, privacy)
    messages = tuple((item["role"], item["content"]) for item in fields["messages"])
    # The operator's local-only ceiling applies even with the 'allowed' header.
    request = Request(
        messages[-1][1],
        task=task,
        privacy="local_only",
        max_tokens=fields.get("max_completion_tokens", config.default_tokens),
        messages=messages,
        cap_nusd=config.cap_nusd,
        stratum=classify(messages[-1][1]) if task == "extract_order" else None,
        request_id=request_id,
    )
    candidates = tuple(
        replace(a.capabilities(), price_nusd=a.quote(request)) for a in adapters
    )
    shadow = (
        propose(
            config.shadow,
            candidates,
            stratum=request.stratum,
            task=task,
            privacy=request.privacy,
            units=input_units(request),
            allowance=request.max_tokens,
            cap=config.cap_nusd,
            remaining_ms=10000 - int((time.monotonic() - started) * 1000),
        )
        if config.shadow
        else None
    )
    claim = ledger.claim(
        key,
        fields,
        task=task,
        privacy=request.privacy,
        strategy=config.policy,
        cap_nusd=config.cap_nusd,
        policy_version=config.policy + "-v1",
        price_version="mock-price-v1",
        snapshot={
            "stratum": request.stratum,
            "parser_version": PARSER_VERSION,
            "catalog_version": "mock-v1",
            "baseline": config.baseline,
            "max_tokens": request.max_tokens,
            "candidates": [asdict(c) for c in candidates],
            "shadow": shadow,
        },
        request_id=request_id,
    )
    if not claim.owner:
        return claim
    with (
        telemetry.job(claim.request_id, task, config.policy)
        if telemetry
        else nullcontext() as trace
    ):
        result = dispatch(
            replace(request, request_id=claim.request_id),
            adapters,
            baseline=config.baseline,
            policy=config.policy,
            fallback=config.fallback,
            ledger=ledger,
            started=started,
            trace=trace,
            cancelled=cancelled,
        )
        if trace:
            trace.finish(result.status, result.elapsed_ms)
        return result
