"""A deterministic synthetic extractor. It reads only the text sent to it."""

import json
import random
import re
from dataclasses import dataclass

from tensorshift.domain import Candidate, Reply, Request, Usage

PRICES = {"mock-a": 3_000_000, "mock-b": 10_000_000}


@dataclass
class Mock:
    backend: str
    fault: str = "valid"
    seed: int = 17
    calls: int = 0

    def __post_init__(self) -> None:
        if self.backend not in PRICES or self.fault not in {
            "valid",
            "invalid",
            "extra",
            "wrong_total",
            "pre_dispatch",
            "delay",
            "lost",
            "429",
            "5xx",
            "output",
            "cancelled",
        }:
            raise ValueError("Invalid mock configuration")

    def capabilities(self) -> Candidate:
        return Candidate(self.backend, self.backend + "-v1", PRICES[self.backend])

    def quote(self, request: Request) -> int:
        return PRICES[self.backend]

    def complete(self, request: Request, timeout_ms: int) -> Reply:
        self.calls += 1
        elapsed = random.Random(f"{self.seed}/{self.backend}/{request.text}").randint(
            30, 80
        )
        failure = {
            "429": "outcome_unknown",
            "5xx": "outcome_unknown",
            "lost": "outcome_unknown",
            "cancelled": "cancelled",
            "output": "partial_output",
        }.get(self.fault)
        if failure:
            return Reply(None, Usage(None, "unknown"), elapsed, failure)
        if self.fault == "pre_dispatch":
            return Reply(None, Usage(0, "synthetic"), 1, "pre_dispatch")
        if self.fault == "delay" or elapsed > timeout_ms:
            return Reply(None, Usage(None, "unknown"), timeout_ms, "deadline")
        result = "Synthetic chat reply."
        if request.task == "extract_order":
            order = re.search(r"Order\s+([\w-]+)", request.text)
            money = re.search(
                r"Total\s+([A-Z]{3})\s+(\d{1,15})\.(\d{2})\b", request.text
            )
            result = "{}"
            if order and money:
                data: dict[str, object] = {
                    "order_id": order[1],
                    "currency": money[1],
                    "total_cents": int(money[2] + money[3])
                    + (self.fault == "wrong_total"),
                }
                if self.fault == "extra":
                    data["extra"] = 1
                result = json.dumps(data, separators=(",", ":"))
            if self.fault == "invalid":
                result = "{"
        return Reply(
            result,
            Usage(
                self.quote(request),
                "synthetic",
                len(request.text.split()),
                len(result.split()),
            ),
            elapsed,
        )
