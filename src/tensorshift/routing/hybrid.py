"""Pure R03 choices for one new arrival on the isolated simulated catalog."""

import json
from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from pathlib import Path
from typing import Any

from tensorshift.forecasting.estimator import HORIZON, Context, Forecast, Signal, issue
from tensorshift.forecasting.score import reconcile
from tensorshift.hardware import Reading, Target, guard
from tensorshift.hardware.energy import Interval, comparable

type Calibration = dict[tuple[str, str], tuple[int, int]]

GIB = 1 << 30
MAC = Context("mac", "unified")
POLICIES = ("local", "api_only", "reactive", "predictive")
DWELL_S = 30


@dataclass(frozen=True)
class Choice:
    target_id: str | None
    since: int | None
    reason: str
    excluded: tuple[tuple[str, str], ...] = ()
    ranked: tuple[str, ...] = ()
    energy_comparable: bool = False


def _pressure(f: Forecast | None, now: int, since: int | None) -> int | None:
    """Track the start of pressure across arrivals, without bypassing admission."""
    if (
        f is None
        or not f.fresh(now)
        or f.context != MAC
        or f.horizon_end != f.issued_at + HORIZON
        or f.peak_queue is None
        or f.min_headroom_bytes is None
        or f.spend_nusd is None
        or any(
            s.available_at > f.issued_at or s.observed_at > f.issued_at
            for s in f.features
        )
    ):
        return None
    if since is None or since > now:
        risk = (
            f.peak_queue >= 8
            or f.min_headroom_bytes < 2 * GIB
            or f.spend_nusd >= 600_000_000
        )
        return now if risk else None
    recovered = (
        f.peak_queue <= 5
        and f.min_headroom_bytes >= 3 * GIB
        and f.spend_nusd <= 500_000_000
    )
    return None if recovered and now - since >= DWELL_S else since


def decide(
    policy: str,
    targets: tuple[Target, ...],
    readings: dict[str, Reading],
    forecast: Forecast | None,
    *,
    now: int,
    privacy: str,
    budget_nusd: int,
    stratum: str,
    calibration: Calibration,
    since: int | None = None,
    energy_cap_j: float | None = None,
    energy: dict[str, Interval] | None = None,
) -> Choice:
    """Scores use flat synthetic per-attempt costs, including every failed attempt."""
    if policy not in POLICIES or len({t.target_id for t in targets}) != len(targets):
        raise ValueError("Unsupported policy or duplicate profile")
    excluded = {}
    scores = {}
    for target in targets:
        key = target.target_id
        sample = readings.get(key)
        reason = guard(
            target,
            sample,
            now=now,
            privacy=privacy,
            allow_external=privacy == "allowed",
            budget_nusd=budget_nusd,
            remaining_ms=10_000,
            energy_cap_j=energy_cap_j,
        )
        if reason is None:
            if target.runtime != "emulator" or (
                target.profile_version,
                target.price_version,
            ) != (MAC.profile, MAC.price):
                reason = "incompatible"
            elif (policy == "local" and target.external) or (
                policy == "api_only" and target.kind != "api"
            ):
                reason = "policy"
        attempts, successes = calibration.get((key, stratum), (0, 0))
        if reason is None and (
            type(attempts) is not int
            or type(successes) is not int
            or attempts < 100
            or not 0 < successes <= attempts
            or 10 * successes < 9 * attempts
        ):
            reason = "calibration"
        if reason:
            excluded[key] = reason
            continue
        assert target.quote_nusd is not None
        assert sample and sample.wait_ms is not None and sample.service_ms is not None
        scores[key] = (
            Fraction(target.quote_nusd * attempts, successes),
            sample.wait_ms + sample.service_ms,
            successes,
        )
    # Forecast pressure can redirect only when some alternative is already eligible.
    state = _pressure(forecast, now, since) if policy == "predictive" else None
    redirected = state is not None and "mac" in scores and len(scores) > 1
    if redirected:
        del scores["mac"]
        excluded["mac"] = "forecast_pressure"
    if not scores:
        return Choice(None, state, "no_route", tuple(sorted(excluded.items())))
    meters = energy or {}
    consistent = comparable(tuple(meters.get(key) for key in scores))

    def order(key: str) -> tuple[Fraction, float, float, str]:
        cost, latency, wins = scores[key]
        joules = 0.0
        if consistent:
            total = meters[key].joules
            assert total is not None
            joules = total / wins
        return cost, joules, latency, key

    ranked = tuple(sorted(scores, key=order))
    reason = (
        "forecast_pressure"
        if redirected
        else ("reactive" if policy == "predictive" else policy)
    )
    return Choice(
        ranked[0], state, reason, tuple(sorted(excluded.items())), ranked, consistent
    )


def example() -> tuple[tuple[Target, ...], dict[str, Reading], Forecast, Calibration]:
    """Synthetic MacBook at 78% accelerator utilization, with a growing queue."""
    now = 1767268800
    targets = (
        Target(
            "mac",
            "apple_silicon",
            "host",
            "fixture-v1",
            3_000_000,
            requirements=(("unified", GIB),),
            quality=0.95,
            energy_scope="host",
            energy_bound_j=35,
        ),
        Target(
            "gpu",
            "nvidia",
            "remote",
            "fixture-v1",
            6_000_000,
            requirements=(("gpu-vram", GIB),),
            quality=0.95,
            allowlisted=True,
            energy_scope="gpu",
            energy_bound_j=25,
        ),
        Target(
            "api",
            "api",
            "provider",
            "opaque-v1",
            10_000_000,
            quality=0.95,
            allowlisted=True,
        ),
    )
    readings = {
        "mac": Reading(
            "mac",
            now,
            now,
            5,
            1,
            2250,
            450,
            memory=(("unified", 3 * GIB),),
            utilization=(("accelerator", 0.78),),
        ),
        "gpu": Reading("gpu", now, now, 0, 0, 0, 200, memory=(("gpu-vram", 8 * GIB),)),
        "api": Reading("api", now, now, 0, 0, 0, 100),
    }
    history = tuple(
        Signal(t, t, 1 + 2 * i, (8 - i) * GIB // 2, 8, 6, 24_000_000, 450, MAC)
        for i, t in enumerate((now - 30, now - 15, now))
    )
    calibration = {(t.target_id, "single"): (1000, 970) for t in targets}
    return targets, readings, issue(history, now, MAC), calibration


def _decisions(
    targets: tuple[Target, ...],
    readings: dict[str, Reading],
    forecast: Forecast,
    calibration: Calibration,
) -> dict[str, Any]:
    rows = {}
    for label, arm, privacy, offset, cap, energy in (
        ("served", "reactive", "allowed", 0, 20_000_000, None),
        ("shadow", "predictive", "allowed", 0, 20_000_000, None),
        ("private", "predictive", "local_only", 0, 20_000_000, None),
        ("stale", "predictive", "allowed", 31, 20_000_000, None),
        ("energy_cap", "predictive", "allowed", 0, 20_000_000, 30.0),
        ("no_fit", "predictive", "allowed", 0, 1, None),
    ):
        now = forecast.issued_at + offset
        samples = {
            k: replace(v, observed_at=now, available_at=now)
            for k, v in readings.items()
        }
        result = decide(
            arm,
            targets,
            samples,
            forecast,
            now=now,
            privacy=privacy,
            budget_nusd=cap,
            stratum="single",
            calibration=calibration,
            energy_cap_j=energy,
        )
        rows[label] = {
            "policy": arm,
            "privacy": privacy,
            "now": now,
            "budget_nusd": cap,
            "energy_cap_j": energy,
            "forecast_fresh": forecast.fresh(now),
            "forecast_id": forecast.forecast_id,
            **asdict(result),
        }
    return rows


def replay(record: dict[str, Any]) -> dict[str, Any]:
    """Replay only the serialized decision inputs. No future measurements are read."""
    targets = tuple(
        Target(
            **(
                r
                | {
                    "requirements": tuple(map(tuple, r["requirements"])),
                    "tasks": tuple(r["tasks"]),
                }
            )
        )
        for r in record["targets"]
    )
    readings = {
        key: Reading(
            **(
                row
                | {
                    "memory": tuple(map(tuple, row["memory"])),
                    "utilization": tuple(map(tuple, row["utilization"])),
                    "reflected": tuple(row["reflected"]),
                }
            )
        )
        for key, row in record["readings"].items()
    }
    frozen = record["issued"]
    context = Context(**frozen["context"])
    history = tuple(
        Signal(**(v | {"context": Context(**v["context"])})) for v in frozen["features"]
    )
    projection = issue(
        history, frozen["issued_at"], context, estimator=frozen["estimator"]
    )
    if json.loads(json.dumps(asdict(projection))) != frozen:
        raise ValueError("Inconsistent forecast snapshot")
    calibration = {(key, "single"): (n, wins) for key, n, wins in record["calibration"]}
    return _decisions(targets, readings, projection, calibration)


def demonstration() -> dict[str, Any]:
    """Compare passive decisions before opening an independent later simulation."""
    targets, readings, projection, calibration = example()
    frozen = {
        "targets": [asdict(target) for target in targets],
        "readings": {k: asdict(v) for k, v in readings.items()},
        "issued": asdict(projection),
        "calibration": [[k, *calibration[k, "single"]] for k in sorted(readings)],
    }
    decisions = _decisions(targets, readings, projection, calibration)
    if replay(json.loads(json.dumps(frozen))) != decisions:
        raise ValueError("Decision replay mismatch")
    # The control trace follows its original allocation. A proposal sends nothing.
    future = []
    last = 5
    for i in range(1, 21):
        t = projection.issued_at + i * 15
        queue = max(0, 11 - 2 * abs(i - 3))
        arrivals = 8
        future.append(
            Signal(
                t,
                t,
                queue,
                (17 - queue) * GIB // 4,
                arrivals,
                arrivals + last - queue,
                3_000_000 * arrivals,
                450,
                MAC,
            )
        )
        last = queue
    actual = reconcile(projection, future, projection.horizon_end)
    return {
        "evidence": "Separate synthetic MacBook example. Prices, calibration and 78% utilization are fixtures.",
        "mode": "Offline decision replay. Served is the unchanged reactive simulation.",
        "inputs": frozen,
        "decisions": decisions,
        "replay_matches": True,
        "shadow_calls": 0,
        "shadow_reservations": 0,
        "external_sends": 0,
        "later_unchanged_control": actual,
        "unobserved_alternatives": "unknown",
    }


if __name__ == "__main__":
    path = Path("reports/predictive-v1/shadow.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(demonstration(), indent=2, allow_nan=False) + "\n")
