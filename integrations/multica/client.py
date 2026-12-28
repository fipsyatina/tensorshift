"""Independent JSON-RPC client for testing real stdio discovery and framing."""

import json
import select
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4

from launcher import SINGLE, TOOLS, grant, scan
from ts_multica.scope import Row, Scope, require

EXTRACT, RECEIPT, STUDY = TOOLS
SAMPLE = {"case_id": SINGLE, "step_id": "order-01"}


class Client:
    def __init__(self, process: subprocess.Popen[bytes], scope: Scope) -> None:
        self.process = process
        self.scope = scope
        self.serial = 0
        self.version = ""

    def initialize(self) -> None:
        self.send(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "r06-offline", "version": "1"},
            },
        )
        init = self.receive()
        require("tools" in init["capabilities"])
        self.version = init["protocolVersion"]
        require(self.version == "2025-11-25")
        self.send("notifications/initialized", {}, notify=True)
        self.send("tools/list", {})
        catalog = self.receive()["tools"]
        require([entry["name"] for entry in catalog] == list(TOOLS))
        for tool, keys in zip(
            catalog, ({"case_id", "step_id"}, {"request_id"}, {"study"}), strict=True
        ):
            schema = tool["inputSchema"]
            require(set(schema["required"]) == set(schema["properties"]) == keys)
            require(schema["additionalProperties"] is False)

    def send(self, method: str, params: Row, *, notify: bool = False) -> int:
        obj: Row = dict(jsonrpc="2.0", method=method, params=params)
        if not notify:
            self.serial += 1
            obj["id"] = self.serial
        stdin = self.process.stdin
        if not stdin:
            raise RuntimeError
        stdin.write(json.dumps(obj).encode() + b"\n")
        stdin.flush()
        return self.serial

    def receive(self, *, allow_result: bool = False) -> Row:
        stdout = self.process.stdout
        if not stdout:
            raise RuntimeError
        require(select.select([stdout], [], [], 12)[0], "protocol_timeout")
        raw = stdout.readline(16385)
        scan(raw, self.scope, allow_result=allow_result)
        require(len(raw) <= 16384 and raw.endswith(b"\n"), "protocol_framing")
        obj = json.loads(raw)
        require(
            obj["jsonrpc"] == "2.0" and obj["id"] == self.serial and "result" in obj
        )
        result: Row = obj["result"]
        return result

    def call(self, name: str, args: Row, *, error: bool = False) -> Row:
        self.send("tools/call", {"name": name, "arguments": args})
        obj = self.receive(allow_result=name == EXTRACT and not error)
        require(obj["isError"] == error, "unexpected_tool_status")
        result: Row = obj["structuredContent"]
        require(json.loads(obj["content"][0]["text"]) == result)
        return result


@contextmanager
def connected(scope: Scope, config: Row, *, killed: bool = False) -> Iterator[Client]:
    server = config["mcpServers"]["tensorshift_r06"]
    # Simulate both a provider that passes task variables and an inherited proxy.
    fake = {
        "MULTICA_TOKEN": "multica-canary",
        "MULTICA_WORKSPACE_ID": "other",
        "MULTICA_AGENT_ID": "other",
        "MULTICA_TASK_ID": "other",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "HTTP_PROXY": "http://127.0.0.1:1",
        "TS_VERIFIER_TOKEN": "rejected-input-canary",
    }
    with tempfile.TemporaryFile() as logs:
        proc = subprocess.Popen(
            [server["command"], *server["args"]],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=logs,
            env=fake,
            bufsize=0,
            cwd="/tmp",
        )
        try:
            client = Client(proc, scope)
            client.initialize()
            yield client
        finally:
            if proc.stdin:
                proc.stdin.close()
            try:
                exit_code = proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            logs.seek(0)
            scan(logs.read(), scope)
            require(exit_code == (-9 if killed else 0), "child_exit")
            if proc.stdout:
                remaining = proc.stdout.read()
                proc.stdout.close()
                scan(remaining, scope)
                require(not remaining, "unexpected_frame")


def contract() -> Row:
    with grant(23456, cap=0) as (scope, config), connected(scope, config) as client:
        for name, args in [
            (EXTRACT, SAMPLE | {"text": "rejected-input-canary"}),
            (EXTRACT, SAMPLE | {"task": "other"}),
            (EXTRACT, SAMPLE | {"case_id": "c99999"}),
            (EXTRACT, SAMPLE | {"step_id": "order-99"}),
            (EXTRACT, SAMPLE),
            (RECEIPT, {"request_id": "req_" + str(uuid4())}),
            (STUDY, {"study": "../../private"}),
            ("invalid_tool", {}),
        ]:
            require("error" in client.call(name, args, error=True))
        return dict(
            version=client.version,
            tools=len(TOOLS),
            rejected=8,
            launch="env -i",
            network_calls=0,
            provider_contract="codex stdio fixture",
        )
