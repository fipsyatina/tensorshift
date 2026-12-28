"""Small ledgers with known answers. These tests never enumerate final schedules."""

from collections import deque
from dataclasses import replace

import pytest

from research.r05.allocation import design, experiment
from research.r05.allocation.audit import (
    aggregate,
    check_bounds,
    inspect,
    verify_pair,
    verify_run,
)
from research.r05.allocation.design import Offer, development, prior
from research.r05.allocation.metrics import (
    interval,
    match,
    pooled,
    summarize,
)
from research.r05.allocation.scheduler import (
    Capacity,
    Control,
    exchange,
    plan,
    replay,
    reserve,
    simulate,
)
from research.r05.study import encode
from tensorshift.evaluation.predictive import Arrival, digest, observed
from tensorshift.research_v2.simulation import simulate as r04
from tensorshift.research_v2.workload import Trace


@pytest.fixture(scope="module")
def fit():
    return prior()


def tiny(profile="steady", seed=1):
    # Nine simultaneous Mac slots end at 550…4950 ms after flush. The tenth
    # position must use the GPU. A final private submission cannot follow it.
    jobs = [
        Arrival(
            str(i),
            100,
            "multi" if i == 8 else "single",
            "allowed" if i in (8, 9) else "local_only",
            500,
            3 if i == 8 else 1 if i == 9 else 99,
        )
        for i in range(11)
    ]
    return Trace(profile, 0, seed, 2_000_000_000, tuple(jobs), digest(jobs))


def test_tiny_ledger_and_first_arrival_timer(fit):
    trace = tiny()
    before = simulate(trace, "wait", 250, fit, 0.01)
    after = simulate(trace, "swap", 250, fit, 0.01)
    assert [r["order"] for r in after] == [*range(8), 9, 8, 10]
    assert [r["target"] for r in after] == ["mac"] * 9 + ["gpu", None]
    assert after[9]["mac_exclusion"] == "deadline"
    assert after[-1]["end"] - after[-1]["arrival"] == 250
    assert after[8]["end"] == 5300
    assert after[9]["end"] == 640
    assert sum(r["nusd"] for r in after) == 11_000_000
    assert sum(r["timely"] for r in after) == 9
    table = match(before, after)
    assert table["swaps"] == table["single_losses"] == table["multi_gains"] == 1
    assert (
        table["changed"] == 2
        and table["slot_mismatches"]
        == table["private_changes"]
        == table["delta_nusd"]
        == 0
    )
    verify_pair(before, after, table)
    verify_run(trace, "swap", after, fit, 250, 0.01)
    assert not any(e["opportunity"] for e in simulate(trace, "swap", 250, fit, 0))
    assert not any(e["opportunity"] for e in simulate(trace, "swap", 250, fit, -0.01))


def test_clock_clips_to_tick_counts_wait_and_rejects_bad_grammar(fit, monkeypatch):
    trace = tiny()
    jobs = tuple(
        replace(trace.jobs[0], at_ms=t, case_id=str(i))
        for i, t in enumerate((59_990, 60_000, 60_001, 60_251, 60_252))
    )
    e = simulate(replace(trace, jobs=jobs), "v2_wait", 250, fit, 0.01)
    assert [x["flush"] for x in e] == [60_000, 60_000, 60_251, 60_251, 60_502]
    assert e[1]["forecast"] is None and e[2]["forecast"]
    assert (
        design.classify("Order TS-100\nITEM 1 book EUR 1.00\nTotal USD 1.00.") is None
    )
    with pytest.raises(ValueError, match="grammar"):
        design.visible(0, replace(jobs[0], stratum="unknown"))
    monkeypatch.setattr(design, "classify", lambda text: None)
    with pytest.raises(ValueError, match="grammar"):
        simulate(trace, "reactive", 0, fit, 0.01)


def test_plan_has_no_charge_and_rejects_changed_feasibility(fit):
    cap = Capacity()
    orders = [design.visible(i, j) for i, j in enumerate(tiny().jobs)]
    fifo = plan(cap, orders, Control(), "wait", 2000000000, 350, fit, 0.01)
    assert cap.remaining == 8_000_000_000 and not any(cap.queues.values())
    assert replay(cap, fifo, 2000000000, 350, fit, None)
    assert not replay(cap, fifo, 2000000000, 350, fit, 5)
    assert not replay(
        cap,
        [*fifo[:9], replace(fifo[9], job=fifo[8].job), fifo[-1]],
        2000000000,
        350,
        fit,
        None,
    )
    for altered in (
        fit | {("gpu", "multi"): (100, 89)},
        fit | {("mac", "single"): (99, 99)},
    ):
        assert exchange(cap, fifo, 2000000000, 350, altered, 0.01, True) == fifo
    no_credit = Capacity(remaining=10_999_999)
    assert not replay(no_credit, fifo, 2000000000, 350, fit, None)
    assert not replay(
        cap, [replace(fifo[0], start=351), *fifo[1:]], 2000000000, 350, fit, None
    )
    for field in (dict(privacy="local_only"), dict(arrival=999)):
        assert not replay(
            cap,
            [*fifo[:9], replace(fifo[9], job=replace(fifo[9].job, **field)), fifo[-1]],
            2000000000,
            350,
            fit,
            None,
        )
    mac = observed("mac", 10, 10_000, deque())
    for reading in (
        replace(mac, memory=(("unified", 0),)),
        replace(mac, active=1, queue=16),
        replace(mac, observed_at=-20),
        replace(mac, wait_ms=4451),
    ):
        assert (
            reserve(
                cap,
                Offer(0, 10_000, "single", "allowed"),
                "mac",
                reading,
                10,
                10_000,
                fit,
                None,
            )
            is None
        )
    assert (
        reserve(
            cap, Offer(0, 0, "single", "allowed"), "mac", mac, 10, 10_000, fit, None
        )
        is None
    )
    assert (
        plan(cap, orders, Control(), "swap", 2000000000, 350, fit, 0.01, 5)[0].target
        is None
    )


@pytest.mark.parametrize("arm", ["reactive", "v2", "local", "api_only", "disabled"])
def test_immediate_r04_parity_even_on_ties(arm, fit):
    trace = tiny()
    trace = replace(
        trace,
        jobs=(
            *trace.jobs,
            *(replace(j, case_id=j.case_id + "b", at_ms=61000) for j in trace.jobs),
        ),
    )
    recorded = []
    r04(
        trace,
        arm,
        fit,
        ("flow-smooth-v2",),
        lambda stream, r: recorded.append(r) if stream == "jobs" else None,
    )
    for e, r in zip(simulate(trace, arm, 0, fit, 0.01), recorded, strict=True):
        assert e["end"] - e["arrival"] == r["elapsed"]
        assert all(
            e[k] == r[k]
            for k in ("reason", "forecast", "target", "remaining", "timely", "nusd")
        )


def test_v2_transfer_is_semantically_paired_and_causal(fit):
    trace = next(t for t in development() if t.profile == "burst")
    before = simulate(trace, "v2_wait", 250, fit, 0.01)
    after = simulate(trace, "v2_swap", 250, fit, 0.01)
    assert any(
        a["forecast"] != b["forecast"] for a, b in zip(before, after, strict=True)
    )
    assert match(before, after)["slot_mismatches"] == 0
    verify_run(trace, "v2_swap", after, fit, 250, 0.01)
    cutoff = 450_000
    altered = replace(
        trace,
        jobs=tuple(replace(j, difficulty=0) for j in trace.jobs if j.at_ms <= cutoff),
    )
    other = simulate(altered, "v2_swap", 250, fit, 0.01)
    assert len(other) < len(after)
    for a, b in zip(after, other, strict=False):
        assert all(a[k] == b[k] for k in a if k not in ("verified", "timely"))


@pytest.mark.parametrize(
    "index,patch,reason",
    [
        (1, dict(seed=2), "Arm"),
        (1, dict(order=14), "identity"),
        (1, dict(stratum="multi"), "Group"),
        (1, dict(arm="local"), "Arm"),
        (1, dict(flush=101), "timer"),
        (1, dict(start=42), "clock"),
        (1, dict(end=2000), "clock"),
        (1, dict(forecast="leaked"), "forecast"),
        (1, dict(remaining=1), "budget"),
        (1, dict(nusd=None), "Receipt"),
        (1, dict(verified=False), "Verifier"),
        (1, dict(timely=False), "Verifier"),
        (9, dict(mac_exclusion=None), "exclusion"),
        (9, dict(opportunity=False), "exchange"),
        (9, dict(target="api"), "route"),
        (1, dict(order=2), "Pair order"),
    ],
)
def test_failure_per_invariant(index, patch, reason, fit):
    trace = tiny()
    after = simulate(trace, "swap", 250, fit, 0.01)
    after[index].update(patch)
    with pytest.raises(ValueError, match=reason):
        verify_run(trace, "swap", after, fit, 250, 0.01)


def test_ratio_weighting_missingness_and_imbalance(fit):
    events = simulate(tiny(), "wait", 250, fit, 0.01)
    base = summarize(events)["all"]
    assert base["paid_failures"] == 1
    index = {
        ("a", 0, "wait", "all"): base,
        ("b", 0, "wait", "all"): summarize(events[:1])["all"],
    }
    combined = pooled(index, {"a": [0], "b": [0]}, ("a", "b"), "wait", raw=True)
    assert combined["cost_nusd"] == 1_100_000 and combined["timely_rate"] == 20 / 22
    assert combined["p95_ms"] == 4650
    base["unknown_charges"] = 1
    assert pooled(index, {"a": [0]}, ("a",), "wait")["cost_nusd"] is None
    base.update(unknown_charges=0, timely=0)
    assert pooled(index, {"a": [0]}, ("a",), "wait")["cost_nusd"] is None
    assert not interval([0.0] * 2000, 0.0, 2000)["informative"]
    assert not interval([0.0] * 1999 + [1.0], 0.0, 2000)["informative"]
    assert not interval([0.0, 1.0] * 999, 1.0, 2000)["informative"]
    tampered = events[:-1] + [events[-1] | dict(nusd=1)]
    with pytest.raises(ValueError, match="Unequal"):
        verify_pair(events, tampered, match(events, tampered))
    with pytest.raises(ValueError, match="Totals"):
        aggregate(events, 1, base)


def test_full_dev_fixture_without_final_access(fit, monkeypatch, tmp_path):
    def forbidden(*args):
        pytest.fail("Final partition accessed")

    monkeypatch.setattr(experiment, "held_out", forbidden)
    traces = [tiny(p, i) for i, p in enumerate(("steady", "burst", "overload"))]
    result = experiment.run(tmp_path, traces, 250, 0.01, 1, 5)
    assert result["gates"]["fixed_spend"]["decision"] == "INCONCLUSIVE"
    (tmp_path / "summary.json").write_bytes(encode(result))
    assert inspect(tmp_path, traces, 250, 0.01, 1, 5)["validated_jobs"] == 297
    result["pairs"]["mix"]["swap"]["changed"] += 1
    (tmp_path / "summary.json").write_bytes(encode(result))
    with pytest.raises(ValueError, match="Pair totals"):
        inspect(tmp_path, traces, 250, 0.01, 1, 5)
    result["pairs"]["mix"]["swap"]["changed"] -= 1
    result["gates"]["fixed_spend"]["decision"] = "SUPPORTED"
    (tmp_path / "summary.json").write_bytes(encode(result))
    with pytest.raises(ValueError, match="Decision mismatch"):
        inspect(tmp_path, traces, 250, 0.01, 1, 5)
    result["effects"]["mix"]["swap-wait"]["timely_rate"]["ci95"] = [1, 1]
    raw = {
        (p, 0, a): (1, 1, 10)
        for p in ("steady", "burst", "overload")
        for a in ("wait", "swap", "reactive")
    }
    with pytest.raises(ValueError, match="Bootstrap"):
        check_bounds(result, raw, 1, 5)
    monkeypatch.setattr(
        experiment,
        "development",
        lambda: iter(replace(t, repeat=i) for t in traces for i in range(4)),
    )
    monkeypatch.setattr(experiment, "calibrate", lambda: dict(marginal_gain=0.01))
    assert experiment.validate(tmp_path)["wait_ms"] == 0
