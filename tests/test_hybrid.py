"""R03 decisions only. No fitted policy reads the controlled future."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from tensorshift.hardware.energy import integrate
from tensorshift.routing.hybrid import (
    GIB,
    POLICIES,
    decide,
    demonstration,
    example,
    replay,
)


def choose(policy="predictive", **changes):
    targets, readings, forecast, calibration = example()
    options = {
        "policy": policy,
        "targets": targets,
        "readings": readings,
        "forecast": forecast,
        "now": forecast.issued_at,
        "privacy": "allowed",
        "budget_nusd": 20_000_000,
        "stratum": "single",
        "calibration": calibration,
    }
    return decide(**(options | changes))


def test_demo_and_no_hidden_sends(monkeypatch):
    from tensorshift.adapters.mock import Mock
    from tensorshift.hardware.leases import Capacity
    from tensorshift.services import dispatcher
    from tensorshift.storage import Ledger

    def unexpected(*args, **kwargs):
        pytest.fail("Passive routing attempted execution")

    monkeypatch.setattr(Mock, "complete", unexpected)
    monkeypatch.setattr(Ledger, "reserve", unexpected)
    monkeypatch.setattr(Capacity, "reserve", unexpected)
    monkeypatch.setattr(dispatcher, "dispatch", unexpected)
    frozen = json.loads(Path("reports/predictive-v1/shadow.json").read_text())
    assert json.loads(json.dumps(demonstration())) == frozen
    rows = frozen["decisions"]
    assert rows["served"]["target_id"] == "mac"
    assert rows["shadow"]["target_id"] == "gpu"
    assert rows["private"]["target_id"] == rows["stale"]["target_id"] == "mac"
    assert rows["no_fit"]["target_id"] is None
    assert ["api", "energy_unknown"] in rows["energy_cap"]["excluded"]
    assert (
        frozen["shadow_calls"]
        == frozen["shadow_reservations"]
        == frozen["external_sends"]
        == 0
    )
    assert frozen["later_unchanged_control"]["observed"]["queue"] == 11
    frozen["later_unchanged_control"]["observed"]["queue"] = 0
    assert json.loads(json.dumps(replay(frozen["inputs"]))) == rows
    frozen["inputs"]["issued"]["peak_queue"] = 0
    with pytest.raises(ValueError):
        replay(frozen["inputs"])


def test_private_remote_gpu():
    _, sensors, _, _ = example()
    assert [choose(p).target_id for p in POLICIES] == ["mac", "api", "mac", "gpu"]
    assert [choose(p, privacy="local_only").target_id for p in POLICIES] == [
        "mac",
        None,
        "mac",
        "mac",
    ]
    del sensors["mac"]
    for policy in POLICIES:
        denied = choose(policy, readings=sensors, privacy="local_only")
        assert denied.target_id is None and ("gpu", "privacy") in denied.excluded


def test_stale_reactive():
    _, readings, f, _ = example()
    later = f.valid_until + 1
    latest = {
        k: replace(r, observed_at=later, available_at=later)
        for k, r in readings.items()
    }
    for privacy in ("allowed", "local_only"):
        params = dict(privacy=privacy, readings=latest, now=later, since=f.issued_at)
        assert choose(**params) == choose("reactive", **params)
    for absent in (
        None,
        replace(f, reason="stale"),
        replace(f, context=replace(f.context, pool="other")),
        replace(f, context=replace(f.context, price="other")),
        replace(f, issued_at=f.issued_at + 1),
        replace(f, features=(replace(f.features[0], available_at=f.issued_at + 5),)),
        replace(f, min_headroom_bytes=None),
    ):
        assert choose(forecast=absent) == choose("reactive")


def test_entry_recovery_and_dwell():
    _, _, f, _ = example()
    now = f.issued_at
    normal = replace(
        f, peak_queue=5, min_headroom_bytes=3 * GIB, spend_nusd=500_000_000
    )
    assert choose(forecast=normal).target_id == "mac"
    for trigger in (
        replace(normal, peak_queue=8),
        replace(normal, min_headroom_bytes=2 * GIB - 1),
        replace(normal, spend_nusd=600_000_000),
    ):
        started = choose(forecast=trigger)
        assert started.target_id == "gpu" and started.since == now
    assert choose(forecast=normal, since=now - 29).target_id == "gpu"
    recovered = choose(forecast=normal, since=now - 30)
    assert recovered.target_id == "mac" and recovered.since is None
    middle = replace(normal, peak_queue=6)
    assert choose(forecast=middle, since=now - 60).target_id == "gpu"
    assert choose(forecast=middle).target_id == "mac"
    assert (
        choose(forecast=middle, since=now - 10, privacy="local_only").target_id == "mac"
    )


def test_pressure_never_extends_eligibility():
    targets, sensors, f, calibration = example()
    assert choose(energy_cap_j=20).target_id is None
    assert choose(budget_nusd=5_000_000).target_id == "mac"
    assert choose(stratum="unseen").target_id is None
    assert choose(now=f.issued_at + 16).target_id is None
    for changes in (
        {"quality": 0.89},
        {"runtime": "online"},
        {"allowlisted": False},
        {"price_version": "stale"},
        {"quote_nusd": None},
    ):
        altered = (targets[0], replace(targets[1], **changes), targets[2])
        assert choose(targets=altered).target_id == "api"
    for counts in ((99, 99), (100, 89), (101, 0)):
        assert (
            choose(calibration=calibration | {("gpu", "single"): counts}).target_id
            == "api"
        )
    busy = replace(sensors["gpu"], service_ms=5001)
    assert choose(readings=sensors | {"gpu": busy}).target_id == "api"


def test_rank_by_cost_then_comparable_energy_then_latency_and_id():
    targets, sensors, _, calibration = example()
    equal = tuple(replace(t, quote_nusd=2_000_000) for t in targets)
    assert choose("reactive", targets=equal).target_id == "api"
    slower = calibration | {("api", "single"): (1000, 910)}
    assert choose("reactive", targets=equal, calibration=slower).target_id == "gpu"
    intervals = {
        t.target_id: integrate(
            ((0, i + 1), (1, i + 1)),
            source="test",
            scope="host",
            evidence="simulated",
            method="power_w",
            cadence_s=1,
        )
        for i, t in enumerate(targets)
    }
    ranked = choose("reactive", targets=equal, energy=intervals)
    assert ranked.target_id == "mac" and ranked.energy_comparable
    intervals["gpu"] = replace(intervals["gpu"], scope="gpu")
    omitted = choose("reactive", targets=equal, energy=intervals)
    assert omitted.target_id == "api" and not omitted.energy_comparable
    del intervals["gpu"]
    assert choose("reactive", targets=equal, energy=intervals) == omitted
    flat = {k: replace(v, service_ms=50, wait_ms=0) for k, v in sensors.items()}
    assert choose("reactive", targets=equal, readings=flat).ranked == (
        "api",
        "gpu",
        "mac",
    )
