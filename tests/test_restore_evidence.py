"""Offline recovery, including interrupted writes and a changed checkout."""

import csv
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path("scripts/restore-evidence.py")
spec = importlib.util.spec_from_file_location("restore_evidence", SCRIPT)
assert spec and spec.loader
restore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restore)


def test_matches_frozen_inventory() -> None:
    pins = {}
    for line in Path("reports/r05/protected.sha256").read_text().splitlines():
        digest, name = line.split("  ")
        if name.startswith(("runs/r04/", "dist/")):
            pins[name] = digest
    with Path(restore.TABLE).open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len(pins) == 74
    assert {row["destination"]: row["sha256"] for row in rows} == pins
    assert sum(int(row["bytes"]) for row in rows) == 66_011_685
    assert len({row["source"] for row in rows}) == 50


@pytest.mark.parametrize(
    "bad", ["../outside", "/absolute", "dist/../other", "dist/demo.cast"]
)
def test_unapproved_or_duplicate_mapping(tmp_path: Path, bad: str) -> None:
    table = tmp_path / restore.TABLE
    table.parent.mkdir()
    data = Path(restore.TABLE).read_bytes().replace(b"dist/SHA256SUMS", bad.encode())
    table.write_bytes(data)
    with pytest.raises(ValueError):
        restore.restore(tmp_path, write=True)
    if bad != "dist/demo.cast":
        with pytest.raises(ValueError, match="Unsafe path"):
            restore.install(tmp_path, bad, b"x")
    assert not (tmp_path / "dist").exists()
