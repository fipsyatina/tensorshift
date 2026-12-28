"""Provider-independent immutable values, with durations in milliseconds."""

from dataclasses import dataclass, field
from typing import Protocol
from uuid import uuid4


@dataclass(frozen=True)
class Request:
    text: str = field(repr=False)
    task: str = "extract_order"
    privacy: str = "local_only"
    max_tokens: int = 128
    cap_nusd: int = 20_000_000
    stratum: str | None = None
    messages: tuple[tuple[str, str], ...] = field(default=(), repr=False)
    request_id: str = field(default_factory=lambda: "req_" + str(uuid4()))


@dataclass(frozen=True)
class Candidate:
    backend: str
    revision: str
    price_nusd: int | None
    context: int = 8192
    tasks: tuple[str, ...] = ("extract_order", "chat")
    external: bool = False
    ready: bool = True
    permitted: bool = True
    min_ms: int = 1


@dataclass(frozen=True)
class Usage:
    cost_nusd: int | None
    source: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


@dataclass(frozen=True)
class Reply:
    content: str | None = field(repr=False)
    usage: Usage
    elapsed_ms: int
    error: str | None = None
    ttft_ms: int | None = None


class Adapter(Protocol):
    def capabilities(self) -> Candidate: ...
    def quote(self, request: Request) -> int | None: ...
    def complete(self, request: Request, timeout_ms: int) -> Reply: ...


@dataclass(frozen=True)
class Decision:
    backend: str | None
    reason: str
    excluded: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Attempt:
    attempt_id: str
    candidate: Candidate
    reply: Reply
    schema_ok: bool | None
    reason: str


@dataclass(frozen=True)
class Outcome:
    request_id: str
    status: str
    decisions: tuple[Decision, ...]
    attempts: tuple[Attempt, ...]
    elapsed_ms: int
    verified: bool | None = None

    @property
    def cost_nusd(self) -> int | None:
        total = 0
        for attempt in self.attempts:
            price = attempt.reply.usage.cost_nusd
            if price is None:
                return None
            total += price
        return total

    @property
    def content(self) -> str | None:
        return self.attempts[-1].reply.content if self.status == "succeeded" else None
