"""One real Codex dynamic-tool turn. No MCP grant or Multica authority."""

import json
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from .common import (
    CODEX,
    MODEL,
    SANDBOX,
    Row,
    check,
    clean,
    codex_version,
    decode,
    same,
)
from .model import NAME, TOOL, echo, model

PROMPT = "Call the synthetic_echo function once with color blue. After receiving the result just say Done."


def probe() -> Row:
    exe = shutil.which("codex")
    check(exe and codex_version() == CODEX)
    observed: list[Row] = []
    with model() as client, tempfile.TemporaryDirectory(dir="/tmp") as name:

        class Forwarder(BaseHTTPRequestHandler):
            def setup(self) -> None:
                self.request.settimeout(5)
                super().setup()

            def log_message(self, format: str, *args: object) -> None:
                pass

            def do_POST(self) -> None:
                self.connection.settimeout(5)
                try:
                    check(
                        self.path == "/v1/responses"
                        and len(observed) < 2
                        and "Authorization" not in self.headers
                    )
                    n = int(self.headers["Content-Length"])
                    check(0 < n <= 65536)
                    request = decode(self.rfile.read(n))
                    check(request["model"] == "local" and request["stream"] is True)
                    (tool,) = request["tools"]
                    check(tool["type"] == "function" and tool["name"] == NAME)
                    check(request.get("tool_choice", "auto") == "auto")
                    returned = [
                        msg
                        for msg in request["input"]
                        if msg["type"] == "function_call_output"
                    ]
                    if observed:
                        (reply,) = returned
                        check(
                            reply["call_id"] == call["callId"]
                            and reply["output"] == value
                        )
                    else:
                        check(not returned)
                    request.update(temperature=0, seed=10, max_output_tokens=96)
                    response = client.post("/v1/responses", json=request)
                    response.raise_for_status()
                    payload = response.content
                    frames = [
                        decode(row[6:])
                        for row in payload.splitlines()
                        if row.startswith(b"data: {")
                    ]
                    (done,) = [
                        frame
                        for frame in frames
                        if frame.get("type") == "response.completed"
                    ]
                    observed.append(done["response"])
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                except Exception:
                    self.send_error(400)

        with HTTPServer(("127.0.0.1", 0), Forwarder) as server:
            folder = Path(name).resolve()
            port = server.server_port
            network = f'(version 1)(allow default)(deny network*)(allow network-outbound (remote ip "localhost:{port}"))'
            with socket.socket() as denied:
                denied.bind(("127.0.0.1", 0))
                denied.listen()
                # Verify the exact network clause with a second owned listening
                # socket. No contact with external destinations is required.
                subprocess.run(
                    [
                        SANDBOX,
                        "-p",
                        network,
                        sys.executable,
                        "-IS",
                        "-c",
                        "import errno,socket,sys; s=socket.socket(); s.settimeout(1); "
                        "sys.exit(s.connect_ex(('127.0.0.1',int(sys.argv[1]))) not in (errno.EPERM,errno.EACCES))",
                        str(denied.getsockname()[1]),
                    ],
                    cwd=folder,
                    env=clean(folder),
                    timeout=5,
                    capture_output=True,
                    check=True,
                )
            policy = (
                network
                + f"""
            (deny process-exec)(allow process-exec (literal {json.dumps(exe)}))
            (deny file-write*)(allow file-write* (subpath "{folder}") (literal "/dev/null"))
            (deny file-read* (subpath "/Users"))"""
            )
            (folder / "config.toml").write_text(f"""
model_provider="r08"
model="local"
check_for_update_on_startup=false
web_search="disabled"
[features]
shell_tool=false
apps=false
plugins=false
hooks=false
daemon_auto_start=false
[analytics]
enabled=false
[model_providers.r08]
name="R08"
base_url="http://127.0.0.1:{port}/v1"
wire_api="responses"
requires_openai_auth=false
request_max_retries=0
stream_max_retries=0
supports_websockets=false
""")
            thread = threading.Thread(target=server.serve_forever, args=(0.05,))
            proc = subprocess.Popen(
                [SANDBOX, "-p", policy, str(exe), "app-server", "--listen", "stdio://"],
                env=clean(folder),
                cwd=folder,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
            )
            thread.start()
            incoming, outgoing = proc.stdout, proc.stdin
            assert incoming and outgoing
            end = time.monotonic() + 45

            def send(body: Row) -> None:
                outgoing.write(json.dumps(body).encode() + b"\n")

            def read(seq: int = 0) -> Row:
                while time.monotonic() < end:
                    check(
                        select.select(
                            [incoming], [], [], max(0, end - time.monotonic())
                        )[0]
                    )
                    f = decode(incoming.readline(65537))
                    check("error" not in f)
                    if f.get("id") == seq and "method" not in f:
                        return dict(f["result"])
                    if not seq and ("id" in f or f.get("method") == "turn/completed"):
                        return f
                raise TimeoutError

            try:
                send(
                    dict(
                        id=1,
                        method="initialize",
                        params=dict(
                            clientInfo=dict(name="r08", version="1"),
                            capabilities=dict(experimentalApi=True),
                        ),
                    )
                )
                read(1)
                send(dict(method="initialized", params={}))
                function = TOOL["function"]
                spec = dict(
                    type="function",
                    name=NAME,
                    inputSchema=function["parameters"],
                    description=function["description"],
                )
                send(
                    dict(
                        id=2,
                        method="thread/start",
                        params=dict(
                            model="local",
                            modelProvider="r08",
                            environments=[],
                            selectedCapabilityRoots=[],
                            ephemeral=True,
                            allowProviderModelFallback=False,
                            baseInstructions="You are a helpful assistant.",
                            developerInstructions="",
                            isolatedDynamicTools=True,
                            dynamicTools=[spec],
                        ),
                    )
                )
                started = read(2)
                check(started["model"] == "local" and started["modelProvider"] == "r08")
                tid = started["thread"]["id"]
                send(
                    dict(
                        id=3,
                        method="turn/start",
                        params=dict(
                            threadId=tid, input=[dict(type="text", text=PROMPT)]
                        ),
                    )
                )
                turn = read(3)["turn"]["id"]
                event = read()
                check(event["method"] == "item/tool/call")
                call = event["params"]
                check(
                    call["threadId"] == tid
                    and call["turnId"] == turn
                    and call["tool"] == NAME
                )
                same(call["arguments"], {"color": "blue"})
                (actual,) = [
                    x for x in observed[0]["output"] if x["type"] == "function_call"
                ]
                check(actual["name"] == NAME and actual["call_id"] == call["callId"])
                same(decode(actual["arguments"].encode()), call["arguments"])
                value = echo(**call["arguments"])
                send(
                    dict(
                        id=event["id"],
                        result=dict(
                            success=True,
                            contentItems=[dict(type="inputText", text=value)],
                        ),
                    )
                )
                done = read()
                check(
                    done["method"] == "turn/completed"
                    and done["params"]["threadId"] == tid
                )
                check(
                    done["params"]["turn"]["id"] == turn
                    and done["params"]["turn"]["status"] == "completed"
                )
                check(len(observed) == 2)
                (answer,) = observed[1]["output"]
                check(
                    answer["type"] == "message"
                    and answer["role"] == "assistant"
                    and answer["content"]
                )
            finally:
                outgoing.close()
                try:
                    proc.wait(8)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
                finally:
                    server.shutdown()
                    thread.join(5)
                    check(not thread.is_alive())
                check(proc.returncode == 0)
    with socket.socket() as test:
        test.settimeout(1)
        check(test.connect_ex(("127.0.0.1", port)) != 0)
    check(not folder.exists())
    return dict(
        layer="codex_dynamic_tool_only",
        model_sha256=MODEL,
        codex=CODEX,
        provider="local Responses via loopback and private socket",
        tools=1,
        tool_calls=1,
        tool=NAME,
        arguments_match=True,
        completed=True,
        local_responses=2,
        listener_closed=True,
        other_loopback_denied=True,
        tool_result_returned=True,
        agent_turns=1,
        multica=False,
        mcp=False,
        credit_nusd=0,
        provider_exit=0,
    )
