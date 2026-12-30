"""Rebuild or check the offline lab's aggregate data from the public R04 study."""

import argparse
import csv
import gzip
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from tensorshift.evaluation.paired import Row, _summarize
from tensorshift.research_v2 import paired

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data.js"
# Same inventory seal as scripts/public-evidence.py. Only two public files are needed.
INVENTORY_SHA = "5e2ee2df03011506be762e3192836a7376f677a913513bb3c82dc4130dd420be"
FIELDS = ("submitted", "timely_verified", "denied", "known_nusd", *paired.PRICES)


def read_sources(root: Path) -> tuple[bytes, bytes]:
    inventory = (root / "evidence/public-inputs.csv").read_bytes()
    if sha256(inventory).hexdigest() != INVENTORY_SHA:
        raise ValueError("Unexpected public inventory")
    pins = {r["path"]: r for r in csv.DictReader(inventory.decode().splitlines())}

    def checked(filename: str) -> bytes:
        name = f"reports/predictive-v2/{filename}"
        data = (root / name).read_bytes()
        if sha256(data).hexdigest() != pins[name]["sha256"]:
            raise ValueError(f"Unexpected R04 input: {filename}")
        return data

    return checked("runs.json.gz"), checked("report.json")


def aggregate(rows: list[Row], comparison: Row) -> Row:
    """Reconcile the archived totals, then keep raw counts for reweighting."""
    if any(r["unknown_charges"] or r["verified_coverage"] != 1 for r in rows):
        raise ValueError("Incomplete R04 charges or verdicts")
    index, repeats = paired._index(rows)
    if len(repeats) != comparison["repeats_per_profile"]:
        raise ValueError("Missing R04 repeats")
    profiles: Row = {}
    for group, workloads in paired.GROUPS.items():
        for arm in paired.ARMS:
            for stratum in paired.STRATA:
                runs = [index[p, i, arm, stratum] for p in workloads for i in repeats]
                totals = _summarize(index, repeats, workloads, arm, stratum)
                for target in paired.PRICES:
                    totals[target] = sum(r[target] for r in runs)
                if totals != comparison["totals"][group][arm][stratum]:
                    raise ValueError(f"R04 report mismatch: {group}/{arm}/{stratum}")
                if group == "mix":
                    continue  # The browser derives each mix from the three profiles.

                # The zero bin includes denials. Retain every millisecond so a new
                # mixture can compute its nearest rank instead of averaging p95s.
                freq: Counter[int] = Counter(t for r in runs for t in r["elapsed_ms"])
                cohort = {k: totals[k] for k in FIELDS}
                cohort["elapsed_ms"] = [freq[t] for t in range(max(freq) + 1)]
                profiles.setdefault(group, {}).setdefault(arm, {})[stratum] = cohort
    return profiles


def render(root: Path = ROOT) -> bytes:
    runs, report = read_sources(root)
    study = {
        "source_sha256": sha256(runs).hexdigest(),
        "profiles": aggregate(
            json.loads(gzip.decompress(runs)), json.loads(report)["comparison"]
        ),
    }
    data = json.dumps(study, separators=(",", ":"), allow_nan=False)
    return f"const STUDY = {data};\n".encode()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Reject stale data without writing"
    )
    args = parser.parse_args()
    try:
        expected = render()
        if args.check:
            if DATA.read_bytes() != expected:
                raise ValueError("Stale data.js. Run python -m routing_lab.build")
        else:
            # Keep the previous snapshot readable if generation is interrupted.
            with TemporaryDirectory(dir=DATA.parent) as temp:
                pending = Path(temp) / DATA.name
                pending.write_bytes(expected)
                pending.replace(DATA)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Routing Lab: {error}\n")
    print(
        f"Routing Lab | R04 | {len(paired.PROFILES)} profiles × "
        f"{len(paired.ARMS)} policies × {len(paired.STRATA)} cohorts"
    )


if __name__ == "__main__":
    main()
