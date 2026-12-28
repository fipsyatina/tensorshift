"""Simulate the hardware sampler clock without starting Ollama or doing real work."""

import json
import runpy
from types import SimpleNamespace

import pytest

from tensorshift.adapters.ollama import REVISION, Ollama
from tensorshift.domain import Reply, Usage


class Clock:
    def __init__(self):
        self.now = 0

    def sleep(self, seconds):
        self.now += round(seconds * 1e9)

    def monotonic_ns(self):
        return self.now


@pytest.fixture
def local(monkeypatch):
    namespace = runpy.run_path("scripts/r04-local.py")
    clock = Clock()
    sensors = SimpleNamespace(
        cpu_percent=lambda: 4,
        virtual_memory=lambda: SimpleNamespace(available=4 * 2**30),
    )
    collect = namespace["collect"]
    monkeypatch.setitem(collect.__globals__, "time", clock)
    monkeypatch.setitem(collect.__globals__, "psutil", sensors)
    adapter = Ollama(11435, available=True)

    def complete(request, timeout_ms):
        assert request.privacy == "local_only" and request.cap_nusd == 500_000
        assert request.max_tokens == 128 and timeout_ms == 5_000
        case, expected = namespace["order"](adapter.calls)
        assert case.text == request.text
        adapter.calls += 1
        clock.sleep(0.2)
        return Reply(json.dumps(expected), Usage(20_000, "local_estimate"), 200)

    def get(path):
        assert path == "/api/ps"
        models = [{"digest": REVISION}] if adapter.calls else []
        return SimpleNamespace(
            raise_for_status=lambda: SimpleNamespace(json=lambda: {"models": models})
        )

    monkeypatch.setattr(adapter, "complete", complete)
    report = {"samples": [], "jobs": []}
    return SimpleNamespace(
        run=lambda: collect(adapter, SimpleNamespace(get=get), report),
        sensors=sensors,
        adapter=adapter,
        report=report,
    )


def test_local_trace_grid_and_redaction(local):
    assert local.run() == "complete"
    jobs, samples = local.report["jobs"], local.report["samples"]
    assert len(jobs) == local.adapter.calls == 130
    assert len(samples) == 121 + 130
    assert samples[-1]["observed_ms"] == 600_000
    assert all(j["timely_verified"] and j["attempts"] == 1 for j in jobs)
    assert sum(j["resident_before"] for j in jobs) == 129
    assert [j["wait_ms"] for j in jobs if j["waiting_ahead"]] == [200] * 10
    assert all(
        word not in json.dumps(local.report) for word in ("ITEM", "TS-", "order_id")
    )


@pytest.mark.parametrize("reason", ["cpu_pressure", "low_headroom"])
def test_pressure_blocks_first_offer(local, reason):
    if reason == "cpu_pressure":
        local.sensors.cpu_percent = lambda: 85
    else:
        local.sensors.virtual_memory = lambda: SimpleNamespace(available=3 * 2**30 - 1)
    assert local.run() == reason
    assert local.adapter.calls == 0


def test_pressure_at_first_paired_arrival_halts_before_second_dispatch(local):
    local.sensors.cpu_percent = lambda: 90 if local.adapter.calls == 7 else 5
    assert local.run() == "cpu_pressure"
    assert local.adapter.calls == 7
    assert local.report["jobs"][-1]["tick_s"] == 30


def test_audit_rejects_missing_grid_sample(local):
    from hashlib import sha256
    from pathlib import Path

    report = local.report
    report.update(
        stop=local.run(),
        calls=local.adapter.calls,
        energy_j=None,
        invoice_nusd=None,
        protocol_sha256=sha256(
            Path("reports/forecast-v2/local/protocol.md").read_bytes()
        ).hexdigest(),
        collector_sha256=sha256(Path("scripts/r04-local.py").read_bytes()).hexdigest(),
    )
    audit = runpy.run_path("reports/forecast-v2/local/summarize.py")["summarize"]
    windows = audit(report)["windows"]
    assert [w["offered"] for w in windows] == [65, 65]
    assert [w["grid_samples"] for w in windows] == [61, 61]
    report["samples"].pop(-1)
    with pytest.raises(AssertionError):
        audit(report)
