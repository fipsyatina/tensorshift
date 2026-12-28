from copy import deepcopy

import pytest

from tensorshift.evaluation.bench import (
    BACKENDS,
    BASELINES,
    POLICIES,
    MockBudget,
    collect,
    observations,
)
from tensorshift.evaluation.comparison import compare
from tensorshift.evaluation.dataset import generate
from tensorshift.evaluation.replay import replay_rows
from tensorshift.routing.adaptive import calibrate


def test_replay_gap():
    pairs = collect(generate(), "validation", BASELINES, MockBudget())
    full = replay_rows(pairs)
    assert full["jobs"] == 200 and full["unknown_alternatives"] == 0
    gap = replay_rows(pairs[1:])
    assert gap["unknown_alternatives"] == 1
    assert gap["unobserved_second_call_latency_ms"] is None
    pairs[0]["before"]["budget"] = 0
    with pytest.raises(ValueError):
        replay_rows(pairs)


def test_paired_comparison():
    cases = generate()
    budget = MockBudget()
    snapshot = calibrate(observations(collect(cases, "calibration", BACKENDS, budget)))
    rows = collect(cases, "validation", POLICIES, budget, snapshot)
    assert replay_rows(rows, snapshot)["jobs"] == 300
    with pytest.raises(ValueError):
        compare(rows[:-1], replicates=2)
    with pytest.raises(ValueError):
        compare(rows + [rows[0]], replicates=2)
    equal = []
    for row in rows:
        if row["policy"] == "fixed":
            equal.extend([dict(row, policy=p) for p in POLICIES])
    comparison = compare(equal, replicates=100)
    assert comparison["recommendation"] == "retain_fixed"
    assert all(v["ci95"] == [0, 0] for v in comparison["paired_differences"].values())
    broken = deepcopy(rows)
    for row in broken:
        if row["policy"] == "adaptive":
            row["verified"] = False
    assert (
        compare(broken, replicates=10)["paired_differences"][
            "nusd_minus_cheaper_eligible"
        ]["undefined"]
        == 10
    )
