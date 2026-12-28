"""Issue a projection from visible right-closed buckets alone."""

from collections.abc import Sequence
from dataclasses import replace
from hashlib import sha256
from math import ceil

from tensorshift.evaluation.predictive import CONTEXT, GIB, encode
from tensorshift.forecasting.estimator import HORIZON, Forecast, available
from tensorshift.research_v2.forecast import STEP, Bucket, predict

from .design import CONTROLS, VARIANTS


def forecast(history: Sequence[Bucket], now: int, model: str) -> Forecast:
    if model in CONTROLS:
        return predict(history, now, model, "passive").prediction
    short, long, threshold = VARIANTS[model]
    known = available(
        [b.signal for b in history], now, CONTEXT, after=now - long * STEP, through=now
    )
    by_time: dict[int, Bucket] = {}
    for b in history:
        t = b.signal.observed_at
        if known.get(t) == b.signal and (now - t) % STEP == 0:
            if t in by_time and by_time[t] != b:
                raise ValueError("Ambiguous offer revisions")
            by_time[t] = b
    features = tuple(by_time[t] for t in sorted(by_time))
    f = Forecast(
        "",
        now,
        now + HORIZON,
        now + 30,
        CONTEXT,
        tuple(b.signal for b in features),
        model,
        None,
    )
    if now not in by_time:
        f = replace(f, reason="stale")
    elif len(features) < long:
        f = replace(f, reason="insufficient_history")
    elif any(None in (s.queue, s.headroom_bytes, s.spend_nusd) for s in f.features):
        f = replace(f, reason="missing_signal")
    else:
        recent = sum(b.eligible for b in features[-short:]) / short
        slower = sum(b.eligible for b in features) / long
        delta = recent - slower
        rise = min(3.0, 2 * delta / (long - short)) if delta >= threshold else 0
        f = _path(f, (recent + slower) / 2, rise)
    signature = [
        (
            b.signal.observed_at,
            b.signal.available_at,
            b.eligible,
            b.signal.service_ms,
            b.signal.queue,
            b.signal.headroom_bytes,
            b.signal.spend_nusd,
        )
        for b in features
    ]
    return replace(f, forecast_id=sha256(encode([model, now, signature])).hexdigest())


def _path(f: Forecast, demand: float, rise: float) -> Forecast:
    last = f.features[-1]
    assert last.queue is not None and last.headroom_bytes is not None
    backlog = float(last.queue)
    limit = min(16, 4999 // last.service_ms)
    capacity = STEP * 1000 / last.service_ms
    reflected = last.queue + int(last.headroom_bytes < 6 * GIB)
    pool = min(6 * GIB, last.headroom_bytes + reflected * (GIB // 2))
    peak = 0
    minimum = pool
    admitted = 0.0
    crossing = low = None
    for i in range(1, HORIZON // STEP + 1):
        offered = demand + rise * min(4, i)
        accepted = min(offered, max(0.0, capacity + limit - backlog))
        admitted += accepted
        backlog = max(0.0, backlog + accepted - capacity)
        q = min(limit, ceil(backlog))
        busy = int(q > 0 or accepted >= capacity / 2)
        free = max(0, pool - (q + busy) * (GIB // 2))
        peak = max(peak, q)
        minimum = min(minimum, free)
        if crossing is None and q >= 8:
            crossing = i * STEP
        if low is None and free < 2 * GIB:
            low = i * STEP
    return replace(
        f,
        peak_queue=peak,
        min_headroom_bytes=minimum,
        spend_nusd=round(admitted * 1_000_000),
        latency_ms=last.service_ms * (peak + 1),
        queue_breach_s=crossing,
        memory_breach_s=low,
    )
