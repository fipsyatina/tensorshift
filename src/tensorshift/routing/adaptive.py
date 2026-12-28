"""Offline screening from sanitized first attempts, independent of hard filters."""

import hashlib
import json
import os
import tempfile
from dataclasses import asdict, dataclass, fields, replace
from fractions import Fraction
from math import sqrt
from pathlib import Path
from typing import Any

STRATA = ("single", "multi")
REVISIONS = (("mock-a", "mock-a-v1"), ("mock-b", "mock-b-v1"))
MINIMUM = 100
THRESHOLD = 0.90
Z = 1.6448536269514722


@dataclass(frozen=True)
class Observation:
    """One calibration first attempt. A missing verdict or charge stays unknown."""

    case_id: str
    stratum: str
    backend: str
    revision: str
    success: bool | None
    cost_nusd: int | None
    elapsed_ms: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.case_id, str)
            or not self.case_id.strip()
            or self.stratum not in STRATA
            or (self.backend, self.revision) not in REVISIONS
            or (self.success is not None and type(self.success) is not bool)
            or (
                self.cost_nusd is not None
                and (type(self.cost_nusd) is not int or not 0 <= self.cost_nusd < 2**63)
            )
            or type(self.elapsed_ms) is not int
            or self.elapsed_ms < 0
        ):
            raise ValueError("Invalid or incompatible mock first attempt")


@dataclass(frozen=True)
class Score:
    stratum: str
    backend: str
    revision: str
    samples: int
    matched: int
    successes: int
    unknown_labels: int
    spend_nusd: int | None
    p95_ms: int | None
    lower_bound: float | None
    cost_per_success_nusd: float | None
    reason: str


@dataclass(frozen=True, kw_only=True)
class Versions:
    snapshot_version: str = "calibration-v1"
    policy_version: str = "adaptive-v1"
    price_version: str = "mock-price-v1"
    dataset_version: str = "orders-v1"
    validator_version: str = "exact-v1"
    parser_version: str = "item-v1"
    prompt_version: str = "order-v1"
    decoding: str = "greedy-128"
    currency_unit: str = "nUSD"
    minimum: int = MINIMUM
    threshold: float = THRESHOLD
    z: float = Z


@dataclass(frozen=True)
class Snapshot(Versions):
    snapshot_id: str
    cohort_digest: str
    scores: tuple[Score, ...]


@dataclass(frozen=True)
class Ranking(Versions):
    ranked: tuple[str, ...]
    fallback: bool
    reason: str
    stratum: str | None
    snapshot_id: str
    scores: tuple[Score, ...]


def _groups(
    observations: tuple[Observation, ...],
) -> dict[tuple[str, str], dict[str, Observation]]:
    """One case belongs to one stratum and contributes at most once per model."""
    groups: dict[tuple[str, str], dict[str, Observation]] = {
        (stratum, backend): {} for stratum in STRATA for backend, _ in REVISIONS
    }
    by_case: dict[str, str] = {}
    for row in observations:
        if by_case.setdefault(row.case_id, row.stratum) != row.stratum:
            raise ValueError("Calibration case crosses strata")
        group = groups[row.stratum, row.backend]
        if row.case_id in group:
            raise ValueError("Duplicate calibration first attempt")
        group[row.case_id] = row
    return groups


def wilson(successes: int, samples: int) -> float:
    """One-sided lower bound. Keep full precision until presentation."""
    if not 0 <= successes <= samples or samples <= 0:
        raise ValueError("Invalid sample counts")
    p = successes / samples
    return (
        p
        + Z**2 / (2 * samples)
        - Z * sqrt((p * (1 - p) + Z**2 / (4 * samples)) / samples)
    ) / (1 + Z**2 / samples)


def _score(
    stratum: str,
    backend: str,
    revision: str,
    rows: tuple[Observation, ...],
    matched: int,
) -> Score:
    n = len(rows)
    wins = sum(r.success is True for r in rows)
    missing = sum(r.success is None for r in rows)
    costs = [r.cost_nusd for r in rows if r.cost_nusd is not None]
    spend = sum(costs) if len(costs) == n else None
    p95 = sorted(r.elapsed_ms for r in rows)[(95 * n - 1) // 100] if n else None
    lower = wilson(wins, n) if n and not missing else None
    ratio = spend / wins if spend is not None and wins and not missing else None
    # Even unmatched or partially labeled evidence can rule out a weak B
    # when granting every unknown a pass would still fail the floor.
    if n >= MINIMUM and wilson(wins + missing, n) < THRESHOLD:
        reason = "below_floor"
    elif matched != n or missing or spend is None:
        reason = "incomplete"
    elif matched < MINIMUM:
        reason = "sparse"
    else:
        reason = "qualified"
    return Score(
        stratum,
        backend,
        revision,
        n,
        matched,
        wins,
        missing,
        spend,
        p95,
        lower,
        ratio,
        reason,
    )


def _digest(data: object) -> str:
    raw = json.dumps(
        data, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def _seal(snapshot: Snapshot) -> Snapshot:
    return replace(
        snapshot, snapshot_id=_digest(asdict(replace(snapshot, snapshot_id="")))
    )


def calibrate(observations: tuple[Observation, ...]) -> Snapshot:
    """Discard case identifiers and labels after counting all first attempts."""
    groups = _groups(observations)
    scores = []
    for stratum in STRATA:
        matched = len(
            groups[stratum, "mock-a"].keys() & groups[stratum, "mock-b"].keys()
        )
        for backend, revision in REVISIONS:
            rows = tuple(groups[stratum, backend].values())
            scores.append(_score(stratum, backend, revision, rows, matched))
    ordered = sorted(observations, key=lambda row: (row.case_id, row.backend))
    return _seal(Snapshot("", _digest([asdict(row) for row in ordered]), tuple(scores)))


def _validate(snapshot: Snapshot, price_version: str, *, full: bool = False) -> None:
    expected = Versions(price_version=price_version)
    if any(
        getattr(snapshot, f.name) != getattr(expected, f.name) for f in fields(Versions)
    ):
        raise ValueError("Incompatible calibration versions")
    keys = tuple((s.stratum, s.backend, s.revision) for s in snapshot.scores)
    if keys != tuple(
        (g, b, r) for g in STRATA for b, r in REVISIONS
    ) or snapshot != _seal(snapshot):
        raise ValueError("Changed or incompatible calibration")
    if full and any(
        s.samples != s.matched
        or s.matched < MINIMUM
        or s.unknown_labels
        or s.spend_nusd is None
        for s in snapshot.scores
    ):
        raise ValueError("Incomplete calibration cannot update the snapshot")


def _order(score: Score) -> tuple[Fraction, int, str]:
    if score.spend_nusd is None or not score.successes or score.p95_ms is None:
        raise ValueError("Missing evidence")
    return Fraction(score.spend_nusd, score.successes), score.p95_ms, score.backend


def rank(
    snapshot: Snapshot, stratum: str | None, *, price_version: str = "mock-price-v1"
) -> Ranking:
    """Return policy preferences. The dispatcher must still apply every hard guard."""
    _validate(snapshot, price_version)
    known = stratum in STRATA
    selected = tuple(s for s in snapshot.scores if not known or s.stratum == stratum)
    complete = known and all(
        s.samples == s.matched
        and s.matched >= MINIMUM
        and not s.unknown_labels
        and s.spend_nusd is not None
        for s in selected
    )
    ranked: tuple[str, ...]
    if not complete:
        blocked = any(
            s.backend == "mock-b" and s.reason == "below_floor" for s in selected
        )
        ranked = () if blocked else ("mock-b",)
        reason = (
            "baseline_below_floor"
            if blocked
            else ("cold_start" if known else "unknown_stratum")
        )
    else:
        passed = sorted((s for s in selected if s.reason == "qualified"), key=_order)
        ranked = tuple(s.backend for s in passed)
        reason = "cost_per_verified" if passed else "no_qualified_candidate"
    return Ranking(
        ranked,
        len(ranked) > 1,
        reason,
        stratum if known else None,
        snapshot.snapshot_id,
        selected,
        price_version=price_version,
    )


def _pairs(values: list[tuple[str, object]]) -> dict[str, object]:
    data = dict(values)
    if len(data) != len(values):
        raise ValueError("Duplicate snapshot field")
    return data


def _decode(data: dict[str, Any]) -> Snapshot:
    if data.keys() != {field.name for field in fields(Snapshot)}:
        raise ValueError("Invalid snapshot fields")
    scores = tuple(Score(**row) for row in data["scores"])
    values = data.copy()
    values["scores"] = scores
    result = Snapshot(**values)
    _validate(result, "mock-price-v1", full=True)
    return result


def _read_pair(path: Path) -> tuple[Snapshot, Snapshot | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_pairs)
        if data.keys() == {"current", "previous"}:
            previous = (
                _decode(data["previous"]) if data["previous"] is not None else None
            )
            return _decode(data["current"]), previous
        return _decode(data), None
    except (TypeError, KeyError, AttributeError, RecursionError, ValueError) as exc:
        raise ValueError("Invalid or incompatible calibration snapshot") from exc


def read_snapshot(path: Path) -> Snapshot:
    """Load a frozen raw report or the current snapshot from an atomic pair."""
    return _read_pair(path)[0]


def _publish(path: Path, current: Snapshot, previous: Snapshot | None) -> None:
    data = {
        "current": asdict(current),
        "previous": asdict(previous) if previous else None,
    }
    # One rename makes current and previous visible together, even across a crash.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        temp = Path(fp.name)
        try:
            fp.write(json.dumps(data, sort_keys=True, allow_nan=False).encode())
            fp.flush()
            os.fsync(fp.fileno())
            os.replace(temp, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            temp.unlink(missing_ok=True)


def write_snapshot(path: Path, snapshot: Snapshot) -> None:
    """Pin an offline candidate. This never changes the serving policy."""
    import fcntl

    _validate(snapshot, "mock-price-v1", full=True)
    with path.with_name(path.name + ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = read_snapshot(path) if path.exists() else None
        if previous != snapshot:
            _publish(path, snapshot, previous)


def rollback(path: Path) -> Snapshot:
    """Restore the prior file for offline ranking or passive shadow only."""
    import fcntl

    with path.with_name(path.name + ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current, previous = _read_pair(path)
        if previous is None:
            raise ValueError("No previous calibration")
        _publish(path, previous, current)
        return previous


def revalue(
    observations: tuple[Observation, ...],
    charged_units: dict[tuple[str, str], int],
    prices_nusd: dict[str, int],
    *,
    price_version: str,
) -> Snapshot:
    """Offline flat-rate sensitivity check using explicit billable calls, including failures."""
    original = {"mock-a": 3_000_000, "mock-b": 10_000_000}
    if (
        not price_version.strip()
        or price_version == "mock-price-v1"
        or prices_nusd.keys() != original.keys()
        or prices_nusd == original
        or any(type(v) is not int or not 0 <= v < 2**63 for v in prices_nusd.values())
        or len(charged_units) != len(observations)
    ):
        raise ValueError("Require complete usage and new versioned prices")
    revised = []
    for row in observations:
        units = charged_units.get((row.case_id, row.backend))
        if (
            type(units) is not int
            or units not in (0, 1)
            or row.cost_nusd != original[row.backend] * units
        ):
            raise ValueError("Missing or unreconciled call usage")
        revised.append(replace(row, cost_nusd=prices_nusd[row.backend] * units))
    result = _seal(replace(calibrate(tuple(revised)), price_version=price_version))
    _validate(result, price_version, full=True)
    return result
