"""Fresh-path development, freeze checks and read-only reanalysis."""

import gzip
import io
import json
import platform
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from research.r05 import spikes
from research.r05.spikes.design import Split
from research.r05.study import digest, encode, frozen, hashes, put, read
from tensorshift.evaluation.predictive import Row
from tensorshift.evaluation.predictive import encode as compact

from .audit import audit
from .design import CALIBRATION, CEILING, FLOOR, VALIDATION, config, family, roster
from .scoring import score
from .statistics import results, size

ROOT = Path("reports/r07")
CODE = Path("research/r07")


def inventory() -> None:
    for name, count, base in (
        ("reports/r05/protected.sha256", 322, Path(".")),
        ("dist/SHA256SUMS", 6, Path("dist")),
        ("reports/r07/inputs.sha256", 89, Path(".")),
    ):
        listing = Path(name).read_text().splitlines()
        seen = set()
        for line in listing:
            pin, path = line.split("  ", 1)
            p = base / path
            if p.is_symlink() or ".." in p.parts or p.is_absolute() or digest(p) != pin:
                raise ValueError(f"Input drift in {path}")
            seen.add(p)
        if len(seen) != count or len(listing) != count:
            raise ValueError("Inventory membership drift")
    frozen("spikes", spikes.config())


def archive() -> bytes:
    inventory()
    files = [
        Path("reports/r05/spikes/source.zip"),
        Path("reports/r05/spikes/freeze.json"),
        ROOT / "inputs.sha256",
        ROOT / "protocol.md",
        ROOT / "history.json",
        *sorted(CODE.rglob("*.py")),
    ]
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        for path in files:
            if path.is_symlink():
                raise ValueError("Symlink in study")
            member = ZipInfo(str(path))
            member.create_system = 3
            z.writestr(member, path.read_bytes())
    return buf.getvalue()


def locked(folder: Path) -> Row:
    source = archive()
    if (folder / "source.zip").read_bytes() != source or (
        folder / "config.json"
    ).read_bytes() != encode(config()):
        raise ValueError("Source or design drift")
    return dict(
        python=platform.python_version(),
        implementation=platform.python_implementation(),
        source=sha256(source).hexdigest(),
        protocol=digest(ROOT / "protocol.md"),
        inputs=digest(ROOT / "inputs.sha256"),
        lock=digest(Path("uv.lock")),
        config=digest(folder / "config.json"),
        selection=digest(folder / "selection.json"),
        roster=digest(folder / "roster.json"),
        development=hashes(folder / "development"),
    )


def holdout(repeats: int) -> Split:
    if type(repeats) is not int or not FLOOR <= repeats <= CEILING:
        raise ValueError("Invalid sample size")
    return Split(config()["final_day"], config()["final_seed"], repeats)


def require_lock(folder: Path) -> Split:
    if encode(locked(folder)) != (folder / "freeze.json").read_bytes():
        raise ValueError("Freeze mismatch")
    split = holdout(read(folder / "selection.json")["repeats"])
    if (folder / "roster.json").read_bytes() != compact(roster(split)):
        raise ValueError("Seed roster mismatch")
    return split


def collect(split: Split, output: Path) -> list[Row]:
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    tasks = [(split, c, i) for c in range(6) for i in range(split.repeats)]
    with (
        ProcessPoolExecutor(max_workers=4) as pool,
        (output / "events.jsonl.gz").open("xb") as file,
        gzip.GzipFile(
            filename="", fileobj=file, mode="wb", mtime=0, compresslevel=5
        ) as stream,
    ):
        for expected, record in zip(
            roster(split), pool.map(family, tasks), strict=True
        ):
            if any(record[k] != v for k, v in expected.items()):
                raise ValueError("Out-of-order family")
            stream.write(compact(record))
            rows.append(score(record))
    put(output / "scores.json", compact(rows))
    put(output / "summary.json", encode(results(rows)))
    put(output / "audit.json", encode(audit(output)))
    return rows


def validate(output: Path) -> None:
    source = archive()
    output.mkdir(parents=True, exist_ok=False)
    put(output / "source.zip", source)
    put(output / "config.json", encode(config()))
    dev = output / "development"
    collect(CALIBRATION, dev / "calibration")
    selection = size(collect(VALIDATION, dev / "validation"))
    put(output / "selection.json", encode(selection))
    put(output / "roster.json", compact(roster(holdout(selection["repeats"]))))
    put(output / "freeze.json", encode(locked(output)))
    require_lock(output)


def verify(output: Path, *, reproduce: bool) -> None:
    manifest = output / "manifest.json"
    if manifest.read_bytes() != encode(
        dict(hashes=hashes(output, ("manifest.json",)))
    ) or digest(output / "freeze.json") != digest(ROOT / "freeze.json"):
        raise ValueError("Invalid output roster or digest")
    if reproduce:
        for name in ("manifest.json", "summary.json", "audit.json"):
            if (output / name).read_bytes() != (ROOT / name).read_bytes():
                raise ValueError(f"Frozen reproduction mismatch in {name}")


def recheck(output: Path) -> None:
    split = require_lock(ROOT)
    verify(output, reproduce=True)
    records = json.loads((output / "scores.json").read_bytes())
    if (
        [(r["seed"], r["kind"], r["profile"]) for r in records]
        != [(r["seed"], r["kind"], r["profile"]) for r in roster(split)]
        or encode(results(records)) != (output / "summary.json").read_bytes()
        or encode(audit(output)) != (output / "audit.json").read_bytes()
    ):
        raise ValueError("Independent audit or cohort mismatch")


def final(output: Path, *, reproduce: bool) -> None:
    split = require_lock(ROOT)
    if output.exists():
        raise FileExistsError(output)
    try:
        collect(split, output)
        if require_lock(ROOT) != split:
            raise ValueError("Selection changed")
        put(output / "freeze.json", (ROOT / "freeze.json").read_bytes())
        put(output / "manifest.json", encode(dict(hashes=hashes(output))))
        verify(output, reproduce=reproduce)
    except BaseException as e:
        if output.is_dir() and not isinstance(e, FileExistsError):
            put(
                output / "INVALID.txt",
                f"Preserve invalid evaluation ({type(e).__name__}).\n".encode(),
            )
        raise
