"""R04 uses no provider or persistent state."""

from dataclasses import replace

import pytest

from tensorshift.evaluation.predictive import (
    CATALOG,
    CONTEXT,
    GIB,
    TARGETS,
    Arrival,
    headroom,
    observed,
)
from tensorshift.forecasting.estimator import Signal
from tensorshift.forecasting.score import METRICS, reconcile
from tensorshift.research_v2.controller import State, selective, usable
from tensorshift.research_v2.forecast import FLOW, MODELS, Bucket, predict
from tensorshift.research_v2.scoring import GRID, episodes
from tensorshift.research_v2.simulation import simulate
from tensorshift.research_v2.workload import Trace, development
from tensorshift.routing.hybrid import decide

FIT = {(k, s): (1000, 970) for k in CATALOG for s in ("single", "multi")}


def feature(t, offered=42):
    return Bucket(
        Signal(t, t, 0, 6 * GIB, 15, 15, 15_000_000, 550, CONTEXT),
        offered,
        offered,
        5,
        0,
        offered - 15,
    )


def forecast():
    return predict([feature(t) for t in (30, 45, 60)], 60, FLOW[0], "test").prediction


def test_capacity_and_memory_at_empty_origin():
    f = forecast()
    assert f.peak_queue == 9
    assert f.min_headroom_bytes == headroom(10)
    assert f.queue_breach_s == f.memory_breach_s == 15
    assert (
        predict(
            [feature(t, 15) for t in (30, 45, 60)], 60, FLOW[0], "test"
        ).prediction.peak_queue
        == 0
    )
    # Lower admissions under diversion are not faster completions.
    assert f.features[-1].completions == 15


@pytest.mark.parametrize("model", MODELS)
def test_future_and_late_corrections_never_rewrite_the_past(model):
    history = [feature(t) for t in (30, 45, 60)]
    early = predict(history, 60, model, "test")
    late = replace(feature(60, 15), signal=replace(feature(60).signal, available_at=62))
    assert predict([*history, late, feature(75, 90)], 60, model, "test") == early
    assert predict([*history, late], 62, model, "test").buckets[-1] == late
    assert predict(history, 91, model, "test").prediction.reason == "stale"
    assert not usable(early.prediction, 90001)
    assert usable(early.prediction, 90000)
    for field in ("queue", "headroom_bytes", "spend_nusd"):
        gap = replace(history[-1], signal=replace(history[-1].signal, **{field: None}))
        assert (
            predict([*history[:-1], gap], 60, model, "test").prediction.reason
            == "missing_signal"
        )


def test_reconcile_intervention_and_late_receipt():
    f = forecast()
    future = [feature(t).signal for t in range(75, 361, 15)]
    missing = replace(future[0], spend_nusd=None)
    delayed = replace(future[0], available_at=365)
    data = [missing, *future[1:], delayed]
    row = reconcile(f, data, 360)
    assert (
        row["pending_receipt"]
        and not row["eligible"]["spend"]
        and row["eligible"]["queue"]
    )
    assert row["observed"]["spend"] is None
    assert reconcile(f, data, 365, version=2)["observed"]["spend"] == 300_000_000
    changed = reconcile(f, data, 365, intervened=METRICS)
    assert (
        not any(changed["eligible"].values())
        and changed["observed"]["spend"] == 300_000_000
    )


def action(
    f,
    ms=61000,
    wait=4400,
    privacy="allowed",
    budget=4_000_000,
    state=State(),
    disabled=False,
    energy=None,
    rate=4,
):
    from collections import deque

    readings = {k: observed(k, ms // 1000, ms, deque()) for k in CATALOG}
    readings["mac"] = replace(readings["mac"], wait_ms=wait)
    base = decide(
        "reactive",
        TARGETS,
        readings,
        None,
        now=ms // 1000,
        privacy=privacy,
        budget_nusd=budget,
        stratum="single",
        calibration=FIT,
        energy_cap_j=energy,
    )
    return selective(
        base, readings["mac"], state, ms, rate, "single", FIT, f, disabled=disabled
    )


def test_guards_dwell_recovery_and_fallback():
    f = forecast()
    moved = action(f)
    assert moved.target == "gpu" and moved.benefit_nusd > moved.incremental_nusd
    assert action(f, ms=62999, state=moved.state).reason == "rate_limit"
    assert action(f, ms=63000, state=moved.state).target == "gpu"
    low = action(f, ms=62000, wait=0, state=moved.state)
    assert low.target == "mac" and low.transition == "dwell"
    assert action(f, ms=63000, wait=0, state=low.state).transition == "recovered"
    assert action(f, privacy="local_only").target == "mac"
    assert action(f, privacy="local_only", wait=4451).target is None
    assert action(f, budget=1_000_000).target == "mac"
    assert action(f, budget=0).target is None
    assert action(f, energy=100).target is None
    assert action(f, ms=90001).reason == "reactive_fallback"
    assert action(None).target == "mac"
    assert action(f, rate=2.5, disabled=True).target == "mac"
    assert action(f, rate=2.5).target == "gpu"
    assert action(replace(f, queue_breach_s=0)).reason == "reactive_fallback"
    spend_only = replace(
        f,
        queue_breach_s=None,
        memory_breach_s=None,
        peak_queue=0,
        min_headroom_bytes=6 * GIB,
        spend_nusd=900_000_000,
    )
    assert action(spend_only, rate=2.5).target == "mac"


def test_no_current_breach_as_early_credit():
    q = tuple(8 if t in (150, 165, 210, 540) else 0 for t in range(15, 901, 15))
    rows = [
        dict(
            origin=t,
            current=q[t // 15 - 1],
            eligible={"queue": t != 90},
            predicted_breach_s={
                "queue": 15 if t in (60, 75, 150, 180, 210, 585, 600) else None
            },
        )
        for t in GRID
    ]
    stats = episodes(q, rows)
    assert stats["events"] == 2 and stats["hits"] == 1 and stats["leads_s"] == [90]
    assert stats["false_alarms"] == 2 and stats["missing"] == 1


def test_changed_future_and_hidden_difficulty_cannot_change_choices():
    jobs = tuple(
        Arrival(str(i), i * 250, "single", "allowed", 20, 94) for i in range(1, 501)
    )

    def execute(jobs, arm):
        log = []
        result = simulate(
            Trace("steady", 0, 10, 1_000_000, jobs, "fixture"),
            arm,
            FIT,
            (FLOW[0],),
            lambda name, r: log.append((name, r)),
        )
        return log, result

    log, actual = execute(jobs, "v2")
    other, _ = execute((*jobs[:340], replace(jobs[400], at_ms=90001)), "v2")
    assert [r for n, r in log if n == "jobs" and r["ms"] <= 85000] == [
        r for n, r in other if n == "jobs" and r["ms"] <= 85000
    ]
    assert [
        r for n, r in log if n == "issued" and r["prediction"]["issued_at"] <= 1000085
    ] == [
        r for n, r in other if n == "issued" and r["prediction"]["issued_at"] <= 1000085
    ]
    noisy, _ = execute(tuple(replace(j, difficulty=0) for j in jobs), "v2")
    assert [r["target"] for n, r in log if n == "jobs"] == [
        r["target"] for n, r in noisy if n == "jobs"
    ]
    assert len(actual.outcomes) == 56
    assert any(r["intervened"] for r in actual.outcomes)
    assert actual.cohorts[0]["submitted"] == 500
    assert sum(r["period"] == "primary" for r in actual.outcomes) == 37
    shadow, control = execute(jobs, "shadow")
    _, reactive = execute(jobs, "reactive")
    assert control.audit["trajectory"] == reactive.audit["trajectory"]
    assert control.cohorts[0]["known_nusd"] == reactive.cohorts[0]["known_nusd"]
    assert sum(n == "jobs" for n, r in shadow) == 500


def test_chronological_development_partitions():
    calibration, validation = development()
    assert max(t.epoch + 1200 for t in calibration) < min(t.epoch for t in validation)
    assert len({t.seed for t in calibration + validation}) == 15
    assert all(
        0 < j.at_ms <= 900000 and j.case_id.startswith("R04-8")
        for t in validation
        for j in t.jobs
    )
    assert len({j.case_id for t in validation for j in t.jobs}) == sum(
        len(t.jobs) for t in validation
    )


def test_lock_drift_stops_before_materializing_final(tmp_path, monkeypatch):
    from tensorshift.research_v2 import study

    monkeypatch.setattr(study, "held_out", lambda _: pytest.fail("Test data opened"))
    monkeypatch.setattr(study, "snapshot", lambda: b"source drift")
    monkeypatch.setattr(study, "POLICY", tmp_path)
    (tmp_path / "source.zip").write_bytes(b"frozen")
    with pytest.raises(ValueError, match="drift"):
        study.final(tmp_path / "unused")
    assert not (tmp_path / "unused").exists()


def test_roster_frozen_size_and_digest():
    from tensorshift.research_v2.paired import ARMS, PROFILES
    from tensorshift.research_v2.study import roster

    traces = [
        dict(profile=p, repeat=0, arrivals_digest=p, submitted=1) for p in PROFILES
    ]
    runs = [dict(t, stratum="all") for t in traces for _ in range(4 * len(ARMS))]
    with pytest.raises(ValueError, match="roster"):
        roster(traces, runs, 2)
    runs[0]["arrivals_digest"] = "other"
    with pytest.raises(ValueError, match="manifest"):
        roster(traces, runs, 1)


def test_tie_break_and_selection():
    from tensorshift.research_v2.scoring import _aggregate, select

    def score(a, b):
        return _aggregate(
            [
                dict(
                    events=1,
                    hits=1,
                    misses=0,
                    false_alarms=0,
                    missing=0,
                    unknown_onset_samples=0,
                    spike_hits=0,
                    spike_events=0,
                    leads_s=[t],
                )
                for t in (a, b)
            ]
        )

    table = {FLOW[0]: score(30, 75), FLOW[1]: score(45, 60)}
    assert select({"episodes": {"all": table}}) == FLOW[0]
    table[FLOW[1]] = score(45, 75)
    assert select({"episodes": {"all": table}}) == FLOW[1]


def test_warmup_and_right_closed_origin():
    cases = tuple(
        Arrival(str(i), ms, "multi", "allowed", 20, 42)
        for i, ms in enumerate((60000, 60001, 900000))
    )
    trace = Trace("burst", 0, 10, 1_000_000, cases, "clock")
    for arm in ("v2", "disabled"):
        events = []
        r = simulate(
            trace,
            arm,
            FIT,
            (FLOW[0],),
            lambda n, row: events.append(row) if n == "jobs" else None,
        )
        assert (
            events[0]["forecast"] is None and events[0]["reason"] == "reactive_fallback"
        )
        if arm == "v2":
            assert events[1]["forecast"] is not None
            assert (
                next(w for w in r.outcomes if w["origin"] == 600)["observed"]["spend"]
                == 1_000_000
            )
