"""One gross meter interval per cohort, regardless of parallel work or retries."""

from dataclasses import dataclass
from math import fsum, isfinite
from typing import Literal

from .profiles import _amount, _finite


@dataclass(frozen=True)
class Interval:
    source: str
    scope: str
    evidence: Literal["measured", "modeled", "simulated"]
    method: Literal["power_w", "counter_j"]
    start_s: float
    end_s: float
    cadence_s: float
    max_gap_s: float
    missing_intervals: int
    coverage: float
    joules: float | None
    idle: str = "gross"
    allocation: str = "whole_cohort"


def integrate(
    points: tuple[tuple[float, float | None], ...],
    *,
    source: str,
    scope: str,
    evidence: Literal["measured", "modeled", "simulated"],
    method: Literal["power_w", "counter_j"],
    cadence_s: float,
    max_gap_s: float | None = None,
) -> Interval:
    """Trapezoid power integration or counter deltas. A gap invalidates the total."""
    limit = cadence_s if max_gap_s is None else max_gap_s
    if (
        len(points) < 2
        or not source
        or not scope
        or not _finite(cadence_s)
        or cadence_s <= 0
        or not _finite(limit)
        or limit < cadence_s
        or method not in ("counter_j", "power_w")
        or evidence not in ("measured", "modeled", "simulated")
    ):
        raise ValueError("Invalid meter protocol")
    valid = []
    contributions = []
    gaps = 0
    for (start, a), (end, b) in zip(points, points[1:]):
        dt = end - start
        if not isfinite(dt) or dt <= 0:
            raise ValueError("Unordered meter")
        if (
            dt > limit
            or a is None
            or b is None
            or not _finite(a)
            or not _finite(b)
            or (method == "counter_j" and b < a)
        ):
            gaps += 1
            continue
        valid.append(dt)
        contributions.append((a + b) * dt / 2 if method == "power_w" else b - a)
    duration = points[-1][0] - points[0][0]
    return Interval(
        source,
        scope,
        evidence,
        method,
        points[0][0],
        points[-1][0],
        cadence_s,
        limit,
        gaps,
        fsum(valid) / duration if gaps else 1.0,
        None if gaps else fsum(contributions),
    )


@dataclass(frozen=True)
class Attribution:
    by_attempt_j: tuple[tuple[str, float], ...]
    unassigned_j: float | None
    method: str


def allocate(interval: Interval, shares: tuple[tuple[str, float], ...]) -> Attribution:
    """Optional predeclared fractions. The residual stays visible as unassigned."""
    if (
        len(dict(shares)) != len(shares)
        or any(not key or not _finite(v) for key, v in shares)
        or fsum(v for _, v in shares) > 1
    ):
        raise ValueError("Invalid energy attribution")
    total = interval.joules
    if total is None:
        return Attribution((), None, "unknown")
    amounts = tuple((key, total * v) for key, v in shares)
    return Attribution(
        amounts, max(0, total - fsum(v for _, v in amounts)), "declared_fractions"
    )


def comparable(intervals: tuple[Interval | None, ...]) -> bool:
    """Only enable energy comparisons when every candidate has like-for-like coverage."""
    scopes = set()
    for meter in intervals:
        if not meter or meter.joules is None or meter.coverage != 1:
            return False
        scopes.add((meter.scope, meter.evidence, meter.idle, meter.allocation))
    return len(scopes) == 1


@dataclass(frozen=True)
class Job:
    job_id: str
    timely_verified: bool | None
    attempts_nusd: tuple[int | None, ...]


@dataclass(frozen=True)
class Cohort:
    basis: str
    submitted: int
    attempts: int
    unknown_charges: int
    unknown_outcomes: int
    timely_verified: int
    known_nusd: int
    nusd_per_success: float | None
    meter: Interval | None
    joules_per_success: float | None


def summarize(
    jobs: tuple[Job, ...], basis: str, meter: Interval | None = None
) -> Cohort:
    """Pass one amount basis and one meter covering exactly these jobs."""
    if (
        basis not in ("local_estimate", "synthetic", "invoice")
        or len({job.job_id for job in jobs}) != len(jobs)
        or any(
            not job.job_id or (job.timely_verified is True and not job.attempts_nusd)
            for job in jobs
        )
    ):
        raise ValueError("Invalid cohort")
    calls = tuple(v for job in jobs for v in job.attempts_nusd)
    amounts = [v for v in calls if v is not None]
    if not all(_amount(v) for v in amounts):
        raise ValueError("Invalid amount")
    successes = sum(job.timely_verified is True for job in jobs)
    missing = sum(job.timely_verified is None for job in jobs)
    unknown = len(calls) - len(amounts)
    known = sum(amounts)
    money = known / successes if successes and not unknown and not missing else None
    energy = (
        meter.joules / successes
        if meter
        and meter.coverage == 1
        and meter.joules is not None
        and successes
        and not missing
        else None
    )
    return Cohort(
        basis,
        len(jobs),
        len(calls),
        unknown,
        missing,
        successes,
        known,
        money,
        meter,
        energy,
    )
