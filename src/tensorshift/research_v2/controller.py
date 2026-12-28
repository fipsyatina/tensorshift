"""A pure selective policy on the frozen synthetic catalog, with no authority to send."""

from dataclasses import dataclass
from math import exp

from tensorshift.evaluation.predictive import CATALOG, CONTEXT, LIMIT, Calibration
from tensorshift.forecasting.estimator import HORIZON, MAX_AGE, Forecast
from tensorshift.hardware import Reading
from tensorshift.routing.hybrid import Choice

from .forecast import MODELS, STEP


@dataclass(frozen=True)
class State:
    entered_ms: int | None = None
    last_move_ms: int | None = None


@dataclass(frozen=True)
class Decision:
    target: str | None
    state: State
    reason: str
    transition: str
    incremental_nusd: int | None = None
    benefit_nusd: int | None = None


def usable(f: Forecast | None, now_ms: int) -> bool:
    if (
        f is None
        or not f.fresh(now_ms // 1000)
        or now_ms > 1000 * f.valid_until
        or f.context != CONTEXT
        or f.estimator not in MODELS
        or f.horizon_end != f.issued_at + HORIZON
        or f.peak_queue is None
        or f.min_headroom_bytes is None
        or f.spend_nusd is None
        or not f.forecast_id
        or len(f.features) != 3
    ):
        return False
    for crossing, breached in (
        (f.queue_breach_s, f.peak_queue >= CONTEXT.queue_limit),
        (f.memory_breach_s, f.min_headroom_bytes < CONTEXT.floor_bytes),
    ):
        if (crossing is not None) != breached or (
            crossing is not None and crossing not in range(STEP, HORIZON + 1, STEP)
        ):
            return False
    last = f.features[-1].observed_at
    return f.valid_until <= last + MAX_AGE and all(
        s.observed_at == last - (2 - i) * STEP
        and s.available_at <= f.issued_at
        and s.context == CONTEXT
        and s.queue is not None
        and s.headroom_bytes is not None
        and s.spend_nusd is not None
        for i, s in enumerate(f.features)
    )


def selective(
    base: Choice,
    mac: Reading,
    state: State,
    now_ms: int,
    rate: float,
    stratum: str,
    fit: Calibration,
    f: Forecast | None,
    *,
    disabled: bool = False,
) -> Decision:
    """Only choose among the independently guarded reactive ranking."""
    last = state.last_move_ms
    if not disabled and not usable(f, now_ms):
        return Decision(
            base.target_id, State(None, last), "reactive_fallback", "expired_or_missing"
        )
    if mac.wait_ms is None or not mac.service_ms:
        return Decision(
            base.target_id, State(None, last), "reactive_fallback", "missing_reading"
        )
    warning = bool(
        not disabled
        and f
        and (f.queue_breach_s is not None or f.memory_breach_s is not None)
    )
    wait = mac.wait_ms
    enter = wait >= 4000 or (warning and wait >= 3450)
    since = state.entered_ms
    transition = "clear"
    if since is None and enter:
        since = now_ms
        transition = "enter_current" if wait >= 4000 else "enter_warning"
    elif since is not None:
        if wait < 3000 and now_ms - since >= 2000:
            since = None
            transition = "recovered"
        else:
            transition = "dwell" if now_ms - since < 2000 else "pressure"
    current = State(since, last)
    if base.target_id != "mac" or len(base.ranked) < 2:
        return Decision(base.target_id, current, "current_guards", transition)
    if not enter:
        return Decision("mac", current, "local_headroom", transition)
    if last is not None and now_ms - last < 2000:
        return Decision("mac", current, "rate_limit", transition)
    alternate = base.ranked[1]
    local = CATALOG["mac"].quote_nusd
    other = CATALOG[alternate].quote_nusd
    assert local is not None and other is not None
    # Near saturation, the chance of losing a private slot grows with occupied slack.
    slot = mac.service_ms / 1000
    intensity = max(rate, 1 / slot) if warning else rate
    vulnerable = min(
        1.0, max(0.0, (wait + 3 * mac.service_ms - 5000) / (2 * mac.service_ms))
    )
    collision = (1 - exp(-0.2 * intensity * slot * (2 if warning else 1))) * vulnerable
    n, wins = fit["mac", stratum]
    m, alt_wins = fit[alternate, stratum]
    # The protected job would itself cost money. A higher local bill is never a trigger.
    benefit = round(
        collision * (LIMIT * wins / n - local) + LIMIT * (alt_wins / m - wins / n)
    )
    extra = other - local
    if benefit <= extra:
        return Decision("mac", current, "premium_too_high", transition, extra, benefit)
    return Decision(
        alternate, State(since, now_ms), "protect_private", transition, extra, benefit
    )
