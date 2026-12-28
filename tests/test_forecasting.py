import json
from dataclasses import asdict, replace

import pytest

from tensorshift.forecasting.estimator import Context, Signal, issue
from tensorshift.forecasting.score import reconcile, summary

GIB = 2**30
NOON = 1767268800
CTX = Context("mac", "unified", cadence_s=60)


def signal(offset):
    future = offset > 0
    return Signal(
        NOON + offset,
        NOON + offset,
        10 if future else 8,
        GIB if future else 3 * GIB // 2,
        10,
        10,
        3_000_000 if future else 2_400_000,
        850,
        CTX,
    )


PAST = [signal(t) for t in (-120, -60, 0)]
FUTURE = [signal(t) for t in range(60, 301, 60)]


def test_late_sample():
    original = issue(PAST, NOON, CTX)
    assert original.fresh(NOON) and not original.fresh(NOON + 31)
    assert not original.fresh(NOON - 1)
    late = replace(PAST[1], available_at=NOON + 120, queue=100)
    future = replace(FUTURE[0], arrivals=20000)
    altered = issue(PAST + [late, future], NOON, CTX)
    assert json.dumps(asdict(original)) == json.dumps(asdict(altered))
    assert issue(PAST, NOON + 31, CTX).reason == "stale"
    assert not issue(PAST[:2], NOON, CTX).fresh(NOON)


def test_clock_fixture():
    forecast = issue(PAST, NOON, CTX)
    assert (forecast.peak_queue, forecast.min_headroom_bytes, forecast.spend_nusd) == (
        8,
        3 * GIB // 2,
        12_000_000,
    )
    assert reconcile(forecast, FUTURE, NOON + 299)["status"] == "pending"
    result = reconcile(forecast, FUTURE, NOON + 300)
    assert result["status"] == "mature"
    assert result["errors"] == {
        "queue": 2,
        "memory": GIB // 2,
        "spend": 3_000_000,
        "latency": 1700,
    }
    assert result == reconcile(forecast, FUTURE, NOON + 300)


def test_intervened_window():
    forecast = issue(PAST, NOON, CTX)
    quiet = [replace(s, queue=0) for s in FUTURE]
    regular = reconcile(forecast, quiet, NOON + 300)
    changed = reconcile(forecast, quiet, NOON + 300, intervened=("queue", "latency"))
    assert (
        changed["observed"]["queue"] == 0 and changed["observed"]["spend"] == 15_000_000
    )
    assert not changed["eligible"]["queue"] and changed["eligible"]["memory"]
    assert summary([regular, regular])["queue"]["fp"] == 1
    with pytest.raises(ValueError):
        summary([regular, changed])
    assert summary([changed])["queue"]["fp"] == 0
    assert summary([changed])["queue"]["precision"] is None


def test_delayed_receipt_and_sensor_gap():
    forecast = issue(PAST, NOON, CTX)
    held = replace(FUTURE[0], spend_nusd=None, headroom_bytes=None)
    receipt = replace(held, spend_nusd=3_000_000, available_at=NOON + 350)
    readings = [held, receipt, *FUTURE[1:]]
    before = reconcile(forecast, readings, NOON + 300)
    after = reconcile(forecast, readings, NOON + 350, version=2)
    assert before["observed"]["spend"] is None and before["eligible"]["queue"]
    assert after["observed"]["spend"] == 15_000_000 and after["version"] == 2
    assert not after["eligible"]["memory"]
    mismatched = [replace(s, context=replace(CTX, profile="v2")) for s in FUTURE]
    assert not any(reconcile(forecast, mismatched, NOON + 300)["eligible"].values())
    with pytest.raises(ValueError):
        replace(PAST[0], available_at=NOON - 130)


def test_accounting_unchanged_after_intervention():
    f = issue(PAST, NOON, CTX)
    changed = [
        replace(s, context=replace(CTX, allocation="diverted"))
        if s.observed_at >= NOON + 120
        else s
        for s in FUTURE
    ]
    result = reconcile(f, changed, NOON + 300)
    assert (
        not any(result["eligible"].values())
        and result["observed"]["spend"] == 15_000_000
    )
    assert summary([result])["memory"]["intervened"] == 1


def test_chronological_split(tmp_path):
    from tensorshift.forecasting.study import PERIOD, START, origins, run

    stop = START + PERIOD
    assert all(t + 300 < stop for t in origins(START, stop))
    report = run(tmp_path, validation=True)
    assert set(report["periods"]) == {"calibration", "validation"}
    assert report["periods"]["validation"]["purged_per_model"] == 5
    issued = [
        json.loads(line)
        for line in (tmp_path / "issued.jsonl").read_text().splitlines()
    ]
    assert len(issued) == 54 * 2 * 2
    for f in issued:
        assert all(
            s["observed_at"] <= s["available_at"] <= f["issued_at"]
            for s in f["features"]
        )
        assert f["horizon_end"] < START + 2 * PERIOD
        assert not f["issued_at"] < stop <= f["horizon_end"]
