"""Install a private PostgreSQL toolchain. Never edit PATH or service startup."""

import hashlib
import subprocess
import tarfile
import tempfile
from pathlib import Path

VERSION = "16.16"
SHA256 = "9d5cd8633043b75740d5d59749c6b7365e6aeb53c47098b1a5e80bb18f87881a"
PROJECT = Path(__file__).resolve().parents[1]
KEY = hashlib.sha256(bytes(PROJECT)).hexdigest()[:12]
BASE = Path.home() / ".local/share/tensorshift" / KEY
PREFIX = BASE / "pg16"


def build() -> None:
    BASE.mkdir(parents=True, mode=0o700, exist_ok=True)
    if PREFIX.exists():
        raise SystemExit("Private PostgreSQL install already exists")
    if " " in str(PREFIX):
        raise SystemExit("Use TS_PGBIN with a preinstalled PostgreSQL toolchain")
    with tempfile.TemporaryDirectory(prefix="tsbuild-", dir="/tmp") as workdir:
        name = f"postgresql-{VERSION}"
        path = Path(workdir) / f"{name}.tar.bz2"
        url = f"https://ftp.postgresql.org/pub/source/v{VERSION}/{path.name}"
        subprocess.run(["curl", "-fsS", url, "-o", str(path)], check=True)
        if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
            raise SystemExit("PostgreSQL source digest mismatch")
        with tarfile.open(path) as archive:
            archive.extractall(workdir, filter="data")
        for cmd in (
            [
                "./configure",
                f"--prefix={PREFIX}",
                "--without-readline",
                "--without-icu",
            ],
            ["make", "-s", "-j", "6"],
            ["make", "-s", "install"],
        ):
            subprocess.run(cmd, check=True, cwd=Path(workdir) / name)
        subprocess.run([PREFIX / "bin/postgres", "--version"], check=True)


if __name__ == "__main__":
    build()
