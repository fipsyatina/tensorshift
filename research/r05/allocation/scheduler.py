"""Plan on projected queues, then commit exactly one schedule per flush."""

from collections import deque
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256

from tensorshift.evaluation.predictive import (
    BUDGET,
    CATALOG,
    CONTEXT,
    LIMIT,
    SERVICE,
    TARGETS,
    Calibration,
    Row,
    encode,
    headroom,
    observed,
    send,
)
from tensorshift.forecasting.estimator import Forecast, Signal
from tensorshift.hardware import Reading, guard
from tensorshift.research_v2.controller import State, selective
from tensorshift.research_v2.forecast import END, STEP, WARM, Bucket, predict
from tensorshift.research_v2.workload import Trace
from tensorshift.routing.hybrid import decide

from .design import ARMS, FLOW_MODEL, WAITS, Offer, visible


@dataclass
class Capacity:
    queues: dict[str, deque[int]] = field(
        default_factory=lambda: {k: deque() for k in SERVICE}
    )
    remaining: int = BUDGET

    def scratch(self) -> "Capacity":
        return Capacity({k: q.copy() for k, q in self.queues.items()}, self.remaining)

    @property
    def room(self) -> int:
        return min(LIMIT, self.remaining)


@dataclass(frozen=True)
class Slot:
    original: Offer
    job: Offer
    target: str | None
    start: int
    end: int
    cost: int
    mac_exclusion: str | None
    reason: str
    opportunity: bool = False


def reserve(
    cap: Capacity,
    job: Offer,
    target: str | None,
    sample: Reading | None,
    now: int,
    ms: int,
    fit: Calibration,
    energy: float | None,
) -> tuple[int, int, int] | None:
    """Check the actual job at this position on a private scratch ledger."""
    if job.arrival > ms:
        return None
    if target is None:
        return ms, ms, 0
    n, wins = fit.get((target, job.stratum), (0, 0))
    if n < 100 or not 0 < wins <= n or 10 * wins < 9 * n:
        return None
    t = CATALOG[target]
    if guard(
        t,
        sample,
        now=now,
        privacy=job.privacy,
        budget_nusd=cap.room,
        remaining_ms=10_000 - (ms - job.arrival),
        allow_external=job.privacy == "allowed",
        energy_cap_j=energy,
    ):
        return None
    assert (
        sample is not None and sample.wait_ms is not None and t.quote_nusd is not None
    )
    start = ms + int(sample.wait_ms)
    end = start + SERVICE[target]
    cap.queues[target].append(end)
    cap.remaining -= t.quote_nusd
    return start, end, t.quote_nusd


def replay(
    cap: Capacity,
    slots: list[Slot],
    now: int,
    ms: int,
    fit: Calibration,
    energy: float | None,
) -> bool:
    """Reject the entire permutation on any failed guard or changed occupancy."""
    tmp = cap.scratch()
    if sorted(s.job.index for s in slots) != sorted(s.original.index for s in slots):
        return False
    for s in slots:
        t = s.target
        sample = observed(t, now, ms, tmp.queues[t]) if t else None
        if reserve(tmp, s.job, t, sample, now, ms, fit, energy) != (
            s.start,
            s.end,
            s.cost,
        ):
            return False
    return True


def exchange(
    cap: Capacity,
    slots: list[Slot],
    now: int,
    ms: int,
    fit: Calibration,
    gain: float,
    enabled: bool,
    energy: float | None = None,
) -> list[Slot]:
    singles = [
        i
        for i, s in enumerate(slots)
        if s.target == "gpu"
        and s.job.stratum == "single"
        and s.job.privacy == "allowed"
    ]
    multis = [
        i
        for i, s in enumerate(slots)
        if s.target == "mac" and s.job.stratum == "multi" and s.job.privacy == "allowed"
    ]
    if not singles or not multis or not gain > 0:
        return slots
    plan = slots.copy()
    for i, j in zip(singles, multis, strict=False):
        a, b = slots[i], slots[j]
        plan[i] = replace(a, job=b.job, opportunity=True)
        plan[j] = replace(b, job=a.job, opportunity=True)
    if not replay(cap, plan, now, ms, fit, energy):
        return slots
    if enabled:
        return plan
    return [replace(s, job=s.original) for s in plan]


@dataclass
class Control:
    state: State = State()
    clock: deque[int] = field(default_factory=deque)
    forecast: Forecast | None = None
    semantic: str | None = None


def plan(
    cap: Capacity,
    batch: list[Offer],
    control: Control,
    arm: str,
    now: int,
    ms: int,
    fit: Calibration,
    gain: float,
    energy: float | None = None,
) -> list[Slot]:
    tmp = cap.scratch()
    slots = []
    for job in batch:
        readings = {k: observed(k, now, ms, q) for k, q in tmp.queues.items()}
        base = decide(
            arm if arm in ("local", "api_only") else "reactive",
            TARGETS,
            readings,
            None,
            now=now,
            privacy=job.privacy,
            budget_nusd=tmp.room,
            stratum=job.stratum,
            calibration=fit,
            energy_cap_j=energy,
        )
        target, reason = base.target_id, base.reason
        if arm.startswith("v2") or arm == "disabled":
            while control.clock and control.clock[0] <= ms - 45_000:
                control.clock.popleft()
            action = selective(
                base,
                readings["mac"],
                control.state,
                now * 1000 + ms % 1000,
                len(control.clock) / 45,
                job.stratum,
                fit,
                control.forecast,
                disabled=arm == "disabled" and ms > WARM * 1000,
            )
            target, reason, control.state = action.target, action.reason, action.state
            control.clock.append(ms)
        exclusion = dict(base.excluded).get("mac")
        if target and (
            target not in base.ranked
            or (
                target == "gpu"
                and arm in ("reactive", "wait", "swap")
                and not exclusion
            )
        ):
            raise ValueError("Unjustified slot")
        result = reserve(
            tmp, job, target, readings[target] if target else None, now, ms, fit, energy
        )
        if result is None:
            raise ValueError("Infeasible FIFO schedule")
        start, end, cost = result
        slots.append(Slot(job, job, target, start, end, cost, exclusion, reason))
    return exchange(cap, slots, now, ms, fit, gain, arm in ("swap", "v2_swap"), energy)


def simulate(
    trace: Trace, arm: str, wait: int, fit: Calibration, gain: float
) -> list[Row]:
    if (
        arm not in ARMS
        or wait not in WAITS
        or (wait and arm not in ("wait", "swap", "v2_wait", "v2_swap"))
    ):
        raise ValueError("Invalid arm or wait")
    cap, control = Capacity(), Control()
    run = f"{trace.seed}-{arm}"
    history: list[Bucket] = []
    events: list[Row] = []
    i = active = 0
    for tick in range(STEP, END + 1, STEP):
        boundary = tick * 1000
        offers = private = eligible = denials = admitted = offloads = settled = 0
        while i < len(trace.jobs) and trace.jobs[i].at_ms <= boundary:
            ms = min(boundary, trace.jobs[i].at_ms + wait)
            batch = []
            while i < len(trace.jobs) and trace.jobs[i].at_ms <= ms:
                batch.append(visible(i, trace.jobs[i]))
                i += 1
            now = trace.epoch + ms // 1000
            schedule = plan(cap, batch, control, arm, now, ms, fit, gain)
            for s in schedule:
                origin, job, t = s.original, s.job, s.target
                offers += 1
                private += int(job.privacy == "local_only")
                n, wins = fit["mac", origin.stratum]
                eligible += int(
                    n >= 100 and 10 * wins >= 9 * n and cap.room >= 1_000_000
                )
                sample = observed(t, now, ms, cap.queues[t]) if t else None
                if reserve(cap, job, t, sample, now, ms, fit, None) != (
                    s.start,
                    s.end,
                    s.cost,
                ):
                    raise ValueError("Commit changed slot or charge")
                correct = None
                if t is not None:
                    charge, correct = send(
                        trace.jobs[job.index], CATALOG[t], s.end - ms, run
                    )
                    if charge != s.cost:
                        raise ValueError("Settlement drift")
                    if t == "mac":
                        admitted += 1
                        settled += charge
                    else:
                        offloads += 1
                else:
                    denials += 1
                events.append(
                    dict(
                        seed=trace.seed,
                        arm=arm,
                        slot=origin.index,
                        order=job.index,
                        arrival=job.arrival,
                        flush=ms,
                        start=s.start,
                        end=s.end,
                        target=t,
                        mac_exclusion=s.mac_exclusion,
                        reason=s.reason,
                        opportunity=s.opportunity,
                        semantic=control.semantic,
                        forecast=control.forecast.forecast_id
                        if control.forecast
                        else None,
                        stratum=job.stratum,
                        private=job.privacy == "local_only",
                        nusd=s.cost,
                        remaining=cap.remaining,
                        verified=correct,
                        timely=correct is True and s.end - job.arrival <= 10_000,
                    )
                )
        if arm.startswith("v2"):
            at = trace.epoch + tick
            mac = cap.queues["mac"]
            observed("mac", at, boundary, mac)
            signal = Signal(
                at,
                at,
                max(0, len(mac) - 1),
                headroom(len(mac)),
                admitted,
                active + admitted - len(mac),
                settled,
                SERVICE["mac"],
                CONTEXT,
            )
            history.append(Bucket(signal, offers, eligible, private, denials, offloads))
            active = len(mac)
            if WARM <= tick < END:
                snapshot = predict(history, at, FLOW_MODEL, run)
                control.forecast = snapshot.prediction
                features = [asdict(b) for b in snapshot.buckets]
                control.semantic = sha256(
                    encode(
                        [asdict(replace(snapshot.prediction, forecast_id="")), features]
                    )
                ).hexdigest()
    if i != len(trace.jobs) or cap.remaining + sum(e["nusd"] for e in events) != BUDGET:
        raise ValueError("Incomplete trace")
    return events
