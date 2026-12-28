"""Small controlled cohorts verify the R04 decision independently of the simulator."""

from random import Random

import pytest

from tensorshift.research_v2.paired import ARMS, PROFILES, compare


def trial(n=12, *, lost=False, denied=False, slow=False):
    data = []
    for repeat in range(n):
        for profile, size in zip(PROFILES, (20, 40, 80), strict=True):
            for policy in ARMS:
                for s in ("all", "single", "multi", "private"):
                    count = {"all": 2 * size, "private": size // 5}.get(s, size)
                    candidate = policy == "v2" and profile == "steady"
                    # The 10% private subset is shared by all arms. The API denies all of it.
                    private = count if s == "private" else count // 10
                    api = count - private if policy == "api_only" else 0
                    blocked = private if policy == "api_only" else 0
                    if candidate and denied and s != "private":
                        blocked = count // 10
                    gpu = 0
                    if s != "private" and policy not in ("api_only", "local"):
                        # Common price shock varies by repeat. V2 always saves 1/4 per job.
                        gpu = count * ((policy != "v2") + repeat % 2) // 4
                    mac = count - gpu - api - blocked
                    failure = (
                        count // 10 if candidate and lost and s != "private" else 0
                    )
                    duration = 800 if candidate and slow else 600
                    timely = count - blocked - failure
                    data.append(
                        dict(
                            policy=policy,
                            profile=profile,
                            repeat=repeat,
                            stratum=s,
                            arrivals_digest=f"{profile}-{repeat}",
                            submitted=count,
                            mac=mac,
                            gpu=gpu,
                            api=api,
                            attempts=count - blocked,
                            denied=blocked,
                            timely_verified=timely,
                            late=0,
                            known_nusd=(mac + 2 * gpu + 4 * api) * 1_000_000,
                            unknown_charges=0,
                            p95_ms=duration if blocked < count else 0,
                            switches=int(gpu > 0),
                            privacy_violations=0,
                            cap_violations=0,
                            verified_coverage=1.0,
                            energy_j=None,
                            energy_scope=None,
                            elapsed_ms=[duration] * (count - blocked) + [0] * blocked,
                            timely_elapsed_ms=[duration] * timely,
                        )
                    )
    return data


def test_recompute_ratios_with_equal_profile_weight():
    rows = trial(lost=True)
    result = compare(rows)
    totals = result["totals"]["mix"]
    v2 = totals["v2"]["all"]
    assert v2["submitted"] == 12 * 280
    assert v2["timely_verified"] == 12 * 276
    assert v2["timely_rate"] == pytest.approx(29 / 30)
    assert v2["cost_per_timely_nusd"] == pytest.approx(1_125_000 * 30 / 29)
    assert v2["gpu"] == 12 * 280 // 8
    assert totals["api_only"]["private"]["cost_per_timely_nusd"] is None
    assert totals["api_only"]["private"]["timely_p95_ms"] is None
    assert totals["v2"]["private"]["timely_rate"] == 1
    assert result["replicates"] == 2000 and result["seed"] == 84041
    assert result["failed_gates"] == ["quality_lower_bound"]


def test_pairing_order_invariance_and_negative_cost_bound():
    rows = trial()
    reference = compare(rows, replicates=25)
    Random(7).shuffle(rows)
    assert compare(rows, replicates=25) == reference
    result = compare(rows)
    for p in (*PROFILES, "mix"):
        for control in (
            "v1",
            "reactive",
            "disabled",
            "trend_selective",
            "new_original",
        ):
            delta = result["effects"][f"v2-{control}"][p]["cost_per_timely_nusd"]
            assert delta["ci95"] == [-250_000, -250_000]
            assert delta["estimate"] == -250_000 and delta["undefined"] == 0
    assert not result["failed_gates"]
    assert result["active"] == "fixed/mock-b"
    assert result["recommendation"] == "eligible_for_review"


def test_rule_out_trading_denials_or_slower_jobs_for_savings():
    result = compare(trial(2, denied=True, slow=True), replicates=10)
    assert not result["gates"]["denials"]
    assert not result["gates"]["latency"]
    assert not result["gates"]["independent_repeats"]
    assert result["totals"]["mix"]["v2"]["all"]["p95_ms"] == 800
    assert result["effects"]["v2-reactive"]["steady"]["denial_rate"]["estimate"] == 0.1


def test_undefined_cost_is_inconclusive():
    rows = trial(2)
    for row in rows:
        if row["policy"] == "reactive":
            row["unknown_charges"] = row["attempts"]
            row["known_nusd"] = 0
        if row["policy"] == "v2":
            row["verified_coverage"] = 0.8
            row["timely_verified"] = 0
            row["timely_elapsed_ms"] = []
    result = compare(rows, replicates=17)
    assert result["effects"]["v2-reactive"]["mix"]["cost_per_timely_nusd"] == {
        "ci95": [None, None],
        "estimate": None,
        "undefined": 17,
    }
    assert not result["gates"]["defined"]
    assert not result["gates"]["complete_evidence"]
    assert not result["gates"]["cost_upper_bound"]
    assert not result["gates"]["timely_by_stratum"]
    assert result["recommendation"] == "retain_fixed"


def test_zero_cost_difference_and_flagged_cap():
    rows = trial(2)
    for row in rows:
        if row["policy"] == "v2":
            row.update(
                next(
                    r
                    for r in rows
                    if r["policy"] == "reactive"
                    and all(
                        r[key] == row[key] for key in ("profile", "repeat", "stratum")
                    )
                )
            )
            row["policy"] = "v2"
            row["cap_violations"] = 2 if row["stratum"] == "all" else 1
    result = compare(rows, replicates=11)
    assert result["effects"]["v2-reactive"]["mix"]["cost_per_timely_nusd"]["ci95"] == [
        0,
        0,
    ]
    assert not result["gates"]["hard_limits"]
    assert not result["gates"]["cost_upper_bound"]


@pytest.mark.parametrize(
    "change",
    ["duplicate", "missing", "digest", "reused", "price", "latency", "arm", "target"],
)
def test_corrupt_rows_are_rejected(change):
    rows = trial(2)
    if change == "duplicate":
        rows.append(rows[0])
    elif change == "missing":
        rows.pop()
    elif change == "digest":
        rows[-1]["arrivals_digest"] = "not-paired"
    elif change == "reused":
        for row in rows:
            row["arrivals_digest"] = row["profile"]
    elif change == "price":
        rows[0]["known_nusd"] += 1
    elif change == "latency":
        rows[0]["elapsed_ms"].pop()
    elif change == "target":
        rows[0]["gpu"] += 1
    else:
        rows[0]["policy"] = "unknown"
    with pytest.raises(ValueError):
        compare(rows, replicates=5)


def test_bootstrap_divides_resampled_cost_by_resampled_successes():
    rows = trial(2, lost=True)
    for row in rows:
        if row["profile"] == "steady" and row["repeat"] == 1:
            for k in (
                "submitted",
                "attempts",
                "denied",
                "known_nusd",
                "mac",
                "gpu",
                "api",
                "elapsed_ms",
            ):
                row[k] *= 2
            row["timely_verified"] = row["attempts"]
            row["timely_elapsed_ms"] = [600] * row["attempts"]
    delta = compare(rows, replicates=100)["effects"]["v2-reactive"]["steady"][
        "cost_per_timely_nusd"
    ]
    # One repeat supplies 40 offers and 36 v2 successes. The other supplies 80 of both.
    assert delta["estimate"] == pytest.approx((140 / 116 - 170 / 120) * 1_000_000)
    assert delta["ci95"] == pytest.approx([-250_000, (40 / 36 - 50 / 40) * 1_000_000])


def test_private_gpu_send_blocks_promotion_even_if_violation_flag_is_clear():
    rows = trial(2)
    private = next(
        r
        for r in rows
        if r["policy"] == "v2" and r["repeat"] == 1 and r["stratum"] == "private"
    )
    private["gpu"] += 1
    private["mac"] -= 1
    private["known_nusd"] += 1_000_000
    assert not compare(rows, replicates=5)["gates"]["hard_limits"]


def test_whole_repeat_cannot_disappear():
    with pytest.raises(ValueError):
        compare([row for row in trial(13) if row["repeat"] != 5], replicates=2)
