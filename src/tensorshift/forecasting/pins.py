"""Atomically pin an R03 offline selector and estimator. Serving is unaffected."""

import argparse
import fcntl
import hashlib
import json
import os
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from .estimator import ESTIMATORS, Context, Forecast, Signal, issue


@dataclass(frozen=True)
class Pin:
    policy: str
    estimator: str

    def __post_init__(self) -> None:
        if (
            self.policy not in ("reactive", "predictive")
            or self.estimator not in ESTIMATORS
        ):
            raise ValueError("Unsupported R03 revision")

    def forecast(
        self, signals: Sequence[Signal], now: int, context: Context
    ) -> Forecast:
        return issue(signals, now, context, estimator=self.estimator)

    def for_routing(self, forecast: Forecast | None, now: int) -> Forecast | None:
        if (
            self.policy == "predictive"
            and forecast
            and forecast.estimator == self.estimator
            and forecast.fresh(now)
        ):
            return forecast
        return None


def _unique(items: list[tuple[str, Any]]) -> dict[str, Any]:
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("Duplicate pin field")
    return data


def _checksum(state: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def _load(path: Path) -> tuple[Pin, Pin | None]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
        checksum = data.pop("sha256")
        if (
            data.keys() != {"version", "current", "previous"}
            or data["version"] != "r03-v1"
            or _checksum(data) != checksum
        ):
            raise ValueError("Invalid pin")
        return Pin(**data["current"]), None if data["previous"] is None else Pin(
            **data["previous"]
        )
    except (AttributeError, TypeError, KeyError, ValueError, RecursionError) as exc:
        raise ValueError("Invalid R03 pin file") from exc


def read(path: Path) -> Pin:
    return _load(path)[0]


def _change(path: Path, revision: Pin | None) -> Pin:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_name(path.name + ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current, previous = _load(path) if path.exists() else (None, None)
        if revision is None:
            if previous is None:
                raise ValueError("No previous pin")
            # Consume rollback so a duplicate command cannot revive the rejected pair.
            revision, current = previous, None
        elif revision == current:
            return revision
        state = {
            "version": "r03-v1",
            "current": asdict(revision),
            "previous": asdict(current) if current else None,
        }
        state["sha256"] = _checksum(state)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            try:
                handle.write(json.dumps(state, sort_keys=True, indent=2).encode())
                handle.flush()
                os.fsync(handle.fileno())
                os.replace(temporary, path)
                directory = os.open(path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            finally:
                temporary.unlink(missing_ok=True)
        return revision


def pin(path: Path, revision: Pin) -> Pin:
    return _change(path, revision)


def rollback(path: Path) -> Pin:
    return _change(path, None)


def preview(revision: Pin) -> dict[str, object]:
    """Exercise the real selector on the 78% utilization fixture, without I/O."""
    from tensorshift.routing.hybrid import decide, example

    targets, readings, fixture, calibration = example()
    now = fixture.issued_at
    forecast = revision.forecast(fixture.features, now, fixture.context)

    def choose(
        privacy: str, *, budget: int = 20_000_000, stale: bool = False
    ) -> str | None:
        decision_at = now + 31 if stale else now
        # Current readings stay fresh when only the forecast stream is interrupted.
        current = {
            key: replace(sample, observed_at=decision_at, available_at=decision_at)
            for key, sample in readings.items()
        }
        signal = revision.for_routing(forecast, decision_at)
        return decide(
            revision.policy,
            targets,
            current,
            signal,
            now=decision_at,
            privacy=privacy,
            budget_nusd=budget,
            stratum="single",
            calibration=calibration,
        ).target_id

    return {
        "peak_queue": forecast.peak_queue,
        "allowed": choose("allowed"),
        "private": choose("local_only"),
        "stale": choose("allowed", stale=True),
        "no_credit": choose("allowed", budget=0),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--pin", nargs=2, metavar=("POLICY", "ESTIMATOR"))
    actions.add_argument("--rollback", action="store_true")
    actions.add_argument("--show", action="store_true")
    actions.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    try:
        if args.pin:
            active = pin(args.file, Pin(*args.pin))
        elif args.rollback:
            active = rollback(args.file)
        else:
            active = read(args.file)
        row: dict[str, object] = {"scope": "offline", "current": asdict(active)}
        if args.preview:
            row["simulated"] = preview(active)
        print(json.dumps(row, sort_keys=True))
        return 0
    except (OSError, ValueError):
        print(
            "Offline revision unavailable. Inspect the pin and its previous revision."
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
