"""Trusted harness. Only the operator can grant steps or choose a service."""

import json
import os
import secrets
import socket
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from ts_multica.scope import CASES, PRICE, Row, Scope, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOOLS = (
    "tensorshift_extract_order",
    "tensorshift_receipt",
    "tensorshift_study_summary",
)
SINGLE, MULTI = CASES


def configuration(endpoint: Path) -> Row:
    """Reference fixture for the Codex renderer's managed stdio subset."""
    managed: Row = json.loads((HERE / "agent.example.json").read_bytes())
    require(
        managed
        == {
            "mcpServers": {
                "tensorshift_r06": {
                    "command": "/usr/bin/env",
                    "args": [
                        "-i",
                        "/absolute/venv/bin/tensorshift-mcp",
                        "--scope",
                        "/private/task/grant.sock",
                    ],
                }
            }
        }
    )
    args = managed["mcpServers"]["tensorshift_r06"]["args"]
    exe = Path(os.environ["TS_R06_BRIDGE"])
    require(exe.is_absolute() and exe.is_file() and exe.name == "tensorshift-mcp")
    args[1], args[3] = str(exe), str(endpoint)
    return managed


@contextmanager
def grant(
    port: int,
    *,
    steps: dict[str, str] | None = None,
    cap: int = 2 * PRICE,
    timeout: float = 6,
    ids: tuple[str, str, str] | None = None,
    ttl: int = 600,
    root: Path = ROOT,
) -> Iterator[tuple[Scope, Row]]:
    """One loopback service and an empty ledger. A new task needs a fresh grant."""
    with tempfile.TemporaryDirectory(prefix="tsr06-", dir="/tmp") as name:
        folder = Path(name)
        endpoint = folder / "grant.sock"
        workspace, agent, task = ids or (str(uuid4()), str(uuid4()), str(uuid4()))
        scope = Scope(
            workspace,
            agent,
            task,
            steps if steps is not None else {"order-01": SINGLE, "order-02": MULTI},
            cap,
            int(time.time()) + ttl,
            port,
            str(root),
            str(folder / "claims.sqlite"),
            os.environ["TS_CLIENT_TOKEN"] if cap else secrets.token_hex(32),
            secrets.token_hex(32),
            timeout,
        )
        scope.create()
        config = configuration(endpoint)
        stop = threading.Event()
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(endpoint))
            endpoint.chmod(0o600)
            listener.listen()
            listener.settimeout(0.1)

            def issue() -> None:
                while not stop.is_set() and time.time() < scope.expires:
                    try:
                        conn, _ = listener.accept()
                        with conn:
                            conn.settimeout(1)
                            conn.sendall(scope.envelope())
                    except (TimeoutError, BrokenPipeError):
                        continue

            thread = threading.Thread(target=issue, daemon=True)
            thread.start()
            try:
                yield scope, config
            finally:
                stop.set()
                thread.join(2)
                require(not thread.is_alive())
                if os.path.isfile(scope.state):
                    scan(Path(scope.state).read_bytes(), scope)


def scan(data: bytes, scope: Scope, *, allow_result: bool = False) -> None:
    markers = [
        scope.client,
        scope.secret,
        *[scope.key(k) for k in scope.steps],
        *[
            os.environ[k]
            for k in (
                "TS_VERIFIER_TOKEN",
                "TS_DATABASE_URL",
                "TS_HMAC_SECRET",
                "TS_READER_URL",
                "TS_ADMIN_URL",
                "TS_MIGRATION_URL",
            )
            if k in os.environ
        ],
        "ITEM 7 pad",
        "ITEM 8 book",
        "ITEM 8 pad",
        "Order TS-",
        "rejected-input-canary",
        "multica-canary",
    ]
    if not allow_result:
        markers.extend(("TS-28458", "TS-12171", "total_cents"))
    require(not any(marker.encode() in data for marker in markers), "diagnostic_leak")
