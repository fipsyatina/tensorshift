"""Twenty public inputs, paired across unloaded and already loaded states."""

import json
import os
import time
from pathlib import Path
from statistics import median

import httpx
import psutil

from tensorshift.adapters.ollama import MODEL, OPTIONS, REVISION, Ollama
from tensorshift.domain import Request
from tensorshift.evaluation import verify
from tensorshift.orders import classify
from tensorshift.services.dispatcher import dispatch


def sample():
    observed = time.time()
    cpu = psutil.cpu_percent()
    memory = psutil.virtual_memory()
    return dict(
        observed_at=observed,
        available_at=time.time(),
        cpu_pct=cpu,
        available_bytes=memory.available,
        queue=0,
        active=0,
        wait_ms=0,
    )


def main():
    directory = Path("reports/local-smoke")
    directory.mkdir(parents=True, exist_ok=True)
    adapter = Ollama(int(os.environ["TS_OLLAMA_PORT"]))
    assert adapter.probe()
    rows = []
    psutil.cpu_percent()
    with httpx.Client(base_url=adapter.base, trust_env=False, timeout=5) as client:
        runtime = client.get("/api/version").json()["version"]

        def loaded():
            return [
                m
                for m in client.get("/api/ps").raise_for_status().json()["models"]
                if m["digest"] == REVISION
            ]

        for i in range(20):
            cents = 110 + i * 37
            tail = "ITEM 1 pen USD 1.00\n" if i % 2 else ""
            total = cents + (100 if tail else 0)
            code = f"TS-{60000 + i}"
            text = f"Order {code}\nITEM 1 pad USD {cents // 100}.{cents % 100:02d}\n{tail}Total USD {total // 100}.{total % 100:02d}."
            assert classify(text) == ("multi" if tail else "single")
            for mode in ("cold", "warm"):
                assert bool(loaded()) == (mode == "warm")
                before = sample()
                job = dispatch(
                    Request(text, stratum=classify(text)),
                    (adapter,),
                    baseline="ollama",
                    fallback=False,
                )
                after = sample()
                running = loaded()
                verdict = (
                    verify(
                        job.content,
                        {"order_id": code, "total_cents": total, "currency": "USD"},
                    )
                    if job.content
                    else None
                )
                row = dict(
                    case=i,
                    mode=mode,
                    stratum=classify(text),
                    status=job.status,
                    verified=verdict,
                    elapsed_ms=job.elapsed_ms,
                    estimate_nusd=job.cost_nusd,
                    invoice_nusd=None,
                    energy_j=None,
                    prompt_tokens=job.attempts[0].reply.usage.prompt_tokens,
                    output_tokens=job.attempts[0].reply.usage.completion_tokens,
                    runtime_ns=adapter.timing,
                    before=before,
                    after=after,
                    vram_bytes=running[0]["size_vram"] if running else None,
                    runtime_context=running[0]["context_length"] if running else None,
                )
                rows.append(row)
                print(i, mode, job.status, verdict, job.elapsed_ms, flush=True)
            client.post(
                "/api/generate", json={"model": MODEL, "keep_alive": 0, "stream": False}
            ).raise_for_status()
            for _ in range(100):
                if not loaded():
                    break
                time.sleep(0.05)
    assert len(rows) == adapter.calls == 40
    report = {
        "evidence": "actual local inference",
        "model": MODEL,
        "digest": REVISION,
        "runtime": runtime,
        "options": OPTIONS,
        "platform": "Apple M6 arm64",
        "host_bytes": psutil.virtual_memory().total,
        "summary": {},
        "observations": rows,
    }
    for mode in ("cold", "warm"):
        subset = [r for r in rows if r["mode"] == mode]
        latency = sorted(r["elapsed_ms"] for r in subset)
        success = sum(r["verified"] is True for r in subset)
        cost = (
            sum(r["estimate_nusd"] for r in subset)
            if all(r["estimate_nusd"] is not None for r in subset)
            else None
        )
        report["summary"][mode] = dict(
            jobs=len(subset),
            verified=success,
            median_ms=median(latency),
            p95_ms=latency[18],
            estimate_nusd=cost,
            estimate_per_verified_nusd=cost / success
            if cost is not None and success
            else None,
        )
    (directory / "observations.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report["summary"])


if __name__ == "__main__":
    main()
