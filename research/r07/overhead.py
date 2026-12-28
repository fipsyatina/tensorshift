"""Measure replay cost outside deterministic artifacts in fresh processes."""

import gzip
import json
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path
from statistics import median

from research.r05.study import encode, put
from tensorshift.evaluation.predictive import Row
from tensorshift.evaluation.predictive import encode as compact

from .observer import MODELS, observe, packed, telemetry
from .study import ROOT, require_lock


def measure(step: int) -> Row:
    with gzip.open(ROOT / "development/calibration/events.jsonl.gz", "rb") as stream:
        data = [
            (t["jobs"], raw["epoch"], t["issued"][str(step)])
            for raw in map(json.loads, stream)
            for t in raw["twins"].values()
        ]
    start = time.perf_counter_ns()
    cpu = time.process_time_ns()
    total = forecasts = 0
    for jobs, epoch, reference in data:
        samples = telemetry(jobs, epoch, step)
        total += sum(len(compact(packed(b))) for b in samples[: 900 // step])
        issued = observe(samples, epoch, step)
        forecasts += len(issued) * len(MODELS)
        if issued != reference:
            raise ValueError("Different calibration replay")
    cpu = time.process_time_ns() - cpu
    wall = time.perf_counter_ns() - start
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    hours = len(data) * 900 / 3600
    return dict(
        cpu_s_h=cpu / 1e9 / hours,
        wall_s_h=wall / 1e9 / hours,
        bytes_h=total / hours,
        peak_bytes=rss if sys.platform == "darwin" else rss * 1024,
        forecasts_h=forecasts / hours,
    )


def benchmark(output: Path) -> None:
    require_lock(ROOT)
    output.mkdir(parents=True, exist_ok=False)
    runs: dict[str, list[Row]] = {"5": [], "15": []}
    for i in range(5):
        for key in ("5", "15") if i % 2 == 0 else ("15", "5"):
            runs[key].append(
                json.loads(
                    subprocess.check_output(
                        [sys.executable, "-m", "research.r07.overhead", key]
                    )
                )
            )
    stats: Row = {}
    for key, rows in runs.items():
        stats[key] = {}
        for field in rows[0]:
            values = [r[field] for r in rows]
            stats[key][field] = dict(
                low=min(values), median=median(values), high=max(values)
            )
    ratios = {k: stats["5"][k]["median"] / stats["15"][k]["median"] for k in stats["5"]}
    passed = all(
        ratios[k] <= limit
        for k, limit in zip(
            ("cpu_s_h", "wall_s_h", "bytes_h", "peak_bytes"), (4, 4, 4, 2)
        )
    )
    put(
        output / "overhead.json",
        encode(
            dict(
                system=platform.system(),
                machine=platform.machine(),
                repeats=runs,
                summary=stats,
                ratio=ratios,
                guard=passed,
            )
        ),
    )


if __name__ == "__main__":
    print(json.dumps(measure(int(sys.argv[1]))))
