"""A passive proposal cannot reach adapter I/O, credit, or verification."""

from dataclasses import asdict
from typing import Any

from tensorshift.domain import Candidate
from tensorshift.routing.adaptive import REVISIONS, Snapshot, rank
from tensorshift.routing.filters import choose


def propose(
    snapshot: Snapshot,
    candidates: tuple[Candidate, ...],
    *,
    stratum: str | None,
    task: str,
    privacy: str,
    units: int,
    allowance: int,
    cap: int,
    remaining_ms: int,
) -> dict[str, Any]:
    if (
        task != "extract_order"
        or allowance != 128
        or any(
            (c.backend, c.revision) not in REVISIONS
            or c.price_nusd
            != {"mock-a": 3_000_000, "mock-b": 10_000_000}.get(c.backend)
            for c in candidates
        )
    ):
        return {"mode": "passive", "reason": "incompatible", "backend": None}
    result = rank(snapshot, stratum)
    choice = choose(
        candidates,
        task=task,
        privacy=privacy,
        input_units=units,
        max_tokens=allowance,
        remaining_ms=remaining_ms,
        budget=cap,
        policy="adaptive",
        baseline="mock-b",
        ranked=result.ranked,
    )
    return {"mode": "passive", "screen": asdict(result), **asdict(choice)}
