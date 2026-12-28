"""Issue causal Mac projections on the R03 signal and scoring contract."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from math import ceil

from tensorshift.evaluation.predictive import CATALOG, CONTEXT, GIB, encode
from tensorshift.forecasting.estimator import (
    ESTIMATORS,
    HORIZON,
    Forecast,
    Signal,
    available,
    issue,
)

FLOW = ("flow-smooth-v2", "flow-fast-v2")
MODELS = ESTIMATORS + FLOW
STEP = CONTEXT.cadence_s
WARM = 60
END = 900
LAST = END - HORIZON


@dataclass(frozen=True)
class Bucket:
    signal: Signal
    offered: int
    eligible: int
    private: int
    denied: int
    offloaded: int

    def __post_init__(self) -> None:
        if (
            not 0 <= self.private <= self.offered
            or not self.signal.arrivals <= self.eligible <= self.offered
            or min(self.denied, self.offloaded) < 0
            or self.denied + self.offloaded + self.signal.arrivals != self.offered
        ):
            raise ValueError("Inconsistent offered load")


@dataclass(frozen=True)
class Snapshot:
    prediction: Forecast
    buckets: tuple[Bucket, ...]


def predict(history: Sequence[Bucket], now: int, model: str, run: str) -> Snapshot:
    """Select visible revisions only. Bind the full feature snapshot and run to the ID."""
    if model not in MODELS:
        raise ValueError("Unknown estimator")
    signals = [b.signal for b in history]
    known = available(signals, now, CONTEXT, after=-1, through=now)
    by_time: dict[int, Bucket] = {}
    for b in history:
        t = b.signal.observed_at
        if known.get(t) == b.signal:
            if t in by_time and by_time[t] != b:
                raise ValueError("Conflicting offer revisions")
            by_time[t] = b
    base = issue(
        signals, now, CONTEXT, estimator=model if model in ESTIMATORS else ESTIMATORS[0]
    )
    features = tuple(by_time[s.observed_at] for s in base.features)
    f = replace(base, estimator=model, forecast_id="")
    if model in FLOW and f.reason is None:
        f = _flow(f, features)
    identity = sha256(
        encode([run, asdict(f), [asdict(b) for b in features]])
    ).hexdigest()
    return Snapshot(replace(f, forecast_id=identity), features)


def _flow(f: Forecast, features: tuple[Bucket, ...]) -> Forecast:
    """Bound a fluid FIFO by the five-second admission limit, using service, not sends."""
    weights = (1, 1, 1) if f.estimator == FLOW[0] else (1, 2, 4)
    demand = sum(w * b.eligible for w, b in zip(weights, features, strict=True)) / sum(
        weights
    )
    response = min(4.0, max(-4.0, (features[-1].eligible - features[0].eligible) / 2))
    last = features[-1].signal
    assert last.queue is not None and last.headroom_bytes is not None
    capacity = STEP * 1000 / last.service_ms
    limit = min(CATALOG["mac"].queue_limit, max(0, 4999 // last.service_ms))
    backlog = float(last.queue)
    admitted = 0.0
    peak = 0
    # Remove the reflected active job as well as waiting work before projecting.
    active = int(last.headroom_bytes < 6 * GIB)
    pool = min(6 * GIB, last.headroom_bytes + (last.queue + active) * (GIB // 2))
    minimum = 6 * GIB
    queue_cross = memory_cross = None
    for i in range(HORIZON // STEP):
        offers = max(0.0, demand + response * max(0.0, 1 - i / 4))
        accepted = min(offers, max(0.0, capacity + limit - backlog))
        admitted += accepted
        backlog = max(0.0, backlog + accepted - capacity)
        q = min(limit, ceil(backlog))
        busy = int(q > 0 or accepted >= capacity / 2)
        free = max(0, pool - (q + busy) * (GIB // 2))
        peak = max(peak, q)
        minimum = min(minimum, free)
        if queue_cross is None and q >= CONTEXT.queue_limit:
            queue_cross = (i + 1) * STEP
        if memory_cross is None and free < CONTEXT.floor_bytes:
            memory_cross = (i + 1) * STEP
    return replace(
        f,
        peak_queue=peak,
        min_headroom_bytes=minimum,
        spend_nusd=round(admitted * 1_000_000),
        latency_ms=(1 + peak) * last.service_ms,
        queue_breach_s=queue_cross,
        memory_breach_s=memory_cross,
    )
