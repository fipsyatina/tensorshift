"""Reconcile right-closed windows. Accounting and routing remain outside scoring."""

from collections.abc import Sequence
from dataclasses import replace
from statistics import fmean
from typing import Any

from .estimator import HORIZON, Forecast, Signal, available

type Row = dict[str, Any]
METRICS = ("queue", "memory", "spend", "latency")


def reconcile(
    forecast: Forecast,
    signals: Sequence[Signal],
    now: int,
    *,
    intervened: tuple[str, ...] = (),
    version: int = 1,
) -> Row:
    """Append a new immutable result version when a delayed receipt arrives."""
    if version < 1 or now < forecast.issued_at or not set(intervened) <= set(METRICS):
        raise ValueError("Invalid reconciliation coordinates")
    c = forecast.context
    step = c.cadence_s
    count = HORIZON // step
    end = forecast.horizon_end
    changed = set(intervened)
    matched = []
    for s in signals:
        if s.available_at > now or not forecast.issued_at < s.observed_at <= end:
            continue
        if s.context == c:
            matched.append(s)
            continue
        # A changed assumption still has a realized outcome on the same target.
        if (
            replace(s.context, allocation=c.allocation, policy=c.policy, price=c.price)
            != c
        ):
            continue
        if (s.context.allocation, s.context.policy) != (c.allocation, c.policy):
            changed.update(METRICS)
        if s.context.price != c.price:
            changed.add("spend")
        matched.append(replace(s, context=c))
    indexed = available(matched, now, c, after=forecast.issued_at, through=end)
    offsets = range(step, HORIZON + 1, step)
    window = {
        d: indexed[forecast.issued_at + d]
        for d in offsets
        if forecast.issued_at + d in indexed
    }
    queue = {d: s.queue for d, s in window.items() if s.queue is not None}
    memory = {
        d: s.headroom_bytes for d, s in window.items() if s.headroom_bytes is not None
    }
    spend = {d: s.spend_nusd for d, s in window.items() if s.spend_nusd is not None}
    latency = {d: (1 + q) * window[d].service_ms for d, q in queue.items()}
    coverage = {
        "queue": len(queue) / count,
        "memory": len(memory) / count,
        "spend": len(spend) / count,
        "latency": len(latency) / count,
    }
    status = "abstained" if forecast.reason else "pending" if now < end else "mature"
    predicted = {
        "queue": forecast.peak_queue,
        "memory": forecast.min_headroom_bytes,
        "spend": forecast.spend_nusd,
        "latency": forecast.latency_ms,
    }
    observed = {
        "queue": max(queue.values()) if len(queue) == count else None,
        "memory": min(memory.values()) if len(memory) == count else None,
        "spend": sum(spend.values()) if len(spend) == count else None,
        "latency": max(latency.values()) if len(latency) == count else None,
    }
    eligible = {
        k: status == "mature"
        and k not in changed
        and observed[k] is not None
        and predicted[k] is not None
        for k in METRICS
    }
    signed: dict[str, int | None] = {}
    for key in METRICS:
        pred, obs = predicted[key], observed[key]
        signed[key] = (
            pred - obs
            if eligible[key] and pred is not None and obs is not None
            else None
        )
    return {
        "forecast_id": forecast.forecast_id,
        "target": c.target,
        "version": version,
        "status": status,
        "estimator": forecast.estimator,
        "issued_at": forecast.issued_at,
        "horizon_end": end,
        "as_of": now,
        "abstention": forecast.reason,
        "observed": observed,
        "predicted": predicted,
        "eligible": eligible,
        "intervened": sorted(changed),
        "coverage": coverage,
        "missing": [k for k in METRICS if now >= end and observed[k] is None],
        "pending_receipt": any(s.spend_nusd is None for s in window.values()),
        "signed_errors": signed,
        "errors": {k: abs(x) if x is not None else None for k, x in signed.items()},
        "predicted_breach_s": {
            "queue": forecast.queue_breach_s,
            "memory": forecast.memory_breach_s,
        },
        "breach_s": {
            "queue": next((d for d, q in queue.items() if q >= c.queue_limit), None)
            if len(queue) == count
            else None,
            "memory": next((d for d, m in memory.items() if m < c.floor_bytes), None)
            if len(memory) == count
            else None,
        },
        "deadline_misses": sum(s.deadline_misses for s in window.values())
        if len(window) == count
        else None,
        "deadline_ms": c.deadline_ms,
    }


def _fraction(n: int, d: int) -> float | None:
    return n / d if d else None


def _alerts(rows: list[Row], key: str) -> Row:
    tp = fp = fn = tn = 0
    leads = []
    time_errors = []
    for row in rows:
        if key == "latency":
            alarm = row["predicted"][key] > row["deadline_ms"]
            observed = row["observed"][key] > row["deadline_ms"]
        else:
            predicted = row["predicted_breach_s"][key]
            actual = row["breach_s"][key]
            alarm = predicted is not None
            observed = actual is not None
            if alarm and observed:
                leads.append(actual)
                time_errors.append(abs(actual - predicted))
        if alarm:
            if observed:
                tp += 1
            else:
                fp += 1
        elif observed:
            fn += 1
        else:
            tn += 1
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": _fraction(tp, tp + fp),
        "recall": _fraction(tp, tp + fn),
        "false_alert_fraction": _fraction(fp, tp + fp),
        "false_positive_rate": _fraction(fp, fp + tn),
        "mean_lead_s": fmean(leads) if leads else None,
        "crossing_mae_s": fmean(time_errors) if time_errors else None,
    }


def summary(rows: Sequence[Row]) -> Row:
    """One latest version per forecast. Never pool different estimators or targets."""
    latest: dict[str, Row] = {}
    if len({(row["estimator"], row["target"]) for row in rows}) > 1:
        raise ValueError("Incompatible forecast cohorts")
    for row in rows:
        prior = latest.get(row["forecast_id"])
        if prior and prior["version"] == row["version"] and prior != row:
            raise ValueError("Conflicting outcome version")
        if not prior or row["version"] > prior["version"]:
            latest[row["forecast_id"]] = row
    records = list(latest.values())
    mature = [r for r in records if r["status"] == "mature"]
    result: Row = {}
    for key in METRICS:
        comparable = [r for r in mature if r["eligible"][key]]
        errors = [r["signed_errors"][key] for r in comparable]
        result[key] = {
            "scheduled": len(records),
            "issued": sum(r["status"] != "abstained" for r in records),
            "mature": len(mature),
            "comparable": len(comparable),
            "missing": sum(key in r["missing"] for r in mature),
            "intervened": sum(key in r["intervened"] for r in mature),
            "coverage": _fraction(len(comparable), len(records)),
            "mae": fmean(map(abs, errors)) if errors else None,
            "bias": fmean(errors) if errors else None,
        }
        if key != "spend":
            result[key].update(_alerts(comparable, key))
    return result
