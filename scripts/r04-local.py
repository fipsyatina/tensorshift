"""Bounded local hardware observation. Run only through scripts/model-local.py."""

import argparse
import json
import os
import signal
import time
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import httpx
import psutil

from tensorshift.adapters.ollama import MODEL, OPTIONS, REVISION, Ollama
from tensorshift.domain import Request
from tensorshift.evaluation import verify
from tensorshift.orders import classify
from tensorshift.services.dispatcher import dispatch

DURATION_S = 600
PERIOD_S = 5
PROTOCOL = Path("reports/forecast-v2/local/protocol.md")


def stop_reason(memory, cpu):
    if memory < 3 * 2**30:
        return "low_headroom"
    if cpu >= 85:
        return "cpu_pressure"
    return None


def orders_at(tick):
    if tick == DURATION_S:
        return 0
    return 2 if tick % 60 == 30 else 1


def order(index):
    code = f"TS-{80000 + index}"
    cents = 120 + 13 * index
    extra = "ITEM 1 ink USD 1.00\n" if index % 2 else ""
    total = cents + (100 if extra else 0)
    text = (
        f"Order {code}\nITEM 1 pad USD {cents // 100}.{cents % 100:02d}\n"
        f"{extra}Total USD {total // 100}.{total % 100:02d}."
    )
    return Request(text, stratum=classify(text), cap_nusd=500_000), {
        "order_id": code,
        "total_cents": total,
        "currency": "USD",
    }


def collect(adapter, client, report):
    def resident():
        models = client.get("/api/ps").raise_for_status().json()["models"]
        return next((m for m in models if m["digest"] == REVISION), None)

    samples, jobs = report["samples"], report["jobs"]
    psutil.cpu_percent()
    time.sleep(0.2)
    report["origin_utc"] = datetime.now(UTC).isoformat()
    origin = time.monotonic_ns()

    def elapsed():
        return (time.monotonic_ns() - origin) / 1e6

    def sample(tick, phase):
        start = elapsed()
        memory = psutil.virtual_memory().available
        cpu = psutil.cpu_percent()
        samples.append(
            dict(
                tick_s=tick,
                phase=phase,
                observed_ms=start,
                available_ms=elapsed(),
                available_bytes=memory,
                cpu_pct=cpu,
            )
        )
        return stop_reason(memory, cpu)

    for tick in range(0, DURATION_S + 1, PERIOD_S):
        time.sleep(max(0, tick - elapsed() / 1000))
        if issue := sample(tick, "grid"):
            return issue
        offered = elapsed()
        if offered - tick * 1000 > 1000:
            return "schedule_lag"
        if tick % 60 == 0:
            print(tick, "seconds,", len(jobs), "completed", flush=True)
        for offset in range(orders_at(tick)):
            request, expected = order(len(jobs))
            loaded = resident() is not None
            start = elapsed()
            if start - offered > 1000:
                return "dispatch_lag"
            outcome = dispatch(request, (adapter,), baseline="ollama", fallback=False)
            end = elapsed()
            pressure = sample(tick, "post")
            jobs.append(
                dict(
                    case=len(jobs),
                    tick_s=tick,
                    offered_ms=offered,
                    waiting_ahead=offset,
                    wait_ms=start - offered,
                    service_ms=end - start,
                    completed_ms=end,
                    resident_before=loaded,
                    status=outcome.status,
                    timely_verified=end - offered <= 10_000
                    and bool(outcome.content)
                    and verify(outcome.content, expected),
                    attempts=len(outcome.attempts),
                    estimate_nusd=outcome.cost_nusd,
                    runtime_ns=adapter.timing,
                )
            )
            if pressure:
                return pressure
            if outcome.status != "succeeded" or len(outcome.attempts) != 1:
                return "delivery_failure"
            if end - start > 2000:
                return "slow_service"
            if len(jobs) == 1:
                observed = resident()
                if not observed:
                    return "residency_unknown"
                report["runtime_context"] = observed.get("context_length")
                report["runtime_accelerator_bytes"] = observed.get("size_vram")
    return "complete"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    target = parser.parse_args().output
    if target.exists():
        raise SystemExit("A fresh output path is required")
    signal.alarm(620)
    adapter = Ollama(int(os.environ["TS_OLLAMA_PORT"]))
    if not adapter.probe():
        raise SystemExit("Pinned local model unavailable")
    with httpx.Client(base_url=adapter.base, trust_env=False, timeout=1) as client:
        report = dict(
            evidence="measured private loopback",
            model=MODEL,
            revision=REVISION,
            protocol_sha256=sha256(PROTOCOL.read_bytes()).hexdigest(),
            collector_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
            runtime=client.get("/api/version").raise_for_status().json()["version"],
            options={**OPTIONS, "num_predict": 128},
            host_bytes=psutil.virtual_memory().total,
            energy_j=None,
            invoice_nusd=None,
            samples=[],
            jobs=[],
        )
        report["stop"] = collect(adapter, client, report)
        report["calls"] = adapter.calls
    with target.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    if report["stop"] != "complete":
        raise SystemExit(report["stop"])


if __name__ == "__main__":
    main()
