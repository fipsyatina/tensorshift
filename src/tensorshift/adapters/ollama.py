"""One pinned, local, non-cloud model. No implicit downloads or provider retries."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from tensorshift.domain import Candidate, Reply, Request, Usage

MODEL = "qwen2.5:0.5b"
REVISION = "a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67"
OPTIONS = {"num_ctx": 2048, "temperature": 0, "seed": 13217}
FORMAT = {
    "type": "object",
    "properties": {
        "order_id": {"type": "string"},
        "total_cents": {"type": "integer"},
        "currency": {"type": "string"},
    },
    "required": ["order_id", "total_cents", "currency"],
    "additionalProperties": False,
}
SYSTEM = "Extract the order ID with its TS- prefix, three-letter currency and final total in integer cents. Multiply the decimal monetary amount by 100. Return only the specified JSON."


@dataclass
class Ollama:
    port: int
    available: bool = False
    calls: int = 0
    timing: dict[str, int | None] = field(default_factory=dict)

    @property
    def base(self) -> str:
        if not 1 <= self.port <= 65535:
            raise ValueError("Invalid local port")
        return f"http://127.0.0.1:{self.port}"

    def probe(self) -> bool:
        self.available = False
        with httpx.Client(
            base_url=self.base, timeout=2, trust_env=False, follow_redirects=False
        ) as client:
            records = client.get("/api/tags").raise_for_status().json()["models"]
            self.available = any(
                m["name"] == MODEL and m["digest"] == REVISION for m in records
            )
        return self.available

    def capabilities(self) -> Candidate:
        return Candidate(
            "ollama",
            REVISION,
            500_000,
            context=1536,
            tasks=("extract_order",),
            ready=self.available,
        )

    def quote(self, request: Request) -> int:
        # Fixed experiment rate of 100 nUSD per elapsed ms over at most 5 s.
        return 500_000

    async def _generate(self, request: Request, timeout_ms: int) -> dict[str, Any]:
        async with asyncio.timeout(timeout_ms / 1000):
            async with httpx.AsyncClient(
                base_url=self.base,
                trust_env=False,
                follow_redirects=False,
                timeout=timeout_ms / 1000,
            ) as client:
                body = {
                    "model": MODEL,
                    "stream": False,
                    "format": FORMAT,
                    "messages": [
                        {"role": "system", "content": SYSTEM},
                        {"role": "user", "content": request.text},
                    ],
                    "options": {**OPTIONS, "num_predict": request.max_tokens},
                    "keep_alive": "2m",
                }
                result = await client.post("/api/chat", json=body)
                payload: dict[str, Any] = result.raise_for_status().json()
                return payload

    def complete(self, request: Request, timeout_ms: int) -> Reply:
        self.timing = {}
        if not self.available or request.task != "extract_order" or timeout_ms <= 0:
            return Reply(None, Usage(0, "no_send"), 0, "pre_dispatch")
        self.calls += 1
        start = time.monotonic_ns()

        def duration() -> int:
            return (time.monotonic_ns() - start + 999999) // 1000000

        try:
            data = asyncio.run(self._generate(request, timeout_ms))
            elapsed = duration()
            if (
                data.get("model") != MODEL
                or data.get("done") is not True
                or data.get("done_reason") != "stop"
            ):
                raise ValueError
            text = data["message"]["content"]
            if not isinstance(text, str):
                raise ValueError
            self.timing = {
                key: data.get(key)
                for key in (
                    "load_duration",
                    "total_duration",
                    "eval_duration",
                    "prompt_eval_duration",
                )
            }
            return Reply(
                text,
                Usage(
                    elapsed * 100,
                    "local_estimate",
                    data.get("prompt_eval_count"),
                    data.get("eval_count"),
                ),
                elapsed,
            )
        except (TimeoutError, httpx.TimeoutException):
            return Reply(None, Usage(None, "unknown"), duration(), "deadline")
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            return Reply(None, Usage(None, "unknown"), duration(), "outcome_unknown")
