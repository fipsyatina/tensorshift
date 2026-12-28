"""Read the two frozen exports only. No path is chosen by a caller."""

import hashlib
import json
import math
from pathlib import Path

from .scope import CASES, STUDIES, Row, require

INPUT = "f506b96ad84c152653a46a3a82c692944f1bafd3bbdd4ea4b93a278b8f9bf774"
PINS: dict[str, str] = {
    "allocation": "91ecedb73c7968678ec0024952bd9123115f839cb1254c16bc9b3c02900c6ee8",
    "spikes": "c95172d6994eae528816fddffb5281a156c5ec2179a5e37d3b24f40f39536165",
}


def checked(path: Path, limit: int, digest: str | None = None) -> bytes:
    require(path.is_file() and not path.is_symlink())
    with path.open("rb") as handle:
        raw = handle.read(limit + 1)
    require(len(raw) <= limit)
    if digest is not None:
        require(hashlib.sha256(raw).hexdigest() == digest)
    return raw


def fixture(root: Path, case: str) -> str:
    require(case in CASES)
    data = checked(root / "datasets/orders-v1/inputs.jsonl", 100_000, INPUT)
    for line in data.splitlines():
        item = json.loads(line)
        if item["case_id"] == case and item["split"] == "calibration":
            require(item["stratum"] == ("single" if case == CASES[0] else "multi"))
            return str(item["text"])
    raise ValueError


def number(value: object) -> bool:
    return (
        type(value) in (float, int)
        and isinstance(value, (float, int))
        and math.isfinite(value)
    )


def study(root: Path, name: str) -> Row:
    require(name in STUDIES)
    folder = root / "reports/r05" / name
    try:
        frozen = PINS[name]
        manifest = json.loads(checked(folder / "manifest.json", 2**22, frozen))
        digest = manifest["hashes"]["summary.json"]
        require(type(digest) is str and len(digest) == 64)
        summary = json.loads(checked(folder / "summary.json", 2**24, digest))["export"]
        exported: Row = json.loads(checked(folder / "export.json", 4096))
        require(
            json.dumps(exported, sort_keys=True, allow_nan=False)
            == json.dumps(
                {**summary, "study": name, "manifest_sha256": frozen},
                sort_keys=True,
                allow_nan=False,
            )
        )
        require(
            set(summary)
            == {
                "baseline",
                "effect",
                "lower",
                "upper",
                "unit",
                "decision",
                "limitations",
            }
        )
        require(summary["unit"] == "percentage_points")
        require(summary["decision"] in ("SUPPORTED", "NOT_SUPPORTED", "INCONCLUSIVE"))
        require(
            all(
                isinstance(summary[k], str) and 0 < len(summary[k]) <= 300
                for k in ("baseline", "limitations")
            )
        )
        low, high = exported["lower"], exported["upper"]
        require(
            number(exported["effect"])
            or (
                exported["effect"] is None
                and low is high is None
                and summary["decision"] == "INCONCLUSIVE"
            )
        )
        require(
            (low is None and high is None and summary["decision"] == "INCONCLUSIVE")
            or (number(low) and number(high) and low <= high)
        )
        if summary["decision"] == "SUPPORTED":
            require(number(low) and low > 0)
        return exported
    except Exception:
        return {"study": name, "status": "unavailable"}
