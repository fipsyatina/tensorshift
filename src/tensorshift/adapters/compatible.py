"""A single allowlisted text endpoint, physically and financially emulated."""

import asyncio
import json
import re
import time
from dataclasses import dataclass, field

import httpx

from tensorshift.billing.ledger import amount
from tensorshift.domain import Candidate, Reply, Request, Usage
from tensorshift.routing.filters import input_units

UNKNOWN = Usage(None, "unknown")


def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Invalid response")
    return data


@dataclass(frozen=True)
class Compatible:
    """Operator-only configuration. Never load the destination from a request."""

    origin: str = field(repr=False)
    allowed_origin: str = field(repr=False)
    revision: str
    token: str = field(repr=False)
    enabled: bool = False
    input_nusd: int | None = None
    output_nusd: int | None = None

    def __post_init__(self) -> None:
        match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", self.origin)
        if (
            self.origin != self.allowed_origin
            or not match
            or int(match[1]) > 65535
            or not re.fullmatch(r"[a-zA-Z0-9][\w.-]{0,99}", self.revision)
        ):
            raise ValueError("Invalid compatible emulator profile")

    def capabilities(self) -> Candidate:
        return Candidate(
            "compatible",
            self.revision,
            None,
            external=True,
            permitted=self.enabled is True,
            ready=bool(re.fullmatch(r"[A-Za-z0-9._~-]+", self.token)),
        )

    def _cost(self, prompt: int, completion: int) -> int:
        return amount(
            amount(self.input_nusd) * prompt + amount(self.output_nusd) * completion
        )

    def quote(self, request: Request) -> int | None:
        # The emulator contract bounds prompt units by framed UTF-8 bytes.
        try:
            return self._cost(input_units(request), amount(request.max_tokens))
        except ValueError:
            return None

    def _usage(self, data: object) -> Usage:
        if not isinstance(data, dict):
            return UNKNOWN
        p, c = data.get("prompt_tokens"), data.get("completion_tokens")
        if (
            type(p) is not int
            or type(c) is not int
            or not (0 <= p < 2**31 and 0 <= c < 2**31)
        ):
            return UNKNOWN
        total = data.get("total_tokens", p + c)
        if type(total) is not int or total != p + c:
            return UNKNOWN
        try:
            return Usage(self._cost(p, c), "synthetic", p, c)
        except ValueError:
            return UNKNOWN

    async def _post(self, request: Request, seconds: float) -> tuple[str | None, Usage]:
        messages = request.messages or (("user", request.text),)
        payload = {
            "model": self.revision,
            "max_completion_tokens": request.max_tokens,
            "stream": False,
            "messages": [{"role": role, "content": text} for role, text in messages],
        }
        async with (
            asyncio.timeout(seconds),
            httpx.AsyncClient(
                transport=httpx.AsyncHTTPTransport(retries=0, trust_env=False),
                trust_env=False,
                follow_redirects=False,
                timeout=seconds,
            ) as client,
            client.stream(
                "POST",
                self.origin + "/v1/chat/completions",
                headers={
                    "Authorization": "Bearer " + self.token,
                    "Accept-Encoding": "identity",
                },
                json=payload,
            ) as response,
        ):
            if (
                response.status_code != 200
                or response.headers.get("content-encoding", "identity") != "identity"
            ):
                return None, UNKNOWN
            buffer = bytearray()
            async for chunk in response.aiter_raw():
                if len(buffer) + len(chunk) > 65536:
                    return None, UNKNOWN
                buffer.extend(chunk)
        data = json.loads(buffer, object_pairs_hook=unique)
        if not isinstance(data, dict):
            return None, UNKNOWN
        usage = self._usage(data.get("usage"))
        choices = data.get("choices")
        if (
            data.get("model") != self.revision
            or not isinstance(choices, list)
            or len(choices) != 1
        ):
            return None, usage
        choice = choices[0]
        if not isinstance(choice, dict) or choice.get("finish_reason") != "stop":
            return None, usage
        message = choice.get("message")
        if (
            not isinstance(message, dict)
            or message.get("role") != "assistant"
            or message.get("tool_calls")
            or message.get("function_call")
        ):
            return None, usage
        content = message.get("content")
        return (
            content if isinstance(content, str) and content.strip() else None
        ), usage

    def complete(self, request: Request, timeout_ms: int) -> Reply:
        c = self.capabilities()
        bound = self.quote(request)
        messages = request.messages or (("user", request.text),)
        if (
            not c.permitted
            or not c.ready
            or request.privacy != "allowed"
            or request.task not in c.tasks
            or bound is None
            or bound > request.cap_nusd
            or timeout_ms <= 0
            or not 1 <= request.max_tokens <= 1024
            or input_units(request) + request.max_tokens > c.context
            or messages[-1] != ("user", request.text)
            or any(
                role not in {"user", "assistant", "system"} or not text.strip()
                for role, text in messages
            )
        ):
            return Reply(None, Usage(0, "no_send"), 0, "pre_dispatch")
        start = time.monotonic()
        usage = UNKNOWN
        content = None
        try:
            content, usage = asyncio.run(
                self._post(request, min(timeout_ms, 5000) / 1000)
            )
            error = None if content is not None else "outcome_unknown"
        except (httpx.TimeoutException, TimeoutError):
            error = "deadline"
        except asyncio.CancelledError:
            error = "cancelled"
        except (ValueError, RecursionError, httpx.HTTPError):
            error = "outcome_unknown"
        return Reply(content, usage, int(1000 * (time.monotonic() - start)), error)
