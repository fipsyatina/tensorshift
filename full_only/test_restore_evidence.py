"""Offline recovery, including interrupted writes and a changed checkout."""

import csv
import importlib.util
import os
import shutil
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

SCRIPT = Path("scripts/restore-evidence.py")
spec = importlib.util.spec_from_file_location("restore_evidence", SCRIPT)
assert spec and spec.loader
restore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restore)


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    with Path(restore.TABLE).open() as stream:
        files = {row["source"] for row in csv.DictReader(stream)}
    for path in files | {restore.TABLE}:
        dest = tmp_path / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
    return tmp_path


def test_read_only_and_resumable(checkout: Path) -> None:
    with pytest.raises(ValueError, match="Missing dist/SHA256SUMS"):
        restore.restore(checkout, write=False)
    assert not (checkout / "dist").exists()
    first = checkout / "dist/SHA256SUMS"
    link = os.link

    def interrupt(*args: Any, **kwargs: Any) -> None:
        if first.exists():
            raise KeyboardInterrupt
        link(*args, **kwargs)

    with patch.object(os, "link", interrupt), pytest.raises(KeyboardInterrupt):
        restore.restore(checkout, write=True)
    assert list(first.parent.iterdir()) == [first]
    original = first.stat()
    assert restore.restore(checkout, write=True) == 73
    assert restore.restore(checkout, write=True) == 0
    assert restore.restore(checkout, write=False) == 0
    assert original.st_ino == first.stat().st_ino
    assert original.st_mtime_ns == first.stat().st_mtime_ns


@pytest.mark.parametrize("damage", ["missing", "corrupt", "symlink", "fifo"])
def test_damage_prevents_any_installation(checkout: Path, damage: str) -> None:
    src = checkout / "reports/predictive-v2/validation.json"
    size = src.stat().st_size
    src.unlink()
    if damage == "corrupt":
        src.write_bytes(b"X" * size)
    if damage == "symlink":
        src.symlink_to(Path("reports/predictive-v2/validation.json").resolve())
    if damage == "fifo":
        os.mkfifo(src)
    with pytest.raises((ValueError, FileNotFoundError)):
        restore.restore(checkout, write=True)
    assert not (checkout / "dist").exists()


def test_linked_parent_or_conflicting_file(checkout: Path) -> None:
    folder = checkout / "dist"
    target = checkout / "other"
    target.mkdir()
    folder.symlink_to(target, target_is_directory=True)
    with pytest.raises(OSError):
        restore.restore(checkout, write=True)
    assert not list(target.iterdir())
    folder.unlink()
    folder.mkdir()
    path = folder / "acceptance.json"
    path.write_bytes(b"private copy")
    with pytest.raises(ValueError, match="acceptance.json"):
        restore.restore(checkout, write=True)
    assert list(folder.iterdir()) == [path]
    assert path.read_bytes() == b"private copy"


def test_identical_link_and_no_clobber(checkout: Path) -> None:
    path = checkout / "dist/SHA256SUMS"
    path.parent.mkdir()
    source = checkout / "evidence/rc1/SHA256SUMS"
    path.symlink_to(source)
    with pytest.raises(ValueError):
        restore.restore(checkout, write=True)
    path.unlink()
    path.write_bytes(b"concurrent write")
    with pytest.raises(FileExistsError):
        restore.install(checkout, "dist/SHA256SUMS", source.read_bytes())
    assert path.read_bytes() == b"concurrent write"
    assert list(path.parent.iterdir()) == [path]
