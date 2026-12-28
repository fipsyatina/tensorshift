"""Pure device filtering uses no provider connections."""

from dataclasses import replace

from tensorshift.hardware import Reading, Target, guard

MAC = Target(
    "mac",
    "apple_silicon",
    "host",
    "fixture-v1",
    3_000_000,
    quality=0.93,
    requirements=(("unified", 1024),),
    max_active=1,
    queue_limit=0,
)
SAMPLE = Reading(
    "mac",
    100,
    101,
    0,
    0,
    0,
    300,
    memory=(("unified", 1024),),
    utilization=(("apple_gpu", 0.78),),
    rate_per_s=2.1,
    oldest_wait_ms=0,
)
LIMITS = dict(
    now=101, privacy="local_only", budget_nusd=10_000_000, remaining_ms=10_000
)


def test_private_remote_gpu():
    assert guard(MAC, SAMPLE, **LIMITS) is None
    for kind, placement in (("nvidia", "remote"), ("api", "provider")):
        remote = replace(
            MAC, target_id=kind, kind=kind, placement=placement, allowlisted=True
        )
        sample = replace(SAMPLE, target_id=kind)
        assert guard(remote, sample, allow_external=True, **LIMITS) == "privacy"
        options = LIMITS | {"privacy": "allowed"}
        assert guard(remote, sample, **options) == "external_disabled"
        assert (
            guard(
                replace(remote, allowlisted=False),
                sample,
                allow_external=True,
                **options,
            )
            == "allowlist"
        )
        assert guard(remote, sample, allow_external=True, **options) is None


def test_sensor_age_and_hard_limits():
    for changes, reason in (
        ({"available_at": 102}, "unavailable_sample"),
        ({"observed_at": 80}, "stale"),
        ({"profile_version": "changed"}, "profile"),
        ({"active": 1}, "capacity"),
        ({"queue": None}, "capacity_unknown"),
        ({"service_ms": None}, "latency_unknown"),
        ({"wait_ms": 4701}, "deadline"),
        ({"memory": ()}, "memory_unknown"),
        ({"memory": (("unified", 1023),)}, "memory"),
    ):
        assert guard(MAC, replace(SAMPLE, **changes), **LIMITS) == reason
    assert guard(MAC, None, **LIMITS) == "missing"
    assert guard(replace(MAC, quality=0.89), SAMPLE, **LIMITS) == "quality"
    assert guard(replace(MAC, quote_nusd=None), SAMPLE, **LIMITS) == "budget"
    assert guard(MAC, SAMPLE, context_units=2049, **LIMITS) == "context"
    assert guard(MAC, SAMPLE, **(LIMITS | {"remaining_ms": 299})) == "deadline"
    assert guard(MAC, SAMPLE, **(LIMITS | {"budget_nusd": 2_999_999})) == "budget"


def test_reject_duplicate_pool_and_bad_sensor_clock():
    import pytest

    with pytest.raises(ValueError):
        replace(SAMPLE, observed_at=102)
    with pytest.raises(ValueError):
        replace(SAMPLE, memory=(("unified", 1000), ("unified", 1000)))
    discrete = replace(MAC, kind="nvidia", requirements=(("ram", 400), ("vram", 400)))
    assert (
        guard(discrete, replace(SAMPLE, memory=(("ram", 1000),)), **LIMITS)
        == "memory_unknown"
    )


def test_unknown_energy_limit():
    assert guard(MAC, SAMPLE, energy_cap_j=10, **LIMITS) == "energy_unknown"
    bound = replace(MAC, energy_bound_j=10, energy_scope="host")
    assert guard(bound, SAMPLE, energy_cap_j=10, **LIMITS) is None
    assert guard(bound, SAMPLE, energy_cap_j=9, **LIMITS) == "energy"
    assert (
        guard(
            replace(bound, energy_bound_j=float("nan")),
            SAMPLE,
            energy_cap_j=12,
            **LIMITS,
        )
        == "energy_unknown"
    )


def test_resource_report():
    import json

    from tensorshift.hardware.evidence import MATRIX, TRACE, fixtures, measured

    expected = json.loads(MATRIX.read_text())
    actual = {"measured": measured(TRACE.read_bytes()), "emulated": fixtures()}
    assert json.loads(json.dumps(actual, allow_nan=False)) == expected
    for row in expected["emulated"]:
        assert row["external_sends"] == 0 and row["decisions"]["allowed"] == "eligible"
        private = "privacy" if row["target"]["placement"] != "host" else "eligible"
        assert row["decisions"]["local_only"] == private
