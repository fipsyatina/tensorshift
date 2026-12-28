"""Build only from a committed tree. Inspect and exercise the staged local artifacts."""

import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path

from postgres import PG

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
PREFIX = f"tensorshift-{VERSION}"
BAD_PARTS = {
    ".venv",
    ".local",
    "private",
    "runs",
    ".tools",
    ".git",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    ".mypy_cache",
}
BAD_ENDINGS = (
    ".pyc",
    ".key",
    ".pem",
    ".dump",
    ".sqlite",
    ".env",
    ".gguf",
    ".log",
    ".db",
    ".p12",
    "secrets.json",
    "progress.json",
)
# Scan for values, not the environment variable names used in instructions.
BAD = re.compile(
    rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|postgres(?:ql)?://[^\s:]{1,60}:[^@\s]{12,}@|\b(?:sk-[a-zA-Z0-9_-]{30,}|gh[pousr]_[a-zA-Z0-9]{28,})|(?:TS_HMAC_SECRET|TS_CLIENT_TOKEN|TS_VERIFIER_TOKEN|password)=['\"]?[a-f0-9]{48,}|/Users/[^/]+/(?:\.local|\.codex)/"
)


def inspect(name, data):
    p = Path(name)
    if (
        p.is_absolute()
        or ".." in p.parts
        or BAD_PARTS.intersection(p.parts)
        or name.endswith(BAD_ENDINGS)
        or p.name.startswith(".env")
        or ("progress" in name.lower() and name.endswith(".json"))
    ):
        raise RuntimeError(f"Forbidden archive member {name}")
    if name.endswith(".gz"):
        data = gzip.decompress(data)
    if BAD.search(data):
        raise RuntimeError(f"Possible private material in {name}")
    if name.endswith(".cast") and p.name != "demo.cast":
        raise RuntimeError("Unexpected capture")
    return name


def audit(path):
    names = []
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as wheel:
            for n in wheel.namelist():
                assert n.startswith(
                    ("tensorshift/", f"tensorshift-{VERSION}.dist-info/")
                )
                names.append(inspect(n, wheel.read(n)))
            assert "tensorshift/evaluation/predictive.py" in names
    else:
        with tarfile.open(path) as arc:
            for member in arc:
                if member.isdir():
                    continue
                if not member.isfile():
                    raise RuntimeError("Unexpected archive link")
                names.append(inspect(member.name, arc.extractfile(member).read()))
    if len(set(names)) != len(names):
        raise RuntimeError("Duplicate archive member")
    return {
        "name": path.name,
        "bytes": path.stat().st_size,
        "files": len(names),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def stage():
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        raise RuntimeError("Stage from a clean working tree")
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(
            ("TS_", "PG", "PYTHON", "VIRTUAL_ENV", "UV_PROJECT", "UV_WORKING")
        )
    }
    env["TS_PGBIN"] = str(PG)
    env["PATH"] = os.pathsep.join(
        p
        for p in env["PATH"].split(os.pathsep)
        if not p.startswith(str(ROOT / ".venv"))
    )
    env["UV_NO_PROGRESS"] = "1"
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tsstage-", dir="/tmp") as work:
        staging = Path(work)
        source = staging / (PREFIX + "-source.tar.gz")
        subprocess.run(
            [
                "git",
                "archive",
                "--format=tar.gz",
                "--prefix=" + PREFIX + "/",
                "-o",
                source,
                revision,
            ],
            check=True,
            cwd=ROOT,
        )
        checked = [audit(source)]
        with tarfile.open(source) as bundle:
            bundle.extractall(staging, filter="data")
        home = staging / PREFIX

        def do(*cmd, output=False):
            return subprocess.run(
                cmd,
                cwd=home,
                env=env,
                check=True,
                stdout=subprocess.PIPE if output else None,
                text=True,
            ).stdout

        do("uv", "build", "--out-dir", staging / "packages")
        (wheel,) = list((staging / "packages").glob("*.whl"))
        (sdist,) = list((staging / "packages").glob("*.tar.gz"))
        checked.extend((audit(wheel), audit(sdist)))
        # Use the extracted lock and wheel, excluding the source package and dev group.
        do("uv", "sync", "--frozen", "--no-dev", "--no-install-project")
        bindir = home / ".venv/bin"
        py = bindir / "python"
        do("uv", "pip", "install", "--python", py, "--no-deps", wheel)
        env["PATH"] = str(bindir) + os.pathsep + env["PATH"]
        do(
            py,
            "-I",
            "-c",
            "import sys,tensorshift; assert tensorshift.__file__.startswith(sys.prefix)",
        )
        do("uv", "pip", "check", "--python", py)
        do("tensorshift", "doctor", "--profile", "config/offline.toml")
        # Remove the extracted Python sources from the import path for the full check.
        (home / "src").rename(staging / "held-out-src")
        results = json.loads(
            do(
                py,
                "scripts/postgres.py",
                "run",
                "--",
                py,
                "scripts/walkthrough.py",
                output=True,
            )
        )
        assert results["package"] == "tensorshift " + VERSION
        report = {
            "revision": revision,
            "python": sys.version.split()[0],
            "installed": "isolated wheel using locked runtime dependencies",
            "artifacts": checked,
            "walkthrough": results,
        }
        for path in (source, sdist, wheel):
            shutil.copyfile(path, OUT / path.name)
        for doc in ("demo.cast", "demo.html"):
            shutil.copyfile(home / "reports/release" / doc, OUT / doc)
        (OUT / "acceptance.json").write_text(json.dumps(report, indent=2) + "\n")
        names = [p["name"] for p in checked] + [
            "acceptance.json",
            "demo.cast",
            "demo.html",
        ]
        (OUT / "SHA256SUMS").write_text(
            "".join(
                hashlib.sha256((OUT / name).read_bytes()).hexdigest()
                + "  "
                + name
                + "\n"
                for name in names
            )
        )
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    stage()
