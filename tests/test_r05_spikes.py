"""TS-084/085 tests use only hand-calculated or calibration trajectories."""

from copy import deepcopy
from dataclasses import replace

import pytest

from research.r05.spikes.audit import (
    episodes,
    ledger,
    matches,
    replay,
    verify_class,
)
from research.r05.spikes.design import (
    CALIBRATION,
    CONTROLS,
    GRID,
    ISSUES,
    VALIDATION,
    VARIANTS,
    pair,
)
from research.r05.spikes.forecast import forecast
from research.r05.spikes.inference import choose, compare, interval
from research.r05.spikes.score import attribute, evaluate, onsets, score
from research.r05.spikes.study import render, result
from research.r05.spikes.trajectory import prefixes, run
from tensorshift.evaluation.predictive import CONTEXT, Arrival, headroom
from tensorshift.forecasting.estimator import Signal
from tensorshift.research_v2.forecast import Bucket, predict
from tensorshift.research_v2.workload import Trace

MODELS = (*CONTROLS, *VARIANTS)
CANDIDATE = MODELS[-1]


def fixture(t, count=15):
    return Bucket(
        Signal(t, t, 0, headroom(0), count, count, 1_000_000 * count, 550, CONTEXT),
        count,
        count,
        0,
        0,
        0,
    )


@pytest.mark.parametrize("model", MODELS)
def test_no_schedule_or_delayed_correction_as_predictor(model):
    buckets = [fixture(t) for t in (15, 30, 45, 60)]
    now = forecast(buckets, 60, model)
    assert now.peak_queue == 0 and now.queue_breach_s is None
    if model in CONTROLS:
        assert now == predict(buckets, 60, model, "passive").prediction
    late = replace(
        fixture(60, 40), signal=replace(fixture(60, 40).signal, available_at=62)
    )
    assert forecast([late, *buckets, fixture(75, 90)], 60, model) == now
    assert forecast(buckets, 105, model).reason == "stale"
    assert (
        forecast(
            [
                *buckets[:-1],
                replace(
                    buckets[-1], signal=replace(buckets[-1].signal, spend_nusd=None)
                ),
            ],
            60,
            model,
        ).reason
        == "missing_signal"
    )
    if model in VARIANTS:
        with pytest.raises(ValueError, match="Ambiguous"):
            forecast(
                [*buckets, replace(buckets[-1], eligible=16, offered=16, denied=1)],
                60,
                model,
            )
        assert forecast(buckets[:-1], 60, model).reason == "stale"
        assert (
            forecast(
                [fixture(t, 40) for t in (15, 30, 45, 60)], 60, model
            ).queue_breach_s
            == 15
        )


def test_forecast_does_not_depend_on_future_traffic_or_clock_position():
    jobs = tuple(
        Arrival(str(i), i * 250, "single", "allowed", 20, 94) for i in range(1, 500)
    )
    trace = Trace("steady", 0, 10, 1_000_000, jobs, "fixture")
    before = run(trace, MODELS)
    after = run(replace(trace, jobs=jobs[:240]), MODELS)
    assert [r for r in before["issued"] if r["origin"] == 60] == [
        r for r in after["issued"] if r["origin"] == 60
    ]
    assert before["signals"][3]["offered"] == 60
    assert before["signals"][4] != after["signals"][4]
    early = forecast([fixture(t, 30) for t in (15, 30, 45, 60)], 60, CANDIDATE)
    late = forecast([fixture(t, 30) for t in (315, 330, 345, 360)], 360, CANDIDATE)
    assert early.queue_breach_s == late.queue_breach_s == 45
    assert early.min_headroom_bytes == late.min_headroom_bytes == headroom(10)


def test_separated_variates_and_reproducible_twins():
    prior, early = pair(CALIBRATION, 5, 0)
    later, twins = pair(VALIDATION, 0, 0)
    assert (
        prior["day"] < later["day"]
        and early["shock"].epoch + 1200 < twins["shock"].epoch
    )
    assert set(early["shock"].jobs).isdisjoint(twins["shock"].jobs)
    assert [j for j in twins["shock"].jobs if "-b-" in j.case_id] == list(
        twins["placebo"].jobs
    )
    assert all(
        later["change"] * 1000 < j.at_ms <= (later["change"] + later["duration"]) * 1000
        for j in twins["shock"].jobs
        if "-x-" in j.case_id
    )
    assert pair(VALIDATION, 0, 0) == (later, twins)
    with pytest.raises(ValueError):
        pair(VALIDATION, 0, 4)
    with pytest.raises(ValueError):
        choose([])


def test_first_match_cannot_be_repaired_and_clock_edges_count():
    q = {t: 8 if t in (150, 165, 210, 300, 900) else 0 for t in range(15, 1201, 15)}
    assert episodes(q) == onsets(q) == [150, 300, 900]

    def make(t):
        crossing = {
            60: 15,
            75: 75,
            150: 15,
            270: 60,
            300: 15,
            390: 15,
            420: 30,
            465: 30,
            600: None,
        }
        return dict(
            model="x",
            origin=t,
            reason="gap" if t == 90 else None,
            peak=8 if t in crossing else 0,
            cross=crossing.get(t),
        )

    rows = [make(t) for t in ISSUES]
    result = evaluate(q, rows, onsets(q), 75, 100)
    assert result == matches(dict(issued=rows), q, onsets(q), "x", 75, 175)
    assert result["pre"] == [60]
    assert result["false"] == [390, 465] and result["missing"] == 1
    assert result["matches"] == [
        dict(onset=150, first=60, lead=90, error=-75, accurate=False, reaction=0),
        dict(onset=300, first=270, lead=30, error=30, accurate=True, reaction=0),
        dict(onset=900, first=600, lead=300, error=None, accurate=False, reaction=None),
    ]
    assert attribute(120, 60, q, onsets(q), []) == 150
    assert attribute(120, 60, q, onsets(q), [180]) is None
    assert attribute(225, 90, q, onsets(q), []) is None
    with pytest.raises(ValueError, match="issue grid"):
        evaluate(q, rows[:-1], onsets(q), 75, 100)


@pytest.fixture(scope="module")
def calibrated():
    meta, traces = pair(CALIBRATION, 0, 0)
    records = {t: run(tr, MODELS) for t, tr in traces.items()}
    return meta, traces, records


def test_paired_prefix_failure(calibrated):
    meta, _, records = calibrated
    prefixes(meta, records)
    damaged = deepcopy(records)
    damaged["shock"]["issued"][0]["peak"] = 70
    with pytest.raises(ValueError, match="prefix"):
        prefixes(meta, damaged)


@pytest.mark.parametrize(
    "key",
    [
        "case",
        "ms",
        "stratum",
        "private",
        "target",
        "elapsed",
        "nusd",
        "timely",
        "remaining",
    ],
)
def test_dispatch_audit_negative_cases(calibrated, key):
    _, traces, records = calibrated
    tr = traces["shock"]
    raw = records["shock"]
    assert ledger(tr, raw)["submitted"] == len(tr.jobs)
    broken = raw | dict(jobs=[raw["jobs"][0] | {key: None}, *raw["jobs"][1:]])
    with pytest.raises(ValueError, match="dispatch"):
        ledger(tr, broken)


@pytest.mark.parametrize(
    "channel,field",
    [("signals", "offered"), ("issued", "feature_times"), ("outcomes", "observed")],
)
def test_bad_sensor_clock_or_target_join(calibrated, channel, field):
    _, traces, records = calibrated
    tr = traces["shock"]
    raw = records["shock"]
    broken = raw | {channel: [raw[channel][0] | {field: None}, *raw[channel][1:]]}
    with pytest.raises(ValueError):
        if channel == "signals":
            ledger(tr, broken)
        else:
            replay(broken, tr.epoch, MODELS)


def test_empty_or_degenerate_stays_inconclusive():
    assert not interval([1.0] * 1999)["enough_draws"]
    assert interval([1.0] * 2400)["degenerate"]
    assert interval([])["ci95"] == [None, None]
    rows = [dict(origin=t, reason="missing", peak=None, cross=None) for t in ISSUES]
    empty = evaluate(dict.fromkeys(GRID, 0), rows, [], 150, 60)
    pairs = [
        dict(
            profile=p,
            attributed=None,
            twins={t: dict.fromkeys(MODELS, empty) for t in ("shock", "placebo")},
        )
        for p in ("burst", "steady", "overload")
    ]
    report = compare(pairs, "gradual", CANDIDATE)
    assert report["decision"] == "INCONCLUSIVE"
    assert report["comparisons"]["trend-v1"]["gain_pp"] is None


def test_paired_calibration_audit_and_tampered_placebo_or_resample(calibrated):
    meta, _, records = calibrated
    one = score(meta, records, MODELS)
    samples = [
        one | dict(seed=i, kind=k, profile=p)
        for i, p in enumerate(("steady", "burst", "overload"))
        for k in ("gradual", "surprise")
    ]
    report = result(samples, dict(pairs=6, windows={}, accounting={}), CANDIDATE)
    assert "INCONCLUSIVE" in render(report)
    cohort = report["classes"]["gradual"]
    paired = samples[::2]
    verify_class(paired, cohort, CANDIDATE, 9800001)
    bad = deepcopy(cohort)
    bad["metrics"]["placebo_check"][CANDIDATE]["placebo"]["hits"] += 1
    with pytest.raises(ValueError, match="coincidence"):
        verify_class(paired, bad, CANDIDATE, 9800001)
    bad = deepcopy(cohort)
    bad["paired"]["comparisons"]["trend-v1"]["interval_pp"]["adjusted"][0] = 100
    with pytest.raises(ValueError, match="paired intervals"):
        verify_class(paired, bad, CANDIDATE, 9800001)


def test_drain_reaction_only_and_censoring():
    from research.r05.spikes.score import aggregate

    q = {t: 8 if t in (615, 720, 900) else 0 for t in range(15, 1201, 15)}
    issues = [
        dict(
            origin=t,
            peak=9 if t == 630 else 0,
            cross=15 if t == 630 else None,
            reason=None,
        )
        for t in ISSUES
    ]
    v = evaluate(q, issues, onsets(q), 300, 90)
    pairs = [dict(change=300, twins=dict(shock=dict(x=v)))]
    stats = aggregate(pairs, "x", "shock")
    assert (
        stats["events"] == 3 and stats["hits"] == 0 and stats["reaction_observed"] == 1
    )
    assert stats["mean_reaction_s"] == 15 and stats["drain_reactions"] == 1
    assert stats["reaction_censored"] == stats["reaction_absent"] == 1


def test_null_effect_and_bounds_if_no_class_event():
    rows = [dict(origin=t, reason=None, peak=0, cross=None) for t in ISSUES]
    empty = evaluate(dict.fromkeys(ISSUES, 0), rows, [], 150, 60)
    pairs = [
        dict(
            profile=p,
            kind=k,
            attributed=None,
            change=150,
            twins={t: dict.fromkeys(MODELS, empty) for t in ("shock", "placebo")},
        )
        for p in ("burst", "steady", "overload")
        for k in ("gradual", "surprise")
    ]
    report = result(pairs, dict(pairs=6, windows={}, accounting={}), CANDIDATE)
    assert (
        report["export"]["effect"]
        is report["export"]["lower"]
        is report["export"]["upper"]
        is None
    )
    assert "INCONCLUSIVE" in render(report)
