"""Install two isolated pairs of wheels. Compare accounting and recovery."""

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
UV = ROOT / "scripts/with-uv"
RC = ROOT / "dist/tensorshift-1.0.0rc1-py3-none-any.whl"
Row = dict[str, Any]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args: str | Path, cwd: Path = ROOT, **settings: str | Path) -> bytes:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(
            ("MULTICA_", "TS_", "UV_PROJECT", "PYTHONPATH", "VIRTUAL_ENV")
        )
    }
    env.update({k: str(v) for k, v in settings.items()})
    return subprocess.run(
        args, cwd=cwd, env=env, stdout=subprocess.PIPE, timeout=180, check=True
    ).stdout


def install(where: Path, project: Path, wheel: Path, module: str) -> Path:
    extra = ["--no-dev"] if module == "tensorshift" else []
    run(
        UV,
        "sync",
        "--quiet",
        "--project",
        project,
        "--frozen",
        "--no-install-project",
        *extra,
        UV_PROJECT_ENVIRONMENT=where,
    )
    python = where / "bin/python"
    run(UV, "pip", "install", "--quiet", "--python", python, "--no-deps", wheel)
    run(UV, "pip", "check", "--python", python)
    path = Path(
        run(
            python,
            "-I",
            "-c",
            f"import {module}; print({module}.__file__)",
            cwd=where.parent,
        )
        .decode()
        .strip()
    )
    if (
        not path.resolve().is_relative_to(where.resolve())
        or "site-packages" not in path.parts
    ):
        raise RuntimeError("Module outside clean wheel installation")
    return python


def replay(out: Path, number: int, wheel: Path) -> Row:
    with tempfile.TemporaryDirectory(prefix="r06-wheels-", dir="/tmp") as name:
        tmp = Path(name)
        gateway = install(tmp / "gateway", ROOT, RC, "tensorshift")
        bridge = install(tmp / "bridge", HERE, wheel, "ts_multica")
        tests = run(
            bridge, "-I", "-m", "pytest", "-q", "--tb=short", HERE / "tests", cwd=tmp
        )
        print(tests.decode().splitlines()[-1], flush=True)
        harness = run(
            gateway,
            "scripts/postgres.py",
            "run",
            "--",
            gateway,
            HERE / "harness.py",
            "test",
            PYTHONPATH=HERE / "src",
            TS_R06_BRIDGE=bridge.parent / "tensorshift-mcp",
        )
        data: Row = json.loads(harness)
        if any("decision" not in s for s in data["demo"]["studies"].values()):
            raise RuntimeError(
                "Both pinned research decisions are required for reproduction"
            )
        (out / f"run-{number}.json").write_bytes(harness)
        for link in data["demo"]["first"]:
            for key in ("task", "attempt", "request"):
                del link[key]
        return data


def main() -> None:
    out = Path(tempfile.mkdtemp(prefix="r06-wheels-", dir=ROOT / "runs"))
    print(out.relative_to(ROOT), flush=True)
    run("shasum", "-a", "256", "-c", "SHA256SUMS", cwd=ROOT / "dist")
    run(UV, "build", HERE, "--wheel", "--out-dir", out)
    (wheel,) = out.glob("*.whl")
    with ZipFile(wheel) as archive:
        sources = {
            path.relative_to(HERE / "src").as_posix(): path.read_bytes()
            for path in (HERE / "src").rglob("*.py")
        }
        files = {
            entry
            for entry in archive.namelist()
            if ".dist-info/" not in entry and not entry.endswith("/")
        }
        if files != set(sources) or any(
            archive.read(k) != v for k, v in sources.items()
        ):
            raise RuntimeError("Wheel source drift")
    first = replay(out, 1, wheel)
    second = replay(out, 2, wheel)
    if first != second:
        raise RuntimeError("Invariant discrepancy")
    compact = json.dumps(first, sort_keys=True, indent=2) + "\n"
    (out / "invariants.json").write_text(compact)
    hashes = {
        p.name: sha(p)
        for p in (
            wheel,
            RC,
            HERE / "uv.lock",
            out / "run-1.json",
            out / "run-2.json",
            out / "invariants.json",
        )
    }
    (out / "hashes.json").write_text(
        json.dumps(hashes, sort_keys=True, indent=2) + "\n"
    )
    print(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
