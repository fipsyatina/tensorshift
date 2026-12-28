"""Recompute the archived passive results and validation selection without dispatch."""

import gzip
import json
from hashlib import sha256
from pathlib import Path

from tensorshift.evaluation.predictive import encode
from tensorshift.forecasting.estimator import ESTIMATORS
from tensorshift.research_v2.forecast import MODELS
from tensorshift.research_v2.scoring import passive_report, select
from tensorshift.research_v2.simulation import Result
from tensorshift.research_v2.study import FORECAST, POLICY, frozen
from tensorshift.research_v2.workload import Trace


def recompute(path: Path, models, traces):
    samples = json.loads(gzip.decompress(path.read_bytes()))
    if [r["trace"] for r in samples] != [
        {k: v for k, v in t.items() if k != "arms"} for t in traces
    ]:
        raise ValueError("Passive trace roster mismatch")
    pairs = []
    for r in samples:
        t = r["trace"]
        trace = Trace(
            t["profile"], t["repeat"], t["seed"], t["epoch"], (), t["arrivals_digest"]
        )
        result = Result([], r["outcomes"], {}, tuple(r["queue"]))
        pairs.append((trace, result))
    return passive_report(pairs, models)


def main():
    lock = frozen()
    validation = json.loads((POLICY / "validation.json").read_bytes())
    dev = recompute(
        FORECAST / "validation-samples.json.gz", MODELS, validation["traces"]
    )
    dev["calibration"] = recompute(
        FORECAST / "calibration-samples.json.gz",
        MODELS,
        validation["calibration_traces"],
    )
    if (
        select(dev) != lock["model"]
        or encode(dev) != (FORECAST / "validation.json").read_bytes()
    ):
        raise ValueError("Passive development results differ")
    manifest = json.loads((POLICY / "manifest.json").read_bytes())
    passive = json.loads((FORECAST / "manifest.json").read_bytes())
    if (
        passive["freeze"] != manifest["freeze"]
        or passive["traces"] != manifest["traces"]
    ):
        raise ValueError("Different passive and routing manifests")
    for name in (
        "protocol.md",
        "validation.json",
        "report.json",
        "samples.json.gz",
        "calibration-samples.json.gz",
        "validation-samples.json.gz",
    ):
        if (
            sha256((FORECAST / name).read_bytes()).hexdigest()
            != passive["hashes"][name]
        ):
            raise ValueError(f"Different forecast evidence {name}")
    samples = FORECAST / "samples.json.gz"
    if sha256(samples.read_bytes()).hexdigest() != manifest["hashes"][samples.name]:
        raise ValueError("Passive sample digest mismatch")
    report = recompute(samples, (*ESTIMATORS, lock["model"]), manifest["traces"])
    if (
        encode(report) != (FORECAST / "report.json").read_bytes()
        or sha256(encode(report)).hexdigest() != manifest["hashes"]["forecast.json"]
    ):
        raise ValueError("Final passive results differ")
    print(json.dumps(report["episodes"]["all"], indent=2))


if __name__ == "__main__":
    main()
