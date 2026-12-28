"""One-way replay from a settled Reactive ledger. No schedule enters forecast()."""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import astuple, replace
from hashlib import sha256

from research.r05.spikes.design import CONTROLS
from research.r05.spikes.forecast import forecast
from tensorshift.evaluation.predictive import (
    BUDGET,
    CONTEXT,
    SERVICE,
    Row,
    encode,
    headroom,
)
from tensorshift.forecasting.estimator import Signal
from tensorshift.research_v2.forecast import Bucket

PRIMARY = "dual-2-4-4"
MODELS = (PRIMARY, *CONTROLS)
GRIDS = (15, 5)


def telemetry(jobs: list[Row], epoch: int, step: int) -> list[Bucket]:
    """The pinned fit admits both strata structurally until the budget runs out."""
    if step not in GRIDS:
        raise ValueError("Unknown observation grid")
    ends = sorted(j["ms"] + j["elapsed"] for j in jobs if j["target"] == "mac")
    result = []
    i = active = prior_end = 0
    balance = BUDGET
    for t in range(step, 1201, step):
        offered = eligible = private = denied = offloaded = admitted = spend = 0
        while i < len(jobs) and jobs[i]["ms"] <= t * 1000:
            row = jobs[i]
            offered += 1
            eligible += int(balance >= 1_000_000)
            balance -= row["nusd"]
            if balance != row["remaining"] or balance < 0:
                raise ValueError("Unreconciled spend")
            private += row["private"]
            if row["target"] == "mac":
                admitted += 1
                spend += row["nusd"]
            elif row["target"] is None:
                denied += 1
            else:
                offloaded += 1
            i += 1
        end = bisect_right(ends, t * 1000)
        finished = end - prior_end
        active += admitted - finished
        prior_end = end
        signal = Signal(
            epoch + t,
            epoch + t,
            max(0, active - 1),
            headroom(active),
            admitted,
            finished,
            spend,
            SERVICE["mac"],
            CONTEXT,
        )
        result.append(Bucket(signal, offered, eligible, private, denied, offloaded))
    if active or i != len(jobs):
        raise ValueError("Incomplete simulation clock")
    return result


def window(history: Sequence[Bucket], now: int, step: int) -> list[Bucket]:
    """Trailing right-closed 15 s features. Reject gaps instead of imputing flow."""
    if step not in GRIDS:
        raise ValueError("Unknown observation grid")
    versions: dict[tuple[int, int], Bucket] = {}
    latest: dict[int, Bucket] = {}
    for b in history:
        s = b.signal
        t = s.observed_at
        if not (now - 60 < t <= now and s.available_at <= now and s.context == CONTEXT):
            continue
        if versions.setdefault((t, s.available_at), b) != b:
            raise ValueError("Conflicting simultaneous revisions")
        if t not in latest or s.available_at > latest[t].signal.available_at:
            latest[t] = b
    features = []
    for end in range(now - 45, now + 1, 15):
        times = range(end - 15 + step, end + 1, step)
        if any(t not in latest for t in times):
            continue
        parts = [latest[t] for t in times]
        if step == 15:
            features.append(parts[0])
            continue
        signals = [b.signal for b in parts]
        signal = replace(
            signals[-1],
            available_at=max(s.available_at for s in signals),
            arrivals=sum(s.arrivals for s in signals),
            completions=sum(s.completions for s in signals),
            deadline_misses=sum(s.deadline_misses for s in signals),
            spend_nusd=None
            if any(s.spend_nusd is None for s in signals)
            else sum(s.spend_nusd or 0 for s in signals),
        )
        features.append(
            Bucket(
                signal,
                *(
                    sum(getattr(b, key) for b in parts)
                    for key in ("offered", "eligible", "private", "denied", "offloaded")
                ),
            )
        )
    return features


def packed(b: Bucket) -> tuple[object, ...]:
    """Wire measurement includes context and both clocks, one JSON array per sample."""
    return astuple(b)


def observe(buckets: list[Bucket], epoch: int, step: int) -> list[Row]:
    if step not in GRIDS:
        raise ValueError("Unknown observation grid")
    regular = all(
        b.signal.observed_at == epoch + i * step for i, b in enumerate(buckets, 1)
    )
    issued = []
    for t in range(60, 901, step):
        now = epoch + t
        end = t // step
        features = window(
            buckets[end - 60 // step : end] if regular else buckets, now, step
        )
        if len(features) != 4 or (q := features[-1].signal.queue) is None:
            raise ValueError("Incomplete synthetic history")
        models: Row = {}
        seals = sha256(encode([packed(b) for b in features]))
        for model in MODELS:
            f = forecast(features, now, model)
            if not f.fresh(now) or f.horizon_end != now + 300:
                raise ValueError("Missing or stale synthetic forecast")
            models[model] = [f.peak_queue, f.queue_breach_s]
            seals.update(f.forecast_id.encode())
            seals.update(
                encode(
                    [
                        f.valid_until,
                        f.peak_queue,
                        f.queue_breach_s,
                        f.min_headroom_bytes,
                        f.spend_nusd,
                        f.latency_ms,
                        f.memory_breach_s,
                    ]
                )
            )
        models["current"] = [q, 0 if q >= 8 else None]
        issued.append(dict(t=t, q=q, models=models, seal=seals.hexdigest()))
    return issued
