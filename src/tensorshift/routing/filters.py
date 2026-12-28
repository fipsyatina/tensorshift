"""Pure guards. No access to prompts, labels, adapter behavior or storage."""

from tensorshift.domain import Candidate, Decision, Request


def input_units(request: Request) -> int:
    """Conservative byte budget for the synthetic text protocol."""
    return sum(
        len(text.encode()) + len(role) + 4
        for role, text in request.messages or (("user", request.text),)
    )


def choose(
    candidates: tuple[Candidate, ...],
    *,
    task: str,
    privacy: str,
    input_units: int,
    max_tokens: int,
    remaining_ms: int,
    budget: int,
    policy: str,
    baseline: str,
    ranked: tuple[str, ...],
    attempted: tuple[str, ...] = (),
    allow_external: bool = False,
) -> Decision:
    if len({c.backend for c in candidates}) != len(candidates):
        raise ValueError("Duplicate backend identity")
    if len(attempted) >= 2 or policy not in ("fixed", "cheapest", "adaptive"):
        return Decision(None, "no_route")
    excluded = {}
    eligible = {}
    for c in candidates:
        if c.backend in attempted:
            reason = "already_attempted"
        elif not c.permitted:
            reason = "permission"
        elif c.external and privacy != "allowed":
            reason = "privacy"
        elif c.external and not allow_external:
            reason = "external_disabled"
        elif task not in c.tasks:
            reason = "capability"
        elif not c.ready:
            reason = "unavailable"
        elif max_tokens <= 0 or input_units + max_tokens > c.context:
            reason = "context"
        elif min(5000, remaining_ms) < max(1, c.min_ms):
            reason = "deadline"
        elif type(c.price_nusd) is not int or not 0 <= c.price_nusd <= min(
            budget, 2**63 - 1
        ):
            reason = "budget"
        elif policy == "adaptive" and c.backend not in ranked:
            reason = "quality"
        else:
            eligible[c.backend] = c.price_nusd
            continue
        excluded[c.backend] = reason
    rejects = tuple(sorted(excluded.items()))
    if policy == "fixed" and not attempted:
        if baseline in eligible:
            return Decision(baseline, "fixed", rejects)
        denied = excluded.get(baseline)
        return Decision(
            None, denied if denied in ("budget", "deadline") else "no_route", rejects
        )
    if not eligible:
        reasons = excluded.values()
        return Decision(
            None,
            "deadline"
            if "deadline" in reasons
            else "budget"
            if "budget" in reasons
            else "no_route",
            rejects,
        )
    best = (
        next(b for b in ranked if b in eligible)
        if policy == "adaptive"
        else min(eligible, key=lambda b: (eligible[b], b))
    )
    return Decision(best, "fallback" if attempted else policy, rejects)
