"""Pinned inputs, bounded diagnostics and process boundaries."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

type Row = dict[str, Any]
ROOT = Path(__file__).resolve().parents[2]
R06 = ROOT / "integrations/multica"
BRIDGE = R06 / ".venv/bin/tensorshift-mcp"
BASE = (
    Path.home()
    / ".local/share/tensorshift"
    / hashlib.sha256(bytes(ROOT)).hexdigest()[:12]
)
REVISION = "dad07aea69281849c9e246d4369ef70f0bfc2236"
MODEL = "c5396e06af294bd101b30dce59131a76d2b773e76950acc870eda801d3ab0515"
WEIGHTS = BASE / "ollama-models/blobs" / ("sha256-" + MODEL)
BINARY = ROOT / ".tools/ollama/llama-server"
LLAMA = "e5447ee6b1b893e3ce55365e50cd3e9fa0332bc0e03158456f8f224a70f33a2e"
TOOLS = (
    "tensorshift_extract_order",
    "tensorshift_receipt",
    "tensorshift_study_summary",
)
SBPL = '(version 1)(allow default)(deny network-outbound (remote ip "*:*"))(deny network-inbound (local ip "*:*"))'
SANDBOX = "/usr/bin/sandbox-exec"
CODEX = "codex-cli 0.180.0-alpha.5.1"


def check(ok: object) -> None:
    if not ok:
        raise ValueError("Missing or inconsistent evidence")


def digest(path: Path) -> str:
    check(path.is_file() and not path.is_symlink())
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unique(items: list[tuple[str, Any]]) -> Row:
    row = dict(items)
    check(len(items) == len(row))
    return row


def decode(raw: bytes) -> Row:
    check(0 < len(raw) <= 65536)
    row = json.loads(raw, object_pairs_hook=unique)
    check(type(row) is dict)
    return dict(row)


def same(actual: object, expected: object) -> None:
    # Strict JSON equality also distinguishes booleans, integers and floats.
    check(
        json.dumps(actual, sort_keys=True, allow_nan=False)
        == json.dumps(expected, sort_keys=True, allow_nan=False)
    )


def r06_imports() -> None:
    """Only for the separate, short-lived test process."""
    check(BRIDGE.is_file())
    sys.path[0:0] = [str(R06), str(R06 / "src")]
    os.environ["TS_R06_BRIDGE"] = str(BRIDGE)


def clean(home: Path) -> dict[str, str]:
    return dict(
        HOME=str(home), CODEX_HOME=str(home), TMPDIR=str(home), PATH="/usr/bin:/bin"
    )


def codex_version() -> str | None:
    exe = shutil.which("codex")
    if not exe or not Path(SANDBOX).is_file():
        return None
    with tempfile.TemporaryDirectory(dir="/tmp") as name:
        proc = subprocess.run(
            [SANDBOX, "-p", SBPL, exe, "--version"],
            env=clean(Path(name)),
            cwd=name,
            timeout=10,
            capture_output=True,
        )
        version = proc.stdout.decode("ascii").strip()
        if proc.returncode == 0 and version == CODEX:
            return version
        return "unsupported"
