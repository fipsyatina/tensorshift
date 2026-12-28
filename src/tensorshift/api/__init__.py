"""Single-workspace buffered text API. Only diagnostics from a fixed vocabulary."""

import asyncio
import hmac
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from threading import Event
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from tensorshift.adapters.mock import Mock
from tensorshift.api.models import Chat, Verdict
from tensorshift.domain import Adapter
from tensorshift.services.jobs import submit
from tensorshift.services.workspace import Workspace
from tensorshift.storage import Claim, LedgerError
from tensorshift.telemetry import Telemetry

CODES = {
    "invalid": 422,
    "not_found": 404,
    "conflict": 409,
    "deadline": 504,
    "budget": 429,
    "outcome_unknown": 502,
    "schema": 502,
    "no_route": 503,
    "pre_dispatch": 503,
    "cancelled": 502,
    "partial_output": 502,
}


def error(rid: str, code: str, status: int | None = None) -> JSONResponse:
    return JSONResponse(
        {
            "request_id": rid,
            "error": {"code": code, "message": "Request could not be completed."},
        },
        status_code=status or CODES.get(code, 503),
        headers={"X-Request-ID": rid},
    )


def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


def create_app(
    config: Workspace, adapters: tuple[Adapter, ...] | None = None, *, limit: int = 32
) -> FastAPI:
    ledger = config.ledger()
    telemetry = Telemetry()
    catalog = adapters if adapters is not None else (Mock("mock-a"), Mock("mock-b"))

    @asynccontextmanager
    async def life(app: FastAPI) -> AsyncIterator[None]:
        async def recovery() -> None:
            while True:
                try:
                    if await run_in_threadpool(ledger.ready):
                        await run_in_threadpool(ledger.recover)
                except Exception:
                    pass
                await asyncio.sleep(5)

        task = asyncio.create_task(recovery())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            ledger.close()
            telemetry.close()

    app = FastAPI(
        title="TensorShift",
        version="1",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=life,
        redirect_slashes=False,
    )
    app.state.ledger = ledger
    app.state.telemetry = telemetry
    active = asyncio.Semaphore(limit)
    auth = [Depends(HTTPBearer(auto_error=False))]

    @app.middleware("http")
    async def protect(
        req: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = "req_" + str(uuid4())
        req.state.rid = rid
        if req.url.path in ("/healthz", "/readyz") and req.method == "GET":
            return await call_next(req)
        authorization = req.headers.getlist("authorization")
        if len(authorization) != 1:
            return error(rid, "unauthorized", 401)
        token = authorization[0].encode()
        client = hmac.compare_digest(token, b"Bearer " + config.client.encode())
        verifier = hmac.compare_digest(token, b"Bearer " + config.verifier.encode())
        if not (client or verifier):
            return error(rid, "unauthorized", 401)
        if verifier != (req.url.path == "/v1/outcomes"):
            return error(rid, "forbidden", 403)
        if active.locked():
            return error(rid, "busy", 503)
        async with active:
            if any(
                len(req.headers.getlist(k)) > 1
                for k in ("idempotency-key", "x-ts-task", "x-ts-privacy")
            ):
                return error(rid, "invalid")
            try:
                if req.method == "POST":
                    buf = bytearray()
                    async for piece in req.stream():
                        if len(buf) + len(piece) > 65536:
                            return error(rid, "too_large", 413)
                        buf.extend(piece)
                    json.loads(buf, object_pairs_hook=unique)
                    req._body = bytes(buf)
            except (ValueError, RecursionError):
                return error(rid, "invalid")
            try:
                response = await call_next(req)
            except Exception:
                return error(rid, "unavailable", 503)
            telemetry.http(response.status_code)
            response.headers.setdefault("X-Request-ID", rid)
            response.headers["Cache-Control"] = "no-store"
            return response

    @app.exception_handler(RequestValidationError)
    async def invalid(req: Request, exc: RequestValidationError) -> JSONResponse:
        return error(req.state.rid, "invalid")

    @app.exception_handler(HTTPException)
    async def http_error(req: Request, exc: HTTPException) -> JSONResponse:
        return error(
            req.state.rid,
            "not_found" if exc.status_code == 404 else "invalid",
            exc.status_code,
        )

    @app.exception_handler(LedgerError)
    async def denied(req: Request, exc: LedgerError) -> JSONResponse:
        return error(req.state.rid, exc.code)

    @app.get("/healthz")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    def ready(req: Request) -> Response:
        if not ledger.ready():
            return error(req.state.rid, "storage", 503)
        if config.policy not in ("fixed", "cheapest") or not any(
            (c.backend == config.baseline or config.policy == "cheapest")
            and c.ready
            and c.permitted
            and not c.external
            for c in (a.capabilities() for a in catalog)
        ):
            return error(req.state.rid, "policy", 503)
        return JSONResponse({"status": "ready"})

    @app.get("/openapi.json", include_in_schema=False)
    def schema() -> dict[str, Any]:
        return app.openapi()

    @app.get("/metrics", dependencies=auth)
    def metrics() -> Response:
        return Response(
            telemetry.render(ledger), media_type="text/plain; version=0.0.4"
        )

    @app.get("/v1/requests/{request_id}", dependencies=auth)
    def lookup(request_id: str) -> dict[str, Any]:
        return ledger.explain(request_id)

    @app.post("/v1/outcomes", dependencies=auth)
    def outcome(data: Verdict) -> dict[str, bool]:
        added = ledger.verify(**data.model_dump())
        if added:
            telemetry.verdict(data.request_id, data.verdict)
        return {"accepted": True, "new": added}

    @app.post(
        "/v1/chat/completions",
        dependencies=auth,
        responses={
            202: {"description": "Active duplicate"},
            **{
                k: {"description": "Protected error"}
                for k in (401, 403, 409, 413, 422, 429, 502, 503, 504)
            },
        },
    )
    async def chat(
        req: Request,
        data: Chat,
        idempotency_key: Annotated[
            str, Header(min_length=1, max_length=256, pattern=r"\S")
        ],
        x_ts_task: Annotated[Literal["extract_order", "chat"], Header()],
        x_ts_privacy: Annotated[
            Literal["local_only", "allowed"] | None, Header()
        ] = None,
    ) -> Response:
        cancelled = Event()
        job = asyncio.create_task(
            run_in_threadpool(
                submit,
                config,
                ledger,
                catalog,
                telemetry=telemetry,
                key=idempotency_key,
                payload=data.model_dump(exclude_unset=True),
                task=x_ts_task,
                privacy=x_ts_privacy,
                request_id=req.state.rid,
                cancelled=cancelled,
            )
        )
        try:
            while not job.done():
                await asyncio.wait({job}, timeout=0.005)
                if not job.done() and await req.is_disconnected():
                    cancelled.set()
                    break
            result = await asyncio.shield(job)
        except asyncio.CancelledError:
            cancelled.set()
            raise
        rid = result.request_id
        headers = {"X-Request-ID": rid}
        if isinstance(result, Claim):
            return JSONResponse(
                {"request_id": rid, "status": result.status},
                202 if result.status == "active" else 200,
                headers=headers,
            )
        if result.status != "succeeded":
            return error(rid, result.status)
        usage = result.attempts[-1].reply.usage
        p, c = usage.prompt_tokens, usage.completion_tokens
        return JSONResponse(
            {
                "id": rid,
                "model": "tensorshift/auto",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": result.content},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": p,
                    "completion_tokens": c,
                    "total_tokens": p + c if p is not None and c is not None else None,
                },
            },
            headers=headers,
        )

    return app
