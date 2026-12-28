"""Independent pre-freeze challenges with hand-specified events only."""

from dataclasses import replace
from unittest.mock import patch

import pytest

from research.r05.spikes.design import Split
from research.r07 import design, observer, scoring
from tensorshift.evaluation.predictive import Arrival, Row, digest, send
from tensorshift.research_v2 import simulation
from tensorshift.research_v2.workload import BASE, Trace


def test_partition_disjointness_even_at_ceiling() -> None:
    config = design.config()
    maximum = Split(config["final_day"], config["final_seed"], config["ceiling"])
    # Metadata only. No test schedules are generated or simulated.
    rows = sum(
        (design.roster(s) for s in (design.CALIBRATION, design.VALIDATION, maximum)), []
    )
    assert len({r["seed"] for r in rows}) == len(rows) == 6 * (1 + 6 + 24)
    assert min(r["seed"] for r in rows) > 9800002
    days = [r["day"] for r in rows]
    assert days[0] > 719 and all(a < b for a, b in zip(days, days[1:]))


def test_passive_timing_and_work_match_after_future_perturbation() -> None:
    # Nine simultaneous admissions yield eight waiting and one private refusal.
    # After the first service finishes, both histories are clear by 75 s.
    private = tuple(
        Arrival(f"p{i}", 65000, "single", "local_only", 1, 99) for i in range(10)
    )
    trace = Trace("steady", 0, 91, BASE, private, digest(list(private)))
    with patch.object(simulation, "send", wraps=send) as dispatch:
        run = design.replay(trace)
    assert dispatch.call_count == 9
    assert [r["target"] for r in run["jobs"]] == ["mac"] * 9 + [None]
    assert sum(r["nusd"] for r in run["jobs"]) == 9_000_000
    slow, fast = run["issued"]["15"], run["issued"]["5"]
    assert slow == fast[::3]
    assert [r["q"] for r in fast[:4]] == [0, 8, 0, 0]
    assert not any(r["q"] for r in slow)
    assert scoring.breaches(run["jobs"]) == [(65000, 65550)]
    future = private + (Arrival("x", 65001, "multi", "allowed", 2, 99),)
    other = design.replay(replace(trace, jobs=future, fingerprint=digest(list(future))))
    assert other["issued"]["5"][:2] == fast[:2]
    assert other["issued"]["5"][2] != fast[2]
    assert other["jobs"][-1]["target"] == "gpu"


def test_revised_component_can_only_change_visible_windows() -> None:
    raw = observer.telemetry([], 0, 5)
    early = observer.window(raw, 65, 5)
    assert [b.signal.observed_at for b in early] == [20, 35, 50, 65]
    revised = replace(
        raw[1],
        offered=1,
        eligible=1,
        denied=1,
        signal=replace(raw[1].signal, available_at=66),
    )
    assert observer.window([revised, *raw], 65, 5) == early
    assert observer.window([revised, *raw], 70, 5) == observer.window(raw, 70, 5)
    visible = replace(revised, signal=replace(revised.signal, available_at=65))
    for readings in ([visible, *raw], [*raw, visible]):
        features = observer.window(readings, 65, 5)
        assert features[0].signal.available_at == 65
        assert features[0].offered == 1
        assert features[1:] == early[1:]
    with pytest.raises(ValueError, match="Conflicting"):
        observer.window([visible, replace(visible, eligible=0), *raw], 65, 5)


def readings(step: int, positive: set[int]) -> list[Row]:
    return [
        dict(t=t, q=0, models=dict(detector=[8, 30] if t in positive else [0, None]))
        for t in range(60, 901, step)
    ]


@pytest.mark.parametrize("step", [5, 15])
def test_exact_change_is_not_new_and_last_tick_can_hit(step: int) -> None:
    issued = readings(step, {90, 150, 600, 900})
    score = scoring.alarms(issued, "detector", 90000, step)
    assert score["active"] and not score["miss"]
    assert score["new"] == [0, 1, 2]
    assert (
        score["delay"] == 60000
        and score["issue"] == 150000
        and score["action"] == 152000
    )
    assert score["scheduled"] * step == 540 and score["drain_scheduled"] * step == 300
    assert score["positives"] == 3 and score["drain_positive"] == 1
    assert score["latched_ms"] == 2 * (step + 15) * 1000
    with pytest.raises(ValueError, match="Truncated"):
        scoring.alarms(issued, "detector", 540001, step)


def test_late_visibility_and_latency_do_not_buy_earlier_issues() -> None:
    counts = scoring.opportunities(300000, 305000, 335000, 5)
    assert counts["observable"] == [6, 6, 5, 1]
    assert counts["observable_action"] == [6, 5, 4, 0]
    assert scoring.opportunities(300000, 305001, 335000, 5)["observable"][-1] == 0
    assert scoring.opportunities(300000, None, 335000, 5)["observable"] == [0] * 4
    assert scoring.opportunities(300000, 305000, 305000, 5)["change"] == [0] * 4


def test_only_the_revised_window_changes_under_out_of_order_delivery() -> None:
    raw = observer.telemetry([], 0, 5)
    revision = replace(
        raw[1],
        offered=1,
        eligible=1,
        denied=1,
        signal=replace(raw[1].signal, available_at=65),
    )
    baseline = observer.observe(raw, 0, 5)
    other = observer.observe([*raw, revision], 0, 5)
    assert [r["t"] for r, s in zip(baseline, other, strict=True) if r != s] == [65]
    with pytest.raises(ValueError, match="Incomplete"):
        observer.observe(raw[1:], 0, 5)


def test_next_episode_and_end_censoring_are_distinct_from_a_miss() -> None:
    seq = readings(5, {150})
    events = [110000, 150000, 300000, 840001]
    a, b, c, d = scoring.warnings(seq, "detector", events)["matches"]
    assert a["censored"] and a["reason"] == "next_onset"
    assert b["reaction"] == 0 and not b["censored"]
    assert not c["censored"] and c["reason"] == "absent"
    assert d["censored"] and d["reason"] == "end"


def test_initial_alarm_sets_state_without_adding_calendar_positives() -> None:
    score = scoring.alarms(readings(5, {60}), "detector", 61000, 5)
    assert score["active"] and score["miss"]
    assert score["latched_ms"] == 20000
    assert score["new"] == [0, 0, 0] and score["positives"] == 0
