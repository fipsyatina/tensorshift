"""Public P02 verification and explicit refusal of incomplete full verification."""

import csv
import json
import os
import runpy
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

api = runpy.run_path("scripts/public-evidence.py")
roster = runpy.run_path("scripts/check-roster.py")
TAR = "tensorshift-1.0.0rc1-source.tar.gz"


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    with Path(api["LIST"]).open() as stream:
        files = [r["path"] for r in csv.DictReader(stream)]
    for name in files + [*api["SEALS"], "scripts/public-evidence.py"]:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(name, path)
    return tmp_path


def check(root: Path, *, write: bool = True) -> dict[str, Any]:
    result = api["Result"]()
    api["verify"](root, result, write=write)
    return dict(result.report())


def test_public_resume(checkout: Path) -> None:
    assert check(checkout, write=False)["missing"] == 73
    first = checkout / "dist/SHA256SUMS"
    assert not first.parent.exists()
    link = os.link

    def stop(*args: Any, **kwargs: Any) -> None:
        if first.exists():
            raise KeyboardInterrupt
        link(*args, **kwargs)

    with patch.object(os, "link", stop), pytest.raises(KeyboardInterrupt):
        check(checkout)
    assert list(first.parent.iterdir()) == [first]
    original = first.stat()
    assert check(checkout)["restored"] == 72
    report = check(checkout)
    assert report == check(checkout, write=False)
    assert report["full_P01"] == "unavailable"
    assert report["restored"] == report["missing"] == report["changed"] == 0
    assert (report["verified"], report["withheld"]) == (478, 16)
    assert {
        k: (v["verified"], v["withheld"]) for k, v in report["inventories"].items()
    } == {
        "inputs": (405, 15),
        "mappings": (73, 1),
        "R05": (307, 15),
        "rc1": (5, 1),
        "R07": (89, 0),
        "R08": (22, 0),
    }
    assert (first.stat().st_ino, first.stat().st_mtime_ns) == (
        original.st_ino,
        original.st_mtime_ns,
    )
    first.write_bytes(b"x" * first.stat().st_size)
    assert check(checkout)["issues"] == {"dist/SHA256SUMS": "changed"}
    assert first.read_bytes() == b"x" * original.st_size


@pytest.mark.parametrize(
    "damage", ["missing", "digest", "symlink", "hardlink", "fifo", "mode", "directory"]
)
def test_damage_before_install(checkout: Path, damage: str) -> None:
    source = Path("reports/predictive-v2/validation.json")
    path = checkout / source
    size = path.stat().st_size
    if damage == "directory":
        shutil.rmtree(path.parent)
        path.parent.symlink_to(source.parent.resolve())
    elif damage == "mode":
        path.chmod(0o755)
    elif damage == "hardlink":
        os.link(path, checkout / "other")
    else:
        path.unlink()
        if damage == "digest":
            path.write_bytes(b"x" * size)
            path.chmod(0o644)
        elif damage == "symlink":
            path.symlink_to(source.resolve())
        elif damage == "fifo":
            os.mkfifo(path)
    report = check(checkout)
    assert report["issues"][str(source)] == (
        "missing" if damage == "missing" else "changed"
    )
    assert not (checkout / "dist").exists()


@pytest.mark.parametrize(
    "name",
    [
        "evidence/omissions.json",
        "evidence/public-inputs.csv",
        "reports/r07/inputs.sha256",
        "reports/r08/evidence.sha256",
        "reports/r05/protected.sha256",
        "evidence/rc1/SHA256SUMS",
        "evidence/restore.csv",
    ],
)
def test_changed_roster_or_mapping(checkout: Path, name: str) -> None:
    path = checkout / name
    data = path.read_bytes()
    path.write_bytes(
        data.replace(b"dist/", b"../x/") if name.endswith("restore.csv") else data[:-1]
    )
    assert check(checkout)["issues"][name] == "changed"
    assert not (checkout / "dist").exists()


@pytest.mark.parametrize(
    "name",
    [
        "dist/" + TAR,
        "evidence/rc1/" + TAR,
        "reports/operations/ui/comparison-390.png",
        "runs/r04/extra",
        "dist/acceptance.json",
        "reports/operations/ui/extra",
    ],
)
def test_conflict_or_reintroduction(checkout: Path, name: str) -> None:
    path = checkout / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"keep")
    assert check(checkout)["issues"][name] == "changed"
    assert not (checkout / "dist/SHA256SUMS").exists()
    assert path.read_bytes() == b"keep"


def test_parent_and_concurrent_write(checkout: Path) -> None:
    target = checkout / "target"
    target.mkdir()
    folder = checkout / "dist"
    folder.symlink_to(target)
    assert check(checkout)["changed"] > 0
    assert not list(target.iterdir())
    folder.unlink()

    link = os.link
    first = folder / "SHA256SUMS"

    def conflict(*args: Any, **kwargs: Any) -> None:
        first.write_bytes(b"concurrent")
        link(*args, **kwargs)

    with patch.object(os, "link", conflict), pytest.raises(FileExistsError):
        check(checkout)
    assert list(folder.iterdir()) == [first] and first.read_bytes() == b"concurrent"


def test_strict_refusal(checkout: Path) -> None:
    assert check(checkout)["restored"] == 73
    for cmd in (
        ["scripts/restore-evidence.py", "--restore"],
        ["-m", "research.r07", "check"],
    ):
        proc = subprocess.run(
            [sys.executable, *cmd], text=True, capture_output=True, cwd=checkout
        )
        assert proc.returncode == 1 and TAR in proc.stderr
    assert check(checkout, write=False)["issues"] == {}
    assert not (checkout / "dist" / TAR).exists()


def test_roster_rejects_drift(tmp_path: Path) -> None:
    compare = roster["compare"]
    for observed in ([], ["a", "a"], ["a", "b"], ["b"]):
        with pytest.raises(ValueError):
            compare(["a"], observed)
    key = "tests/test_r08_live.py::test_bad_observation[claim.task-"
    compare([key + "<uuid4>]"], [key + "e3d453ec-5064-4502-8089-128ef3bc0131]"])
    with pytest.raises(ValueError):
        compare([key + "<uuid4>]"], [key + "unexpected]"])
    xml = tmp_path / "run.xml"
    xml.write_text(
        '<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="a" classname="tests.x"><skipped/></testcase></testsuite>'
    )
    with pytest.raises(ValueError):
        roster["outcomes"](xml)


def test_public_report_json(checkout: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "scripts/public-evidence.py", "--check", "--json"],
        text=True,
        capture_output=True,
        cwd=checkout,
    )
    assert proc.returncode == 1 and json.loads(proc.stdout) == check(
        checkout, write=False
    )


def test_wrong_case_or_hidden_extra(checkout: Path) -> None:
    (checkout / "src").rename(checkout / "sRc")
    report = check(checkout)
    assert report["changed"] or report["missing"] > 73
    assert not (checkout / "dist").exists()
    (checkout / "sRc").rename(checkout / "src")
    extra = checkout / "dist/__pycache__/hidden.png"
    extra.parent.mkdir(parents=True)
    extra.write_bytes(b"unexpected")
    assert check(checkout)["issues"]["dist/__pycache__/hidden.png"] == "changed"
    assert not (checkout / "dist/SHA256SUMS").exists()
