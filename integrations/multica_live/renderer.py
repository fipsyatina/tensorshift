"""Compile only the pinned upstream functions, then use their TOML for discovery."""

import json
import shutil
import stat
import subprocess
import tempfile
import tomllib
from importlib import import_module
from pathlib import Path

import psutil

from .common import (
    BRIDGE,
    CODEX,
    REVISION,
    SANDBOX,
    SBPL,
    TOOLS,
    Row,
    check,
    clean,
    codex_version,
    digest,
    r06_imports,
    same,
)

CODE = "e853ede9383f6eef6d97f1f0ed89a4287406da6be92e8ec7ab4dfde5a67d9928"
HELPER = "0bf749b9a2e4406ad7ad6aa9d5a724852cae72c9afe5c9b2466bb04d9d893eea"
GO = "fc3e42ad253316ca380b8c79650e5949a2070035240bcba14020400eef19d2b0"
PRELUDE = """package main
import ("bytes"; "encoding/json"; "fmt"; "log/slog"; "os"; "regexp"; "sort"; "strconv"; "strings")
func main() {
    var config json.RawMessage
    if json.NewDecoder(os.Stdin).Decode(&config) != nil { os.Exit(1) }
    if ensureCodexMcpConfig("config.toml", config, nil) != nil { os.Exit(2) }
}
"""


def render(build: Path, folder: Path, config: Row) -> None:
    # Use only the local, checksum-verified public files. No module downloads.
    import tarfile

    check(digest(build / "go.tgz") == GO)
    with tarfile.open(build / "go.tgz", "r:gz") as archive:
        archive.extractall(folder, filter="data")
    main, helper = build / "codex.go", build / "mcp_config.go"
    check(digest(main) == CODE and digest(helper) == HELPER)
    lines = main.read_text().splitlines(keepends=True)
    source = (
        PRELUDE
        + "".join(helper.read_text().splitlines(keepends=True)[10:])
        + "".join(lines[511:514] + lines[599:1053])
    )
    (folder / "main.go").write_text(source)
    env = clean(folder) | dict(
        GOTOOLCHAIN="local",
        GOENV="off",
        GOPROXY="off",
        GOTELEMETRY="off",
        GOCACHE=str(folder / "cache"),
    )
    subprocess.run(
        [SANDBOX, "-p", SBPL, folder / "go/bin/go", "run", "main.go"],
        cwd=folder,
        env=env,
        input=json.dumps(config).encode(),
        timeout=120,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    path = folder / "config.toml"
    check(stat.S_IMODE(path.stat().st_mode) == 0o600)
    same(tomllib.loads(path.read_text()), {"mcp_servers": config["mcpServers"]})


def probe(build: Path) -> Row:
    r06_imports()
    launcher = import_module("launcher")
    provider = import_module("provider_probe")
    exe = shutil.which("codex")
    check(exe and codex_version() == CODEX)
    with (
        launcher.grant(23456, cap=0) as (scope, config),
        tempfile.TemporaryDirectory(dir="/tmp") as name,
    ):
        endpoint = Path(scope.state).parent / "grant.sock"
        same(
            config,
            {
                "mcpServers": {
                    "tensorshift_r06": {
                        "command": "/usr/bin/env",
                        "args": ["-i", str(BRIDGE), "--scope", str(endpoint)],
                    }
                }
            },
        )
        folder = Path(name)
        render(build, folder, config)
        with tempfile.TemporaryFile() as logs:
            proc = subprocess.Popen(
                [SANDBOX, "-p", SBPL, str(exe), "app-server", "--listen", "stdio://"],
                cwd=folder,
                env=clean(folder),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=logs,
                bufsize=0,
            )
            children: list[psutil.Process] = []
            try:
                provider.rpc(
                    proc,
                    "initialize",
                    {"clientInfo": {"name": "r08", "title": "r08", "version": "1"}},
                    1,
                )
                provider.rpc(proc, "initialized", {}, None)
                result = provider.rpc(proc, "mcpServerStatus/list", {}, 2)
                rows = result["data"]
                check(
                    not result.get("nextCursor")
                    and len(rows) == 1
                    and rows[0]["name"] == "tensorshift_r06"
                )
                check(set(rows[0]["tools"]) == set(TOOLS))
                children = psutil.Process(proc.pid).children(recursive=True)
                check(children)
            finally:
                if proc.stdin:
                    proc.stdin.close()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
                logs.seek(0)
                launcher.scan(logs.read(), scope)
                _, alive = psutil.wait_procs(children, timeout=5)
                check(proc.returncode == 0 and not alive)
    check(not endpoint.exists() and not folder.exists())
    return dict(
        layer="renderer_and_discovery",
        revision=REVISION,
        codex_go=CODE,
        helper_go=HELPER,
        go_archive=GO,
        go="1.27.5 darwin-arm64",
        codex=CODEX,
        transport="stdio",
        mode="0600",
        matching_arguments=True,
        tools=TOOLS,
        credit_nusd=0,
        turns=0,
        daemon=False,
        socket_removed=True,
        child_processes_stopped=True,
        provider_exit=0,
    )
