"""Verify the frozen roster and repeat the paired analysis from archived cohorts."""

import argparse
import gzip
import json
from hashlib import sha256
from pathlib import Path

from tensorshift.evaluation.predictive import encode
from tensorshift.research_v2.paired import compare
from tensorshift.research_v2.study import POLICY, frozen, roster, size


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--reproduction",
        type=Path,
        help="Also compare every output of a new final execution",
    )
    args = parser.parse_args()
    lock = frozen()
    manifest = json.loads((POLICY / "manifest.json").read_bytes())
    if encode(lock) != encode(manifest["freeze"]):
        raise ValueError("Incorrect freeze")
    for validation in (True, False):
        path = POLICY / ("validation-runs.json.gz" if validation else "runs.json.gz")
        report = POLICY / ("validation.json" if validation else "report.json")
        study = json.loads(report.read_bytes())
        runs = json.loads(gzip.decompress(path.read_bytes()))
        if validation:
            if size(runs) != lock["size"]:
                raise ValueError("Invalid repeat count")
        else:
            if study["traces"] != manifest["traces"]:
                raise ValueError("Trace metadata differ")
            for p in (path, report):
                if sha256(p.read_bytes()).hexdigest() != manifest["hashes"][p.name]:
                    raise ValueError("Frozen cohort digest mismatch")
        roster(
            study["traces"],
            runs,
            lock["design"]["validation_repeats"]
            if validation
            else lock["size"]["repeats"],
        )
        actual = compare(runs)
        if actual != study["comparison"]:
            raise ValueError("Paired results differ")
        print(
            json.dumps(
                dict(
                    stage=report.name,
                    failed=actual["failed_gates"],
                    primary=actual["effects"]["v2-reactive"]["mix"],
                ),
                indent=2,
            )
        )
    if args.reproduction:
        if (args.reproduction / "manifest.json").read_bytes() != encode(manifest):
            raise ValueError("Manifest drift")
        for name, digest in manifest["hashes"].items():
            if sha256((args.reproduction / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Different reproduction file {name}")
        print(f"Identical manifest and {len(manifest['hashes'])} deterministic outputs")


if __name__ == "__main__":
    main()
