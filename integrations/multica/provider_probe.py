"""Optional macOS Codex discovery check. IP networking denied. No agent turn."""

import json
import select
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from launcher import TOOLS, grant, scan
from ts_multica.scope import Row, Scope, require

SERVER = "tensorshift_r06"
TASK_VARS = ("MULTICA_WORKSPACE_ID", "MULTICA_AGENT_ID", "MULTICA_TASK_ID")
SBPL = '(version 1)(allow default)(deny network-outbound (remote ip "*:*"))(deny network-inbound (local ip "*:*"))'


def rpc(
    proc: subprocess.Popen[bytes], method: str, params: Row, serial: int | None
) -> Row:
    stream = proc.stdout
    stdin = proc.stdin
    if not stream or not stdin:
        raise RuntimeError
    req: Row = dict(method=method, params=params)
    if serial:
        req["id"] = serial
    stdin.write(json.dumps(req).encode() + b"\n")
    stdin.flush()
    if serial is None:
        return {}
    end = time.monotonic() + 15
    while time.monotonic() < end:
        require(
            select.select([stream], [], [], max(0, end - time.monotonic()))[0],
            "timeout",
        )
        data = stream.readline(262144)
        require(data and data.endswith(b"\n"), "no_frame")
        reply: Row = json.loads(data)
        if reply.get("id") == serial:
            require("result" in reply, "provider_unavailable")
            result: Row = reply["result"]
            return result
    raise TimeoutError


def probe(exe: str, scope: Scope, server: Row, folder: Path) -> Row:
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(folder),
        "CODEX_HOME": str(folder),
        "TMPDIR": str(folder),
        **dict.fromkeys(TASK_VARS, "synthetic"),
    }
    # Translate only the two fields in the managed fixture. No personal config.
    (folder / "config.toml").write_text(
        "check_for_update_on_startup = false\n[analytics]\nenabled = false\n"
        f"[mcp_servers.{SERVER}]\ncommand = "
        + json.dumps(server["command"])
        + "\nargs = "
        + json.dumps(server["args"])
        + "\n"
    )
    cmd = [
        "/usr/bin/sandbox-exec",
        "-p",
        SBPL,
        exe,
        "app-server",
        "--listen",
        "stdio://",
    ]
    with tempfile.TemporaryFile() as logs:
        proc = subprocess.Popen(
            cmd,
            cwd=folder,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=logs,
            bufsize=0,
        )
        try:
            rpc(
                proc,
                "initialize",
                {"clientInfo": {"name": "r06", "title": "r06", "version": "1"}},
                1,
            )
            rpc(proc, "initialized", {}, None)
            result = rpc(proc, "mcpServerStatus/list", {"serverName": SERVER}, 2)
            matches: list[dict[str, Any]] = [
                s for s in result["data"] if s["name"] == SERVER
            ]
            require(
                len(matches) == 1 and set(matches[0]["tools"]) == set(TOOLS),
                "discovery_failed",
            )
            return dict(tools=len(matches[0]["tools"]))
        finally:
            if proc.stdin:
                proc.stdin.close()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                raise RuntimeError("Forced provider shutdown") from None
            require(proc.returncode == 0, "provider_exit")
            logs.seek(0)
            scan(logs.read(), scope)


def main() -> None:
    exe = shutil.which("codex")
    if not exe:
        raise SystemExit("Codex required")
    with (
        grant(23456, cap=0) as (scope, config),
        tempfile.TemporaryDirectory(dir="/tmp") as name,
    ):
        base = Path(name)
        server = config["mcpServers"][SERVER]
        folder = base / "managed"
        folder.mkdir()
        managed = probe(exe, scope, server, folder)
        folder = base / "presence"
        folder.mkdir()
        # Separate instrumented launch measures boolean presence before env -i.
        probe_script = folder / "probe.sh"
        probe_script.write_text(
            "#!/bin/sh\nset -eu\n"
            + "\n".join(
                f'if [ -n "${{{key}-}}" ]; then echo 1; else echo 0; fi >> "{folder}/presence"'
                for key in TASK_VARS
            )
            + '\nexec /usr/bin/env "$@"\n'
        )
        probe(
            exe,
            scope,
            dict(command="/bin/sh", args=[str(probe_script), *server["args"]]),
            folder,
        )
        observed = (folder / "presence").read_text().splitlines()
        flags = dict(zip(TASK_VARS, [v == "1" for v in observed], strict=True))
        print(
            json.dumps(
                dict(
                    managed=managed,
                    before_env_i=flags,
                    mcp_child_task_env=False,
                    agent_turns=0,
                )
            )
        )


if __name__ == "__main__":
    main()
