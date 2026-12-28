"""Immutable causal forecasts. All clocks are integer UTC epoch seconds."""

import json
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from uuid import NAMESPACE_OID, uuid5

HORIZON = 300
MAX_AGE = 30
ESTIMATORS = ("persistence-v1", "trend-v1")


def _counts(*values: int) -> None:
    if any(type(n) is not int or n < 0 or n >= 2**63 for n in values):
        raise ValueError("Invalid signal integer")


@dataclass(frozen=True)
class Context:
    target: str
    pool: str
    profile: str = "hardware-v1"
    price: str = "sim-v1"
    policy: str = "reactive"
    allocation: str = "unchanged"
    queue_limit: int = 8
    floor_bytes: int = 2**31
    deadline_ms: int = 10000
    cadence_s: int = 15

    def __post_init__(self) -> None:
        for code in (
            self.target,
            self.pool,
            self.profile,
            self.price,
            self.policy,
            self.allocation,
        ):
            if not re.fullmatch(r"[a-zA-Z0-9._-]{1,96}", code):
                raise ValueError("Invalid profile identifier")
        _counts(self.queue_limit, self.floor_bytes, self.deadline_ms, self.cadence_s)
        if (
            not self.cadence_s
            or HORIZON % self.cadence_s
            or not self.deadline_ms
            or not self.queue_limit
        ):
            raise ValueError("Invalid thresholds or cadence")


@dataclass(frozen=True)
class Signal:
    """Counts describe the right-closed bucket ending at observed_at."""

    observed_at: int
    available_at: int
    queue: int | None
    headroom_bytes: int | None
    arrivals: int
    completions: int
    spend_nusd: int | None
    service_ms: int
    context: Context
    deadline_misses: int = 0

    def __post_init__(self) -> None:
        _counts(
            self.observed_at,
            self.available_at,
            self.arrivals,
            self.completions,
            self.service_ms,
            self.deadline_misses,
        )
        for n in (self.queue, self.headroom_bytes, self.spend_nusd):
            if n is not None:
                _counts(n)
        if self.available_at < self.observed_at or not self.service_ms:
            raise ValueError("Invalid clocks or service time")


@dataclass(frozen=True)
class Forecast:
    forecast_id: str
    issued_at: int
    horizon_end: int
    valid_until: int
    context: Context
    features: tuple[Signal, ...]
    estimator: str
    reason: str | None
    peak_queue: int | None = None
    min_headroom_bytes: int | None = None
    spend_nusd: int | None = None
    latency_ms: int | None = None
    queue_breach_s: int | None = None
    memory_breach_s: int | None = None

    def fresh(self, now: int) -> bool:
        return self.reason is None and self.issued_at <= now <= self.valid_until


def available(
    signals: Sequence[Signal], now: int, context: Context, *, after: int, through: int
) -> dict[int, Signal]:
    """Freeze the last visible revision for each bucket independent of input order."""
    rows: dict[int, Signal] = {}
    for s in signals:
        if (
            s.available_at > now
            or not after < s.observed_at <= min(now, through)
            or s.context != context
        ):
            continue
        prior = rows.get(s.observed_at)
        if prior is not None and prior.available_at == s.available_at and prior != s:
            raise ValueError("Conflicting simultaneous revisions")
        if prior is None or prior.available_at < s.available_at:
            rows[s.observed_at] = s
    return rows


def _seal(forecast: Forecast) -> Forecast:
    canonical = json.dumps(asdict(forecast), sort_keys=True, separators=(",", ":"))
    return replace(forecast, forecast_id=str(uuid5(NAMESPACE_OID, canonical)))


def issue(
    signals: Sequence[Signal],
    now: int,
    context: Context,
    *,
    estimator: str = "trend-v1",
) -> Forecast:
    """Return a sealed prediction or an explicit abstention, never a permission."""
    _counts(now)
    if estimator not in ESTIMATORS:
        raise ValueError("Unknown estimator")
    step = context.cadence_s
    known = available(signals, now, context, after=-1, through=now)
    latest = max(known, default=now)
    features = tuple(
        known[t] for t in (latest - 2 * step, latest - step, latest) if t in known
    )
    base = Forecast(
        "", now, now + HORIZON, latest + MAX_AGE, context, features, estimator, None
    )
    if now - latest > MAX_AGE:
        return _seal(replace(base, reason="stale"))
    if len(features) != 3:
        return _seal(replace(base, reason="insufficient_history"))
    if any(
        f.queue is None or f.headroom_bytes is None or f.spend_nusd is None
        for f in features
    ):
        return _seal(replace(base, reason="missing_signal"))
    oldest, _, last = features
    assert (
        last.queue is not None
        and last.headroom_bytes is not None
        and last.spend_nusd is not None
    )
    assert oldest.headroom_bytes is not None
    buckets = HORIZON // step
    trend = estimator == "trend-v1"
    net = sum(f.arrivals - f.completions for f in features) if trend else 0
    slope = last.headroom_bytes - oldest.headroom_bytes if trend else 0
    spend = (
        (sum(f.spend_nusd for f in features if f.spend_nusd is not None) * buckets + 2)
        // 3
        if trend
        else last.spend_nusd * buckets
    )
    peak = 0
    minimum = 2**63 - 1
    queue_cross = memory_cross = None
    for seconds in range(step, HORIZON + 1, step):
        horizon = min(60, seconds + now - latest)
        q = max(0, last.queue - ((-net * horizon) // (3 * step)))
        memory = max(0, last.headroom_bytes + slope * horizon // (2 * step))
        peak = max(peak, q)
        minimum = min(minimum, memory)
        if queue_cross is None and q >= context.queue_limit:
            queue_cross = seconds
        if memory_cross is None and memory < context.floor_bytes:
            memory_cross = seconds
    return _seal(
        replace(
            base,
            peak_queue=peak,
            min_headroom_bytes=minimum,
            spend_nusd=spend,
            latency_ms=(1 + peak) * last.service_ms,
            queue_breach_s=queue_cross,
            memory_breach_s=memory_cross,
        )
    )
