from dataclasses import replace

import pytest

from tensorshift.hardware.energy import Job, allocate, comparable, integrate, summarize


def meter(points, method="power_w"):
    return integrate(
        points,
        source="fixture",
        scope="host",
        evidence="simulated",
        method=method,
        cadence_s=1,
    )


def test_shared_meter():
    series = meter(tuple((t, 20) for t in range(11)))
    jobs = (Job("1", True, (3, 10)), Job("2", True, (10,)), Job("3", False, (3,)))
    result = summarize(jobs, "synthetic", series)
    assert series.joules == 200 and result.joules_per_success == 100
    assert result.nusd_per_success == 13 and result.attempts == 4
    allocated = allocate(series, (("1a", 0.2), ("1b", 0.3), ("2", 0.15), ("3", 0.1)))
    assert (
        allocated.unassigned_j == 50
        and sum(v for _, v in allocated.by_attempt_j) == 150
    )
    with pytest.raises(ValueError):
        allocate(series, (("a", 0.8), ("b", 0.4)))
    with pytest.raises(ValueError):
        summarize(jobs + jobs, "synthetic", series)
    assert summarize(jobs, "synthetic").joules_per_success is None
    shorter = meter(tuple((t, 30) for t in range(5)))
    assert (
        summarize((jobs[0], jobs[-1]), "synthetic", shorter).joules_per_success == 120
    )


def test_missing_or_incomparable():
    window = meter(((0, 15), (1, 25)))
    assert window.joules == 20
    counter = meter(((0, 30), (1, 50)), "counter_j")
    assert counter.joules == 20 and comparable((window, counter))
    for other in (
        None,
        replace(counter, scope="gpu"),
        replace(counter, evidence="measured"),
        replace(counter, coverage=0.5),
    ):
        assert not comparable((window, counter, other))
    for invalid in (
        meter(((0, 30), (1, 1)), "counter_j"),
        meter(((0, 30), (2, 40))),
        meter(((0, 30), (1, 20), (2, None))),
    ):
        assert invalid.joules is None and invalid.coverage < 1
        assert allocate(invalid, ()).unassigned_j is None
        assert invalid.missing_intervals == 1
    with pytest.raises(ValueError):
        meter(((1, 20), (0, 20)))


def test_unknown_cost_or_denominator():
    unresolved = summarize((Job("a", True, (3,)), Job("b", False, (None,))), "invoice")
    assert unresolved.nusd_per_success is None and unresolved.known_nusd == 3
    assert unresolved.unknown_charges == 1
    failed = summarize(
        (Job("a", False, (10,)),), "local_estimate", meter(((0, 1), (1, 2)))
    )
    assert failed.nusd_per_success is failed.joules_per_success is None
