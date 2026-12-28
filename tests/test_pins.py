import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from tensorshift.forecasting.estimator import Context, Signal
from tensorshift.forecasting.pins import Pin, pin, read, rollback

BASE = Pin("reactive", "persistence-v1")
EXPERIMENT = Pin("predictive", "trend-v1")


def test_pin_rollback_preserves_pair(tmp_path):
    path = tmp_path / "study.json"
    assert pin(path, BASE) == BASE
    with pytest.raises(ValueError):
        rollback(path)
    assert pin(path, EXPERIMENT) == EXPERIMENT
    assert pin(path, EXPERIMENT) == EXPERIMENT
    copied = tmp_path / "copy.json"
    copied.write_bytes(path.read_bytes())
    assert rollback(copied) == BASE == read(copied)
    assert read(path) == EXPERIMENT
    with pytest.raises(ValueError):
        rollback(copied)
    assert read(copied) == BASE


def test_pin_rejects_bad_state(tmp_path):
    path = tmp_path / "study.json"
    pin(path, BASE)
    original = path.read_text()
    for changed in [
        original.replace("reactive", "predictive"),
        original[:-4],
        '{"current":null,' + original[1:],
    ]:
        path.write_text(changed)
        with pytest.raises(ValueError):
            pin(path, EXPERIMENT)
        assert path.read_text() == changed
    with pytest.raises(ValueError):
        Pin("live", BASE.estimator)
    with pytest.raises(ValueError):
        Pin(BASE.policy, "unavailable-v2")


def test_pin_interrupted_publish(tmp_path, monkeypatch):
    path = tmp_path / "study.json"
    pin(path, BASE)

    def interrupted(*args):
        raise OSError("injected replacement failure")

    monkeypatch.setattr(os, "replace", interrupted)
    with pytest.raises(OSError):
        pin(path, EXPERIMENT)
    assert read(path) == BASE
    with pytest.raises(ValueError):
        rollback(path)


def test_pin_simultaneous_writers(tmp_path):
    path = tmp_path / "study.json"
    pin(path, BASE)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: pin(path, EXPERIMENT), range(32)))
    assert results == [EXPERIMENT] * 32 and rollback(path) == BASE


def test_rollback_restores_estimator(tmp_path):
    path = tmp_path / "study.json"
    ctx = Context("mac", "unified")
    rows = [
        Signal(t, t, t // 15, 4 << 30, 12, 10, 1_000_000, 900, ctx) for t in (0, 15, 30)
    ]
    accepted = pin(path, BASE).forecast(rows, 30, ctx)
    assert accepted.peak_queue == 2
    pin(path, EXPERIMENT)
    candidate = read(path)
    trend = candidate.forecast(rows, 30, ctx)
    assert trend.peak_queue == 10 and trend.queue_breach_s == 45
    assert candidate.for_routing(trend, 30) == trend
    assert candidate.for_routing(trend, 61) is None
    assert candidate.for_routing(accepted, 30) is None
    restored = rollback(path)
    assert restored.forecast(rows, 30, ctx) == accepted
    assert restored.for_routing(trend, 30) is None
    assert restored.for_routing(accepted, 30) is None


def test_real_selector_rollback_and_hard_guards(tmp_path):
    from tensorshift.forecasting.pins import preview

    path = tmp_path / "research.json"
    initial = preview(pin(path, BASE))
    assert initial["allowed"] == "mac" and initial["peak_queue"] == 5
    experimental = preview(pin(path, EXPERIMENT))
    assert experimental["allowed"] == "gpu" and experimental["peak_queue"] == 13
    restored = preview(rollback(path))
    assert restored == initial
    # Roll back only the estimator, leaving the predictive policy in place.
    with_persistence = Pin("predictive", "persistence-v1")
    pin(path, with_persistence)
    pin(path, EXPERIMENT)
    assert preview(rollback(path)) == initial and read(path) == with_persistence
    # Roll back only the selector, leaving trend measurements in place.
    shadow_only = Pin("reactive", "trend-v1")
    pin(path, shadow_only)
    pin(path, EXPERIMENT)
    controlled = preview(rollback(path))
    assert controlled["allowed"] == "mac" and controlled["peak_queue"] == 13
    for result in (initial, experimental, restored, controlled):
        assert result["private"] == result["stale"] == "mac"
        assert result["no_credit"] is None
