"""Protect historical counts, the clock boundary and the relaxed capacity bound."""

import json
from collections import Counter
from itertools import combinations, combinations_with_replacement
from pathlib import Path
from runpy import run_path

import pytest

ARCHIVE = Path(__file__).resolve().parents[1] / "reports" / "predictive-v2"
AUDIT = run_path(str(ARCHIVE / "diagnose_v1.py"))


def test_archived_development_audit() -> None:
    result = AUDIT["diagnose"]()
    assert result == json.loads((ARCHIVE / "diagnosis.json").read_text())
    assert result["r02"]["test"]["trend-v1"]["counts"]["current_tp"] == 3
    assert result["r02"]["test"]["trend-v1"]["counts"]["below_tp"] == 0
    pressure = result["pressure"].values()
    assert sum(sum(p["diversions"].values()) for p in pressure) == 10_997
    assert sum(p["diversions"]["recovered"] for p in pressure) == 5_328
    assert sum(p["diversions"]["between"] for p in pressure) == 30
    for name in ("burst", "steady", "overload"):
        r = result["counts"][name]["reactive"]
        assert r["mac_capacity_bound"] == r["mac"]
        assert (
            result["economics"][name]["min_spend_at_reactive_attempts_nusd"]
            == r["spend_nusd"]
        )


def test_dwell_uses_whole_seconds_and_boundary_precedes_sample() -> None:
    stats = {k: Counter() for k in ("state", "entries", "diversions")}
    fc = dict(
        reason=None, peak_queue=5, min_headroom_bytes=3 << 30, spend_nusd=500_000_000
    )
    issued = {
        ("run", "on"): dict(fc, peak_queue=8, issued_at=45, valid_until=75),
        ("run", "off"): dict(fc, issued_at=60, valid_until=90),
    }
    redirect = dict(
        run="run",
        private=False,
        reason="forecast_pressure",
        reactive_at_decision="mac",
        target="gpu",
    )
    jobs = [
        dict(redirect, ms=45_999, forecast="on"),
        dict(redirect, ms=60_000, forecast="on"),
        dict(redirect, ms=74_999, forecast="off"),
        dict(redirect, ms=75_000, forecast="off", reason="reactive", target="mac"),
    ]
    AUDIT["controller"](jobs, issued, 0, stats)
    assert stats["state"]["min_exit_ms"] == 29_001
    assert stats["diversions"]["recovered"] == 1
    jobs[1]["forecast"] = "off"
    with pytest.raises(ValueError, match="Archive issue alignment"):
        AUDIT["controller"](jobs, issued, 0, stats)


def test_capacity_bound_matches_exhaustive_fifo_search() -> None:
    def feasible(arrivals: tuple[int, ...]) -> bool:
        tail = 0
        for ms in arrivals:
            tail = max(tail, ms) + 2_500
            if tail - ms > 5_000:
                return False
        return True

    for stream in combinations_with_replacement((1, 1500, 2501, 5_000), 6):
        max_admitted = max(
            n for n in range(7) if any(map(feasible, combinations(stream, n)))
        )
        assert (
            AUDIT["capacity_bound"]([{"ms": t} for t in stream], 2500) == max_admitted
        )
