"""One FIFO experiment per call. Only frozen observations reach the policies."""

from collections import Counter, deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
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
    cohort,
    encode,
    headroom,
    observed,
    send,
)
from tensorshift.forecasting.estimator import HORIZON, Forecast, Signal
from tensorshift.forecasting.score import METRICS, reconcile
from tensorshift.hardware import guard
from tensorshift.routing.hybrid import decide

from .controller import State, selective
from .forecast import END, LAST, STEP, WARM, Bucket, predict
from .paired import ARMS, STRATA
from .workload import Trace

type Writer = Callable[[str, Row], None]


@dataclass
class Result:
    cohorts: list[Row]
    outcomes: list[Row]
    audit: Row
    queue: tuple[int | None, ...]


def _cohorts(events: list[Row], trace: Trace, arm: str) -> list[Row]:
    rows = []
    for label in STRATA:
        group = [
            r
            for r in events
            if label == "all"
            or r["stratum"] == label
            or label == "private"
            and r["private"]
        ]
        counts = Counter(r["target"] for r in group)
        rows.append(
            cohort(group, "all")
            | dict(
                stratum=label,
                policy=arm,
                profile=trace.profile,
                repeat=trace.repeat,
                arrivals_digest=trace.fingerprint,
                **{k: counts[k] for k in SERVICE},
            )
        )
    return rows


def simulate(
    trace: Trace, arm: str, fit: Calibration, models: tuple[str, ...], write: Writer
) -> Result:
    """Shadow serves reactive once. Independently reset all policy state on every call."""
    passive = arm == "shadow"
    if arm not in (*ARMS, "shadow") or (not passive and len(models) != 1):
        raise ValueError("Invalid arm or frozen variant")
    run = f"{trace.seed}-{arm}"
    queues: dict[str, deque[int]] = {k: deque() for k in SERVICE}
    budget = BUDGET
    since = None
    state = State()
    shadow = {model: State() for model in models}
    proposal_changes: Counter[str] = Counter()
    latest: dict[str, Forecast] = {}
    pending: dict[int, list[Forecast]] = {}
    history: list[Bucket] = []
    events: list[Row] = []
    outcomes: list[Row] = []
    diversions: list[int] = []
    trajectory = sha256()
    reasons: Counter[str] = Counter()
    transitions: Counter[str] = Counter()
    start_mac = i = 0
    offered_clock: deque[int] = deque()
    original = arm in ("v1", "new_original")
    selection = arm in ("v2", "trend_selective", "disabled")
    estimators = (
        models
        if passive
        else (
            ("trend-v1",)
            if arm in ("v1", "trend_selective")
            else models
            if arm in ("v2", "new_original")
            else ()
        )
    )
    for end in range(STEP, END + HORIZON + 1, STEP):
        admitted = offered = eligible = private = denials = offloads = settled = 0
        while i < len(trace.jobs) and trace.jobs[i].at_ms <= end * 1000:
            job = trace.jobs[i]
            i += 1
            ms = job.at_ms
            now = trace.epoch + ms // 1000
            now_ms = trace.epoch * 1000 + ms
            readings = {k: observed(k, now, ms, q) for k, q in queues.items()}
            room = min(LIMIT, budget)
            fc = latest.get(estimators[0]) if estimators and not passive else None
            rate = 0.0
            base = decide(
                arm if arm in ("local", "api_only") else "reactive",
                TARGETS,
                readings,
                None,
                now=now,
                privacy=job.privacy,
                budget_nusd=room,
                stratum=job.stratum,
                calibration=fit,
            )
            dest, reason = base.target_id, base.reason
            details: Row = {}
            if original:
                choice = decide(
                    "predictive",
                    TARGETS,
                    readings,
                    fc,
                    now=now,
                    privacy=job.privacy,
                    budget_nusd=room,
                    stratum=job.stratum,
                    calibration=fit,
                    since=since,
                )
                transition = (
                    "enter"
                    if since is None and choice.since is not None
                    else "recovered"
                    if since is not None and choice.since is None
                    else "clear"
                    if choice.since is None
                    else "dwell"
                    if now - choice.since < 30
                    else "pressure"
                )
                dest, reason, since = choice.target_id, choice.reason, choice.since
                details = dict(since=since, transition=transition)
            if selection or passive:
                while offered_clock and offered_clock[0] <= ms - 45000:
                    offered_clock.popleft()
                rate = len(offered_clock) / 45
                offered_clock.append(ms)
                for model in models if passive else (arm,):
                    forecast = latest.get(model) if passive else fc
                    action = selective(
                        base,
                        readings["mac"],
                        shadow[model] if passive else state,
                        now_ms,
                        rate,
                        job.stratum,
                        fit,
                        forecast,
                        disabled=arm == "disabled" and ms > WARM * 1000,
                    )
                    if passive:
                        shadow[model] = action.state
                        proposal_changes[model] += action.target != dest
                        details[model] = dict(
                            target=action.target,
                            reason=action.reason,
                            forecast=forecast.forecast_id if forecast else None,
                        )
                    else:
                        state = action.state
                        dest, reason = action.target, action.reason
                        details = asdict(action)
            if dest != base.target_id:
                diversions.append(ms)
            is_private = job.privacy == "local_only"
            offered += 1
            private += is_private
            # Structural eligibility before transient queue, deadline, and headroom.
            n, wins = fit["mac", job.stratum]
            eligible += int(n >= 100 and 10 * wins >= 9 * n and room >= 1_000_000)
            elapsed = cost = 0
            success = False
            if dest is not None:
                t = CATALOG[dest]
                sample = readings[dest]
                if dest not in base.ranked or guard(
                    t,
                    sample,
                    now=now,
                    privacy=job.privacy,
                    budget_nusd=room,
                    remaining_ms=10000,
                    allow_external=not is_private,
                ):
                    raise ValueError("Guard mismatch before send")
                elapsed = int(sample.wait_ms or 0) + SERVICE[dest]
                queues[dest].append(ms + elapsed)
                budget -= t.quote_nusd or 0
                cost, success = send(job, t, elapsed, run)
                if dest == "mac":
                    admitted += 1
                    settled += cost
                else:
                    offloads += 1
            else:
                denials += 1
            event = dict(
                case=job.case_id,
                ms=ms,
                stratum=job.stratum,
                private=is_private,
                target=dest,
                elapsed=elapsed,
                timely=success and elapsed <= 10000,
                nusd=cost,
                remaining=budget,
            )
            trajectory.update(encode(event))
            reasons[reason] += 1
            if "transition" in details:
                transitions[details["transition"]] += 1
            events.append(event)
            write(
                "jobs",
                dict(
                    run=run,
                    **event,
                    reason=reason,
                    forecast=fc.forecast_id if fc else None,
                    baseline=base.target_id,
                    excluded=base.excluded,
                    detail=details,
                    mac_wait_ms=readings["mac"].wait_ms,
                    rate_hz=rate if selection or passive else None,
                ),
            )
        now = trace.epoch + end
        mac = queues["mac"]
        observed("mac", now, end * 1000, mac)
        s = Signal(
            now,
            now,
            max(0, len(mac) - 1),
            headroom(len(mac)),
            admitted,
            start_mac + admitted - len(mac),
            settled,
            SERVICE["mac"],
            CONTEXT,
        )
        start_mac = len(mac)
        bucket = Bucket(s, offered, eligible, private, denials, offloads)
        history.append(bucket)
        write("signals", dict(run=run, **asdict(bucket)))
        if WARM <= end < END:
            for model in estimators:
                snapshot = predict(history, now, model, run)
                f = snapshot.prediction
                write("issued", dict(run=run, **asdict(snapshot)))
                latest[model] = f
                pending.setdefault(f.horizon_end, []).append(f)
        for f in pending.pop(now, []):
            origin = f.issued_at - trace.epoch
            changed = any(origin * 1000 < ms <= end * 1000 for ms in diversions)
            outcome = reconcile(
                f,
                [b.signal for b in history],
                now,
                intervened=METRICS if changed else (),
            )
            outcome.update(
                run=run,
                origin=origin,
                current=history[origin // STEP - 1].signal.queue,
                period="primary" if origin <= LAST else "drain",
            )
            if passive:
                outcome["profile"] = trace.profile
            write("outcomes", outcome)
            outcomes.append(outcome)
    if (
        pending
        or i != len(trace.jobs)
        or budget + sum(r["nusd"] for r in events) != BUDGET
    ):
        raise ValueError("Clock or settlement mismatch")
    audit = dict(
        run=run,
        policy=arm,
        trajectory=trajectory.hexdigest(),
        discretionary=len(diversions),
        shadow_differences=dict(proposal_changes),
        reasons=dict(reasons),
        transitions=dict(transitions),
    )
    return Result(
        _cohorts(events, trace, arm),
        outcomes,
        audit,
        tuple(b.signal.queue for b in history),
    )
