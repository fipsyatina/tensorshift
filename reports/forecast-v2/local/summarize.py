"""Audit the measured trace and print window-level coverage and timings."""

import json
import math
import sys
from hashlib import sha256
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent


def p95(items):
    return sorted(items)[math.ceil(len(items) * 0.95) - 1]


def summarize(report):
    assert report["stop"] == "complete"
    assert report["energy_j"] is None and report["invoice_nusd"] is None
    assert (
        report["collector_sha256"]
        == sha256((HERE.parents[2] / "scripts/r04-local.py").read_bytes()).hexdigest()
    )
    assert (
        report["protocol_sha256"]
        == sha256((HERE / "protocol.md").read_bytes()).hexdigest()
    )
    jobs = report["jobs"]
    samples = report["samples"]
    grid = [s for s in samples if s["phase"] == "grid"]
    assert [s["tick_s"] for s in grid] == list(range(0, 601, 5))
    assert len(samples) == 251
    assert len(jobs) == report["calls"] == 130
    assert all(
        s["observed_ms"] <= s["available_ms"]
        and s["available_bytes"] >= 3 * 2**30
        and s["cpu_pct"] < 85
        for s in samples
    )
    assert all(
        left["available_ms"] <= right["observed_ms"]
        for left, right in zip(samples, samples[1:])
    )
    assert all(0 <= s["observed_ms"] - 1000 * s["tick_s"] <= 1000 for s in grid)
    by_tick = {s["tick_s"]: s["available_ms"] for s in grid}
    for index, j in enumerate(jobs):
        assert j["case"] == index and j["attempts"] == 1
        assert j["status"] == "succeeded"
        assert 0 <= j["estimate_nusd"] <= 500_000
        assert 0 <= j["wait_ms"] <= 1000
        assert 0 <= j["service_ms"] <= 2000
        assert math.isclose(
            j["offered_ms"] + j["wait_ms"] + j["service_ms"], j["completed_ms"]
        )
        assert by_tick[j["tick_s"]] <= j["offered_ms"] <= j["tick_s"] * 1000 + 1000
        assert j["completed_ms"] <= by_tick[j["tick_s"] + 5]
    assert [j["tick_s"] for j in jobs] == sorted(
        list(range(0, 600, 5)) + list(range(30, 600, 60))
    )
    assert [j["tick_s"] for j in jobs if j["waiting_ahead"]] == list(range(30, 600, 60))
    for before, after in zip(jobs, jobs[1:]):
        if after["waiting_ahead"]:
            assert before["offered_ms"] == after["offered_ms"]
            assert before["completed_ms"] <= after["offered_ms"] + after["wait_ms"]

    def window(start, end):
        subset = [j for j in jobs if start <= j["tick_s"] < end]
        observed = [
            s
            for s in samples
            if start <= s["tick_s"] < end
            or (s["tick_s"] == end and s["phase"] == "grid")
        ]
        points = [s["observed_ms"] for s in observed if s["phase"] == "grid"]
        return dict(
            scheduled_s=[start, end],
            grid_samples=len(points),
            scheduled_samples=(end - start) // 5 + 1,
            max_grid_gap_ms=max(b - a for a, b in zip(points, points[1:])),
            samples_including_post_dispatch=len(observed),
            minimum_headroom_bytes=min(s["available_bytes"] for s in observed),
            peak_host_cpu_pct=max(s["cpu_pct"] for s in observed),
            offered=len(subset),
            delivered=sum(j["status"] == "succeeded" for j in subset),
            timely_verified=sum(j["timely_verified"] for j in subset),
            paired_queued=sum(j["waiting_ahead"] for j in subset),
            max_offer_lag_ms=max(j["offered_ms"] - 1000 * j["tick_s"] for j in subset),
            median_wait_ms=median(j["wait_ms"] for j in subset),
            p95_wait_ms=p95([j["wait_ms"] for j in subset]),
            median_service_ms=median(j["service_ms"] for j in subset),
            p95_service_ms=p95([j["service_ms"] for j in subset]),
            resident_before=sum(j["resident_before"] for j in subset),
            estimated_nusd=sum(j["estimate_nusd"] for j in subset),
        )

    return dict(
        elapsed_from_origin_ms=grid[-1]["available_ms"],
        first_grid_observed_ms=grid[0]["observed_ms"],
        last_grid_observed_ms=grid[-1]["observed_ms"],
        windows=[window(0, 300), window(300, 600)],
        whole_trace=window(0, 600),
        invoice_nusd=None,
        energy_j=None,
    )


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "trace.json"
    print(json.dumps(summarize(json.loads(path.read_text())), indent=2))
