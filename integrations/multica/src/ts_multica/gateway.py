"""A single bounded HTTP request followed by metadata lookup. No auto retry."""

import json
import re
from pathlib import Path

import httpx

from .evidence import fixture
from .scope import ID, PRICE, RID, Denied, Row, Scope, require

STATUS = {
    "active",
    "succeeded",
    "schema",
    "outcome_unknown",
    "cancelled",
    "partial_output",
    "deadline",
    "budget",
    "no_route",
    "pre_dispatch",
}
CHAT = "/v1/chat/completions"


def unique(pairs: list[tuple[str, object]]) -> Row:
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def order(reply: Row) -> Row:
    require(
        reply["object"] == "chat.completion" and reply["model"] == "tensorshift/auto"
    )
    (choice,) = reply["choices"]
    require(choice["index"] == 0 and choice["finish_reason"] == "stop")
    message = choice["message"]
    require(message["role"] == "assistant" and isinstance(message["content"], str))
    require(len(message["content"]) <= 512)
    obj: Row = json.loads(message["content"], object_pairs_hook=unique)
    require(
        isinstance(obj, dict) and set(obj) == {"order_id", "currency", "total_cents"}
    )
    require(re.fullmatch(r"TS-[0-9]{5}", obj["order_id"]))
    require(re.fullmatch("[A-Z]{3}", obj["currency"]))
    require(type(obj["total_cents"]) is int and 0 <= obj["total_cents"] < 10**12)
    return obj


async def wire(
    scope: Scope, path: str, payload: Row | None = None, step: str = ""
) -> tuple[int, Row]:
    headers = {"Authorization": "Bearer " + scope.client, "Accept-Encoding": "identity"}
    if payload is not None:
        headers.update(
            {
                "Idempotency-Key": scope.key(step),
                "X-TS-Task": "extract_order",
                "X-TS-Privacy": "local_only",
            }
        )
    async with httpx.AsyncClient(
        trust_env=False,
        follow_redirects=False,
        timeout=scope.timeout,
        base_url=f"http://127.0.0.1:{scope.port}",
    ) as http:
        async with http.stream(
            "GET" if payload is None else "POST", path, headers=headers, json=payload
        ) as reply:
            require(not reply.is_redirect and not reply.headers.get("content-encoding"))
            require(
                reply.headers.get("content-type", "").split(";")[0]
                == "application/json"
            )
            data = bytearray()
            async for chunk in reply.aiter_raw():
                require(len(data) + len(chunk) <= 65536)
                data.extend(chunk)
            obj = json.loads(data, object_pairs_hook=unique)
            require(isinstance(obj, dict))
            if payload is not None:
                require(
                    reply.headers.get("X-Request-ID")
                    == obj.get("id", obj.get("request_id"))
                )
            return reply.status_code, obj


async def receipt(scope: Scope, rid: str) -> Row:
    require(re.fullmatch(RID, rid))
    scope.authorize(rid)
    return await _lookup(scope, rid)


async def _lookup(scope: Scope, rid: str) -> Row:
    require(re.fullmatch(RID, rid))
    code, row = await wire(scope, "/v1/requests/" + rid)
    require(code == 200 and row["request_id"] == rid and row["status"] in STATUS)
    require(
        row["privacy"] == "local_only"
        and row["strategy"] == "fixed"
        and row["task"] == "extract_order"
    )
    require(row["outcome"] in ("pass", "fail", None))
    require(row["price_version"] == "mock-price-v1")
    attempts = row["attempts"]
    require(isinstance(attempts, list) and len(attempts) <= 1)
    count = 0
    known = held = 0
    for attempt in attempts:
        require(attempt["backend"] == "mock-b" and attempt["external"] is False)
        require(re.fullmatch("att_" + ID, attempt["attempt_id"]))
        require(attempt["reserved_nusd"] == PRICE)
        price = attempt["cost_nusd"]
        settlement = attempt["receipt"]
        if price is None:
            require(
                settlement is None
                and attempt["state"] in ("reserved", "dispatching", "unknown")
            )
            held += PRICE
        else:
            require(
                type(price) is int
                and price in (0, PRICE)
                and attempt["state"] == "resolved"
            )
            require(settlement["cost_nusd"] == price)
            known += price
            count += 1
    require(row["held_nusd"] == held and row["known_nusd"] == known)
    require(row["cost_nusd"] == (None if held else known))
    if row["status"] == "succeeded":
        require(count == 1 and attempts[0]["delivered"] is True and known == PRICE)
    pending = row["status"] == "active" or held > 0
    return dict(
        request_id=rid,
        status=row["status"],
        attempts=len(attempts),
        settlements=count,
        settlement="pending" if pending else "confirmed" if count else "unsent",
        simulated_nusd=None if pending else known,
        held_nusd=held,
        verification=row["outcome"] or "unverified",
    )


async def extract(scope: Scope, case: str, step: str) -> Row:
    text = fixture(Path(scope.root), case)
    try:
        rid = scope.claim(step, case)
    except Denied as exc:
        if str(exc) != "conflict":
            raise
        return dict(
            error="conflict",
            status="conflict",
            request_id=scope.original(step),
            simulated_nusd=None,
        )
    payload = dict(
        model="tensorshift/auto",
        stream=False,
        max_completion_tokens=128,
        messages=[dict(role="user", content=text)],
    )
    try:
        code, reply = await wire(scope, CHAT, payload, step)
        if code == 409:
            # The gateway's diagnostic ID on conflict is not the original identity.
            return dict(status="conflict", request_id=rid, simulated_nusd=None)
        require(code in (200, 202, 429, 502, 503, 504), "gateway_refused")
        first = "choices" in reply
        if first:
            require(code == 200)
            identity = reply["id"]
            status = "succeeded"
        else:
            identity = reply["request_id"]
            status = reply["status"] if code < 400 else reply["error"]["code"]
            require(status in STATUS and (status == "active") == (code == 202))
            if code < 400:
                require(set(reply) == {"status", "request_id"})
        # A non-2xx error can carry a transport-only diagnostic ID. A POST
        # response alone must never turn that ID into a task capability.
        require(rid is None or rid == identity)
        meta = await _lookup(scope, identity)
        require(status == "active" or meta["status"] == status)
        scope.bind(step, identity)
        rid = identity
        if first:
            meta["order"] = order(reply)
        meta.update(
            delivery="first" if first else "active" if code == 202 else "metadata",
            http_status=code,
        )
        return meta
    except (httpx.HTTPError, ValueError, TypeError, KeyError, Denied, RecursionError):
        return dict(status="uncertain", request_id=rid, simulated_nusd=None)
