"""Only synthetic calibration fixtures. No access to held-out inputs or labels."""

import json
import os
from dataclasses import FrozenInstanceError, asdict, replace

import pytest

from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.routing.adaptive import (
    Observation,
    calibrate,
    rank,
    read_snapshot,
    revalue,
    rollback,
    wilson,
    write_snapshot,
)
from tensorshift.services.dispatcher import dispatch


def cohort(n=100, a=96, b=99, stratum="single"):
    return tuple(
        Observation(
            f"{stratum}-{i}",
            stratum,
            backend,
            backend + "-v1",
            i < passed,
            price,
            latency,
        )
        for i in range(n)
        for backend, passed, price, latency in (
            ("mock-a", a, 3_000_000, 50),
            ("mock-b", b, 10_000_000, 40),
        )
    )


def test_calibration_interface():
    row = cohort(1)[0]
    with pytest.raises(FrozenInstanceError):
        row.elapsed_ms = 30
    unknown = replace(row, success=None, cost_nusd=None)
    assert unknown.success is None and unknown.cost_nusd is None
    for changes in (
        {"case_id": " "},
        {"revision": "mock-a-v2"},
        {"backend": "mock-b"},
        {"cost_nusd": -1},
        {"cost_nusd": True},
        {"elapsed_ms": -1},
        {"success": 1},
        {"stratum": "other"},
    ):
        with pytest.raises(ValueError):
            replace(row, **changes)


def test_cold_start_99():
    class Forbidden(Mock):
        def capabilities(self):
            return replace(super().capabilities(), permitted=False)

    snapshot = calibrate(cohort(99))
    for group in ("single", None, "untrusted"):
        r = rank(snapshot, group)
        assert r.ranked == ("mock-b",) and not r.fallback
        for b, calls in ((Forbidden("mock-b"), 0), (Mock("mock-b", "invalid"), 1)):
            a = Mock("mock-a")
            result = dispatch(
                Request("Synthetic"),
                (a, b),
                policy="adaptive",
                ranked=r.ranked,
                fallback=r.fallback,
            )
            assert not a.calls and b.calls == calls
            assert result.status == ("schema" if calls else "no_route")


def test_wilson_boundary():
    assert wilson(94, 100) < 0.9 <= wilson(95, 100)
    assert wilson(96, 100) == pytest.approx(0.9138471026288194)
    for passed, expected in [(94, ("mock-b",)), (95, ("mock-a", "mock-b"))]:
        assert rank(calibrate(cohort(a=passed)), "single").ranked == expected
    snapshot = calibrate(cohort() + cohort(stratum="multi", a=94))
    single = rank(snapshot, "single")
    assert single.fallback and single.ranked == ("mock-a", "mock-b")
    assert single.scores[0].spend_nusd == 300_000_000
    assert single.scores[0].cost_per_success_nusd == 300_000_000 / 96
    assert single.scores[1].cost_per_success_nusd == 1_000_000_000 / 99
    assert rank(snapshot, "multi").ranked == ("mock-b",)
    assert not rank(calibrate(cohort(a=94, b=94)), "single").ranked
    assert "single-1" not in json.dumps(asdict(snapshot), allow_nan=False)
    json.dumps(asdict(single), allow_nan=False)


def test_matching_and_no_quality_reentry():
    rows = cohort(b=94)
    assert not rank(calibrate(rows[1:]), "single").ranked
    assert not rank(calibrate(rows), None).ranked
    with pytest.raises(ValueError, match="Duplicate"):
        calibrate(rows + (rows[0],))
    with pytest.raises(ValueError, match="strata"):
        calibrate(rows + (replace(rows[0], stratum="multi"),))
    shifted = tuple(
        replace(r, case_id="unmatched-" + r.case_id) if r.backend == "mock-a" else r
        for r in cohort()
    )
    proposal = rank(calibrate(shifted), "single")
    assert proposal.ranked == ("mock-b",) and not proposal.fallback
    assert proposal.scores[0].matched == 0
    assert calibrate(rows) == calibrate(tuple(reversed(rows)))


def test_rank_ties_and_nearest_rank_p95():
    latency = tuple(replace(r, cost_nusd=100) for r in cohort(a=100, b=100))
    assert rank(calibrate(latency), "single").ranked == ("mock-b", "mock-a")
    five_spikes = tuple(
        replace(r, elapsed_ms=(80 if i < 10 else 40)) for i, r in enumerate(latency)
    )
    proposal = rank(calibrate(five_spikes), "single")
    assert [s.p95_ms for s in proposal.scores] == [40, 40]
    assert proposal.ranked == ("mock-a", "mock-b")
    no_success = rank(calibrate(cohort(a=0)), "single")
    assert no_success.scores[0].cost_per_success_nusd is None


def test_atomic_rollback_and_hard_filters(tmp_path, monkeypatch):
    prior = calibrate(cohort() + cohort(stratum="multi", a=94))
    current = calibrate(cohort(a=93) + cohort(stratum="multi"))
    path = tmp_path / "experiment.json"
    write_snapshot(path, prior)
    with pytest.raises(ValueError, match="No previous"):
        rollback(path)
    write_snapshot(path, current)
    write_snapshot(path, current)
    assert read_snapshot(path) == current

    def fail_rename(before, after):
        raise OSError("Interrupted rename")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", fail_rename)
        with pytest.raises(OSError):
            rollback(path)
        assert read_snapshot(path) == current
    assert rollback(path) == prior == read_snapshot(path)
    r = rank(read_snapshot(path), "single")

    class Remote(Mock):
        def capabilities(self):
            return replace(super().capabilities(), external=True)

    a, b = Remote("mock-a"), Mock("mock-b")
    result = dispatch(
        Request("Order TS-101 contains one notebook. Total USD 12.50."),
        (a, b),
        policy="adaptive",
        ranked=r.ranked,
        fallback=r.fallback,
    )
    assert result.status == "succeeded" and a.calls == 0 and b.calls == 1
    assert ("mock-a", "privacy") in result.decisions[0].excluded


def test_incomplete_or_stale_snapshot(tmp_path):
    cases = cohort() + cohort(stratum="multi")
    accepted = calibrate(cases)
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(asdict(accepted)))
    assert read_snapshot(path) == accepted
    for changes in ({"success": None}, {"cost_nusd": None}):
        partial = calibrate((replace(cases[0], **changes), *cases[1:]))
        proposal = rank(partial, "single")
        assert proposal.ranked == ("mock-b",) and not proposal.fallback
        assert proposal.scores[0].cost_per_success_nusd is None
        with pytest.raises(ValueError, match="Incomplete"):
            write_snapshot(path, partial)
        assert read_snapshot(path) == accepted
    for key in (
        "policy_version",
        "dataset_version",
        "validator_version",
        "prompt_version",
        "parser_version",
        "decoding",
        "price_version",
        "snapshot_id",
    ):
        bad = replace(accepted, **{key: "unknown-v2"})
        path.write_text(json.dumps(asdict(bad)))
        with pytest.raises(ValueError):
            rank(bad, "single")
        with pytest.raises(ValueError):
            read_snapshot(path)
    path.write_text('{"scores":[],"scores":[]}')
    with pytest.raises(ValueError):
        read_snapshot(path)


def test_revalue_only_complete_observed_usage():
    rows = cohort() + cohort(stratum="multi")
    units = {(r.case_id, r.backend): 1 for r in rows}
    prices = {"mock-a": 11_000_000, "mock-b": 10_000_000}
    revised = revalue(rows, units, prices, price_version="mock-price-v2")
    with pytest.raises(ValueError):
        rank(revised, "single")
    assert rank(revised, "single", price_version="mock-price-v2").ranked[0] == "mock-b"
    with pytest.raises(ValueError):
        revalue(rows, units, prices, price_version="mock-price-v1")
    units.popitem()
    with pytest.raises(ValueError):
        revalue(rows, units, prices, price_version="mock-price-v2")
