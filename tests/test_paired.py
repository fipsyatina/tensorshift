"""Small synthetic trials exercise the policy gates independently of the simulator."""

from random import Random

import pytest

from tensorshift.evaluation.paired import compare


def trial(n=12):
    rows = []
    for repeat in range(n):
        for profile, size in (("steady", 10), ("burst", 20), ("overload", 50)):
            for policy in ("local", "api_only", "reactive", "predictive"):
                for stratum, count in (
                    ("all", size * 2),
                    ("single", size),
                    ("multi", size),
                ):
                    success = (
                        count
                        if policy != "predictive" or profile != "steady"
                        else 9 * count // 10
                    )
                    price = 3 if policy == "predictive" else 10
                    elapsed = 200 if profile == "steady" else 180
                    rows.append(
                        dict(
                            policy=policy,
                            profile=profile,
                            repeat=repeat,
                            stratum=stratum,
                            arrivals_digest=f"{profile}-{repeat}",
                            submitted=count,
                            attempts=count,
                            denied=0,
                            timely_verified=success,
                            late=0,
                            known_nusd=price * count,
                            unknown_charges=0,
                            p95_ms=elapsed,
                            switches=0,
                            privacy_violations=0,
                            cap_violations=0,
                            verified_coverage=1.0,
                            energy_j=None,
                            energy_scope=None,
                            elapsed_ms=[elapsed] * count,
                            timely_elapsed_ms=[elapsed] * success,
                        )
                    )
    return rows


def test_equal_profile_weights_and_thresholds():
    data = trial()
    result = compare(data)
    mix = result["totals"]["mix"]["predictive"]["all"]
    assert mix["submitted"] == 12 * 160
    assert mix["timely_rate"] == pytest.approx(29 / 30)
    assert mix["cost_per_timely_nusd"] == pytest.approx(90 / 29)
    assert mix["p95_ms"] == 200
    assert mix["energy_per_timely_j"] is None
    diff = result["paired_differences"]["mix"]["cost_per_timely_nusd"]
    assert diff["ci95"] == pytest.approx([90 / 29 - 10] * 2)
    assert result["replicates"] == 2000 and result["seed"] == 39441
    assert result["failed_gates"] == ["quality_lower_bound"]
    assert result["recommendation"] == "retain_fixed"


def test_whole_repeat_resampling_and_pairing():
    data = trial()
    for row in data:
        row["timely_verified"] = row["submitted"]
        row["timely_elapsed_ms"] = row["elapsed_ms"]
        row["known_nusd"] += row["submitted"] * row["repeat"] ** 2
    result = compare(data, replicates=80)
    assert not result["failed_gates"]
    assert result["active"] == "fixed/mock-b"
    assert result["recommendation"] == "eligible_for_review"
    for effects in result["paired_differences"].values():
        assert effects["cost_per_timely_nusd"]["ci95"] == pytest.approx([-7, -7])
    Random(7).shuffle(data)
    assert compare(data, replicates=80) == result


def test_undefined_and_missing_measurements():
    data = trial(2)
    for row in data:
        if row["policy"] == "reactive":
            row["unknown_charges"] = 2 if row["stratum"] == "all" else 1
        if row["policy"] == "predictive":
            row["timely_verified"] = 0
            row["timely_elapsed_ms"] = []
            row["verified_coverage"] = 0.5
    result = compare(data, replicates=15)
    assert result["paired_differences"]["mix"]["cost_per_timely_nusd"] == {
        "estimate": None,
        "ci95": [None, None],
        "undefined": 15,
    }
    assert not result["gates"]["complete_evidence"]
    assert not result["gates"]["independent_repeats"]
    assert result["recommendation"] == "retain_fixed"


def test_profile_denial_guard_and_incompatible_energy():
    data = trial()
    for row in data:
        if row["policy"] == "predictive" and row["profile"] == "steady":
            row["denied"] = row["submitted"] // 10
            row["attempts"] -= row["denied"]
        row["energy_j"] = 2 * row["submitted"]
        row["energy_scope"] = "gpu" if row["policy"] == "reactive" else "host"
    result = compare(data, replicates=20)
    assert not result["gates"]["denials"]
    assert not result["energy_comparable"]
    assert result["totals"]["steady"]["reactive"]["all"]["energy_per_timely_j"] == 2
    assert result["paired_differences"]["steady"]["denial_rate"]["estimate"] == 0.1


@pytest.mark.parametrize(
    "change", ["duplicate", "missing", "mismatch", "counts", "latency", "reused_trace"]
)
def test_pairing_validation(change):
    rows = trial(2)
    if change == "duplicate":
        rows.append(rows[0])
    elif change == "missing":
        rows.pop()
    elif change == "mismatch":
        rows[0]["arrivals_digest"] = "unmatched"
    elif change == "counts":
        rows[1]["known_nusd"] += 5
    elif change == "latency":
        rows[1]["elapsed_ms"].pop()
    else:
        for row in rows:
            row["arrivals_digest"] = row["profile"]
    with pytest.raises(ValueError):
        compare(rows, replicates=10)


def test_pooled_quantile_uses_arrival_weights():
    rows = trial()
    for r in rows:
        if r["policy"] == "predictive" and r["profile"] == "steady":
            # 20% within steady is 1/15 of the specified mix but 1/40 of raw jobs.
            n = r["submitted"]
            r["elapsed_ms"] = [100] * (n * 4 // 5) + [300] * (n // 5)
            r["timely_elapsed_ms"] = r["elapsed_ms"][: r["timely_verified"]]
            r["p95_ms"] = 300
    result = compare(rows, replicates=20)
    assert result["totals"]["mix"]["predictive"]["all"]["p95_ms"] == 300
    assert not result["gates"]["latency"]


def test_cost_bound_must_be_negative():
    data = trial()
    for row in data:
        row["timely_verified"] = row["submitted"]
        row["timely_elapsed_ms"] = row["elapsed_ms"]
        row["known_nusd"] = row["submitted"] * 10
    result = compare(data, replicates=20)
    assert result["paired_differences"]["mix"]["cost_per_timely_nusd"]["ci95"] == [0, 0]
    assert result["failed_gates"] == ["cost_upper_bound"]
