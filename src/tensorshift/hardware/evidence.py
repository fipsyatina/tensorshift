"""Reconcile the M09 resource trace and the separate emulated placement matrix."""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from statistics import median
from typing import Any

from .profiles import Reading, Target, guard

TRACE = Path("reports/local-smoke/observations.json")
MATRIX = Path("reports/hardware-v1/matrix.json")
GIB = 1 << 30


def measured(source: bytes) -> dict[str, Any]:
    raw = json.loads(source)
    rows = raw["observations"]
    if (
        raw["evidence"] != "actual local inference"
        or raw["platform"] != "Apple M6 arm64"
        or raw["model"] != "qwen2.5:0.5b"
        or raw["runtime"] != "0.40.26"
        or raw["digest"]
        != "a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67"
        or len(rows) != 40
        or raw["options"]["num_ctx"] != 2048
    ):
        raise ValueError("Unexpected local smoke profile")
    profiles = {}
    for mode in ("cold", "warm"):
        subset = [r for r in rows if r["mode"] == mode]
        if len(subset) != 20 or len({r["case"] for r in subset}) != 20:
            raise ValueError("Incomplete paired smoke run")
        profile = Target(
            "mac-" + mode,
            "apple_silicon",
            "host",
            raw["digest"],
            500_000,
            runtime="Ollama " + raw["runtime"],
            precision="Q4_K_M",
            load_state=mode,
            backend_revision="ollama-local-v1",
            profile_version="m09-m6-v1",
            price_version="local-100-nusd-ms-v1",
            queue_limit=0,
        )
        verified = sum(
            r["status"] == "succeeded"
            and r["verified"] is True
            and r["elapsed_ms"] <= 5000
            for r in subset
        )
        costs = [r["estimate_nusd"] for r in subset if r["estimate_nusd"] is not None]
        estimates = sum(costs) if len(costs) == len(subset) else None
        elapsed = [r["elapsed_ms"] for r in subset]
        profiles[mode] = {
            "profile": asdict(profile),
            "jobs": len(subset),
            "timely_verified": verified,
            "elapsed_p50_ms": median(elapsed),
            "elapsed_p95_ms": sorted(elapsed)[18],
            "local_estimate_nusd": estimates,
            "estimated_nusd_per_timely_verified": estimates / verified
            if estimates is not None and verified
            else None,
            "invoice_nusd": None,
            "energy_j": None,
        }
    samples = []
    last: float | None = None
    for row in rows:
        mode = row["mode"]
        if (
            row["runtime_context"] != 2048
            or row["invoice_nusd"] is not None
            or row["energy_j"] is not None
        ):
            raise ValueError("Unexpected scope or deployment")
        for stage in ("before", "after"):
            s = row[stage]
            observed = s["observed_at"]
            cadence: float | None = None if last is None else observed - last
            sample = Reading(
                "mac-" + mode,
                observed,
                s["available_at"],
                s["queue"],
                s["active"],
                s["wait_ms"],
                row["elapsed_ms"] if stage == "after" else None,
                memory=(("unified", s["available_bytes"]),),
                utilization=(("host_cpu", s["cpu_pct"] / 100), ("apple_gpu", None)),
                source="psutil+serial-harness",
                profile_version="m09-m6-v1",
                cadence_s=cadence,
            )
            samples.append(sample)
            last = observed
    cadence_s = [s.cadence_s for s in samples if s.cadence_s is not None]
    memory = [
        v
        for s in samples
        for pool, v in s.memory
        if pool == "unified" and v is not None
    ]
    cpu = [
        v
        for s in samples
        for name, v in s.utilization
        if name == "host_cpu" and v is not None
    ]
    duration = samples[-1].observed_at - samples[0].observed_at
    return {
        "source": str(TRACE),
        "sha256": hashlib.sha256(source).hexdigest(),
        "platform": raw["platform"],
        "host_bytes": raw["host_bytes"],
        "profiles": profiles,
        "scope": "host CPU and shared-memory samples around serial jobs",
        "samples": len(samples),
        "first_utc_epoch_s": samples[0].observed_at,
        "last_utc_epoch_s": samples[-1].observed_at,
        "duration_s": duration,
        "cadence_min_median_max_s": [min(cadence_s), median(cadence_s), max(cadence_s)],
        "max_age_at_availability_s": max(
            s.available_at - s.observed_at for s in samples
        ),
        "memory_coverage": len(memory) / len(samples),
        "minimum_available_bytes": min(memory),
        "peak_host_cpu_fraction": max(cpu),
        "host_cpu_coverage": len(cpu) / len(samples),
        "apple_gpu_utilization": None,
        "ollama_reported_vram_bytes": sorted(
            {r["vram_bytes"] for r in rows if r["vram_bytes"] is not None}
        ),
        "completed_per_s": sum(r["status"] == "succeeded" for r in rows) / duration,
        "max_offered_queue": max(s.queue for s in samples if s.queue is not None),
        "max_boundary_active": max(s.active for s in samples if s.active is not None),
        "max_harness_wait_ms": max(s.wait_ms for s in samples if s.wait_ms is not None),
        "energy_coverage": 0.0,
    }


def fixtures() -> list[dict[str, Any]]:
    """Static sensor emulation only. Every placement keeps its actual privacy rules."""
    rows = []
    for kind, placement, needs, price, ms in (
        ("apple_silicon", "host", (("unified", GIB),), 3_000_000, 400),
        ("cpu", "host", (("unified", GIB),), 4_000_000, 1200),
        ("nvidia", "remote", (("ram", GIB), ("vram", 2 * GIB)), 6_000_000, 200),
        ("api", "provider", (), 10_000_000, 100),
    ):
        target = Target(
            "test-" + kind,
            kind,
            placement,
            "fixture-v1",
            price,
            quality=0.95,
            requirements=needs,
            allowlisted=True,
            load_state="warm",
        )
        sensor = Reading(
            target.target_id,
            0,
            1,
            1,
            1,
            ms,
            ms,
            rate_per_s=1000 / ms,
            memory=tuple((pool, amount * 2) for pool, amount in needs),
            utilization=((kind, 0.78 if kind == "apple_silicon" else None),),
            oldest_wait_ms=10,
            source="emulated",
        )
        decisions = {}
        for privacy in ("local_only", "allowed"):
            reason = guard(
                target,
                sensor,
                now=1,
                privacy=privacy,
                allow_external=True,
                budget_nusd=20_000_000,
                remaining_ms=10_000,
            )
            decisions[privacy] = reason or "eligible"
        rows.append(
            {
                "target": asdict(target),
                "reading": asdict(sensor),
                "decisions": decisions,
                "external_sends": 0,
                "energy_j": None,
            }
        )
    return rows


def main() -> None:
    report = {"measured": measured(TRACE.read_bytes()), "emulated": fixtures()}
    MATRIX.parent.mkdir(parents=True, exist_ok=True)
    MATRIX.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
