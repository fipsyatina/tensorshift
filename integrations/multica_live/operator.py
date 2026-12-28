"""Client side of a trusted disposable-guest controller. Never provision a host."""

import hashlib
import json
import os
import re
import secrets
import select
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import IO

from .common import (
    BASE,
    BINARY,
    BRIDGE,
    CODEX,
    LLAMA,
    MODEL,
    R06,
    REVISION,
    ROOT,
    WEIGHTS,
    Row,
    check,
    clean,
    codex_version,
    decode,
    digest,
    same,
)
from .evidence import TASK_DIGEST, Binding, expected, reconcile, studies, task
from .turn import probe

PG = BASE / "pg16/bin"
GATES = (
    "server_ready",
    "daemon_ready",
    "dedicated_os_boundary",
    "fresh_runtime",
    "clean_homes",
    "no_account_or_proxy",
    "no_telemetry",
    "no_uploads",
    "no_notifications",
    "fallback_disabled",
    "egress_denial_tested",
    "only_private_sockets_and_loopback",
    "no_shell_or_user_files",
    "three_tool_allowlist",
    "paused_before_claim",
    "operator_uuid_binding",
    "pre_teardown_sql_capture",
    "separate_completion_capture",
    "disposable_postgres",
    "contract_passed",
    "provider_passed",
    "demo_passed",
)
REQUIRED = dict.fromkeys(GATES, True) | dict(
    revision=REVISION,
    workspace_count=1,
    agent_count=1,
    concurrency=1,
    warm_pool=0,
    model_sha256=MODEL,
    codex=CODEX,
)


def check_registry(folder: Path) -> Path:
    check(folder.is_absolute() and folder == folder.resolve(strict=True))
    owner = folder.lstat()
    check(
        folder.is_dir()
        and not folder.is_relative_to(ROOT)
        and not ROOT.is_relative_to(folder)
    )
    check(owner.st_uid == os.getuid() and stat.S_IMODE(owner.st_mode) == 0o700)
    return folder


def check_inputs() -> None:
    for name, pin in (
        (
            "r07/inputs.sha256",
            "13848b834a11046a0f8ed94a44d887bbf3befccf016a4b5d3ec850f150ff86e9",
        ),
        (
            "r05/protected.sha256",
            "ee803e3c6ff128f43d56bda38721ac0b22f95654ccc06baa1d73b2798307ad94",
        ),
    ):
        index = ROOT / "reports" / name
        check(digest(index) == pin)
        for row in index.read_text().splitlines():
            checksum, filename = row.split("  ", 1)
            if filename.startswith(
                (
                    "integrations/multica/",
                    "scripts/postgres.py",
                    "scripts/with-uv",
                    "src/tensorshift/",
                )
            ):
                check(digest(ROOT / filename) == checksum)
    expected()
    studies()
    task()


def inspect() -> Row:
    bins = (
        "multica",
        "multica-daemon",
        "multica-server",
        "docker",
        "podman",
        "colima",
        "limactl",
        "vfkit",
        "qemu-system-aarch64",
    )
    pg = all((PG / b).is_file() for b in ("initdb", "pg_ctl", "postgres"))
    version = codex_version()
    model = (
        WEIGHTS.exists()
        and BINARY.exists()
        and digest(WEIGHTS) == MODEL
        and digest(BINARY) == LLAMA
    )
    check_inputs()
    return dict(
        binary_on_path={b: bool(shutil.which(b)) for b in bins},
        multica_app=Path("/Applications/Multica.app").exists(),
        codex=version,
        pinned_model_and_runner=model,
        bridge_installed=BRIDGE.is_file(),
        postgres_binaries=pg,
        named_runtime_inputs_ready=pg
        and BRIDGE.is_file()
        and version == CODEX
        and model,
        pinned_revision=REVISION,
        model_sha256=MODEL,
        probe_started=False,
        grant_issued=False,
    )


class Controller:
    """One bounded private socket, separate from daemon and agent. No TCP, file or env fallback."""

    def __init__(self, path: Path):
        check(
            path.name == "tensorshift-r08.sock"
            and path.is_absolute()
            and path.resolve(strict=True) == path
        )
        node = path.lstat()
        check(
            stat.S_ISSOCK(node.st_mode)
            and node.st_uid == 0
            and not node.st_mode & 0o007
        )
        for directory in path.parents:
            info = directory.stat()
            check(info.st_uid == 0 and not info.st_mode & 0o022)
        self.sock = socket.socket(socket.AF_UNIX)
        try:
            self.sock.settimeout(15)
            self.sock.connect(str(path))
            if sys.platform == "darwin":
                # Darwin xucred begins with the version and effective uid.
                peer = self.sock.getsockopt(0, getattr(socket, "LOCAL_PEERCRED"), 128)
                check(struct.unpack_from("II", peer) == (0, 0))
            elif sys.platform == "linux":
                peer = self.sock.getsockopt(
                    socket.SOL_SOCKET, getattr(socket, "SO_PEERCRED"), 12
                )
                check(struct.unpack("iII", peer)[1] == 0)
            else:
                raise ValueError
            self.reader = self.sock.makefile("rb")
        except BaseException:
            self.sock.close()
            raise

    def request(self, action: str, **args: object) -> Row:
        nonce = secrets.token_hex(16)
        self.sock.settimeout(90 if action == "complete" else 15)
        self.sock.sendall(
            json.dumps(dict(action=action, nonce=nonce, **args)).encode() + b"\n"
        )
        raw = self.reader.readline(65537)
        check(raw.endswith(b"\n"))
        reply = decode(raw)
        check(reply.pop("nonce") == nonce)
        return reply

    def close(self) -> None:
        self.reader.close()
        self.sock.close()


def marker(registry: Path, binding: Binding) -> Path:
    return registry / (
        "ts-r06-used-" + hashlib.sha256(binding.task.encode()).hexdigest()
    )


def check_settings(config: Row, handle: str) -> None:
    check(re.fullmatch("tsr06-[a-z0-9_]{8}", handle))
    endpoint = Path("/tmp") / handle / "grant.sock"
    same(
        config,
        dict(
            mcpServers=dict(
                tensorshift_r06=dict(
                    command="/usr/bin/env",
                    args=["-i", str(BRIDGE), "--scope", str(endpoint)],
                )
            )
        ),
    )
    check(
        endpoint.is_socket()
        and not endpoint.is_symlink()
        and not endpoint.parent.is_symlink()
    )
    check(
        stat.S_IMODE(endpoint.stat().st_mode) == 0o600
        and endpoint.stat().st_uid == os.getuid()
    )
    check(
        stat.S_IMODE(endpoint.parent.stat().st_mode) == 0o700
        and endpoint.parent.stat().st_uid == os.getuid()
    )


def line(stream: IO[bytes]) -> bytes:
    check(select.select([stream], [], [], 30)[0])
    raw = stream.readline(8192)
    check(raw.endswith(b"\n"))
    return raw


def inspect_guest(control: Controller) -> Path:
    inspection = control.request("inspect")
    check(set(inspection) == {"gates", "registry"})
    same(inspection["gates"], REQUIRED)
    return check_registry(Path(inspection["registry"]))


def _launch(control: Controller, registry: Path) -> Row:
    # Gate applies in this same guest, after its isolation has been authenticated.
    check(probe()["completed"] is True)
    check_inputs()
    check(inspect_guest(control) == registry)
    held = control.request("hold", task_sha256=TASK_DIGEST)
    binding = Binding(**held["binding"])
    ids = binding.ids()
    same(
        held,
        dict(
            binding=ids,
            claimed=0,
            normal_task=True,
            paused=True,
            task_sha256=TASK_DIGEST,
        ),
    )
    tombstone = marker(registry, binding)
    check(not os.path.lexists(tombstone))
    with tempfile.TemporaryDirectory(dir="/tmp") as name:
        env = clean(Path(name)) | dict(UV_OFFLINE="1", TS_PGBIN=str(PG))
        command: list[str | Path] = [
            R06 / "run",
            "smoke",
            "--isolated-local",
            "--registry",
            registry,
            "--workspace",
            binding.workspace,
            "--agent",
            binding.agent,
            "--task",
            binding.task,
        ]
        proc = subprocess.Popen(
            command,
            env=env,
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )
        handle = None
        try:
            stream = proc.stdout
            if stream is None:
                raise RuntimeError
            config = decode(line(stream))
            prefix = b"Teardown with ./integrations/multica/run teardown "
            header = line(stream)
            check(header.startswith(prefix))
            parsed = header[len(prefix) : -1].decode("ascii")
            check_settings(config, parsed)
            handle = parsed
            check(tombstone.is_dir() and not tombstone.is_symlink())
            check(line(stream) == task().encode() and line(stream) == b"\n")
            ack = control.request("configure", binding=ids, managed=config)
            same(ack, dict(binding=ids, managed=config, claimed=0, paused=True))
            check_settings(config, parsed)
            check(
                check_registry(registry) == registry
                and tombstone.is_dir()
                and not tombstone.is_symlink()
            )
            check(proc.poll() is None)
            same(
                control.request("release", binding=ids, text=task()),
                dict(binding=ids, released=True),
            )
            until = time.monotonic() + 615
            while proc.poll() is None:
                check(time.monotonic() < until)
                # Disconnect or unsolicited frame revokes this single-flight session.
                check(not select.select([control.sock], [], [], 0.2)[0])
            raw, _ = proc.communicate(timeout=5)
            check(
                proc.returncode == 0
                and tombstone.is_dir()
                and not tombstone.is_symlink()
            )
            # The R06 aggregate is read before pg_ctl teardown by the harness.
            # Await the independent delivered answer even if the bridge closed first.
            capture = control.request("complete", binding=ids)
            check(tombstone.is_dir() and not tombstone.is_symlink())
            return reconcile(binding, capture, decode(raw), fixture=False) | dict(
                layer="live"
            )
        finally:
            if proc.poll() is None:
                if handle:
                    subprocess.run(
                        [R06 / "run", "teardown", handle],
                        env=env,
                        cwd=ROOT,
                        timeout=15,
                        capture_output=True,
                        check=False,
                    )
                # The harness expires on its own. Never kill its database wrapper.
                proc.wait(timeout=630)


def operate(path: Path | None, smoke: bool) -> tuple[Row, int]:
    result = inspect()
    result.update(
        status="BLOCKED",
        operator_registry=False,
        isolated_local_model_turn="NOT RUN",
        attested={k: False for k in GATES},
    )
    if path is None:
        return result, 1
    control = Controller(path)
    try:
        registry = inspect_guest(control)
        result.update(attested=REQUIRED, operator_registry=True)
        if not result["named_runtime_inputs_ready"]:
            return result, 1
        if not smoke:
            return result | dict(status="PASS", requires_fresh_turn=True), 0
        try:
            return _launch(control, registry) | dict(status="PASS"), 0
        except BaseException:
            # Abort only the guest resources attached to this authenticated session.
            control.request("stop_and_reconcile")
            raise
    finally:
        control.close()
