"""A single no-authority function probe, separate from Codex and Multica."""

import json
import subprocess
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx

from .common import (
    BINARY,
    LLAMA,
    MODEL,
    SANDBOX,
    SBPL,
    WEIGHTS,
    Row,
    check,
    clean,
    digest,
    same,
    unique,
)

NAME = "synthetic_echo"
TOOL: Row = dict(
    type="function",
    function=dict(
        name=NAME,
        description="Echo a synthetic color.",
        parameters=dict(
            type="object",
            required=["color"],
            properties=dict(color=dict(type="string")),
            additionalProperties=False,
        ),
    ),
)


def echo(*, color: str) -> str:
    check(color == "blue")
    return color


@contextmanager
def model() -> Iterator[httpx.Client]:
    check(digest(BINARY) == LLAMA and digest(WEIGHTS) == MODEL)
    policy = (
        SBPL
        + f"(deny file-read* file-write* (subpath {json.dumps(str(Path.home()))}))"
        + f"(allow file-read* (subpath {json.dumps(str(BINARY.parent))}) (literal {json.dumps(str(WEIGHTS))}))"
    )
    with tempfile.TemporaryDirectory(dir="/tmp") as name:
        folder = Path(name)
        endpoint = folder / "probe.sock"
        proc = subprocess.Popen(
            [
                SANDBOX,
                "-p",
                policy,
                str(BINARY),
                "-m",
                str(WEIGHTS),
                "--host",
                str(endpoint),
                "--no-webui",
                "--no-agent",
                "--no-ui-mcp-proxy",
                "--jinja",
                "--alias",
                "local",
                "-ngl",
                "0",
                "-np",
                "1",
                "-c",
                "2048",
                "-t",
                "2",
            ],
            cwd=folder,
            env=clean(folder),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            with httpx.Client(
                transport=httpx.HTTPTransport(uds=str(endpoint), trust_env=False),
                base_url="http://localhost",
                timeout=30,
                trust_env=False,
            ) as client:
                for _ in range(200):
                    check(proc.poll() is None)
                    if (
                        endpoint.is_socket()
                        and client.get("/health").status_code == 200
                    ):
                        break
                    time.sleep(0.1)
                else:
                    raise TimeoutError
                yield client
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            check(proc.returncode in (0, -15))
    check(not endpoint.exists())


def probe() -> Row:
    with model() as client:
        response = client.post(
            "/v1/chat/completions",
            json=dict(
                model="local",
                temperature=0,
                seed=10,
                max_tokens=96,
                tools=[TOOL],
                tool_choice="auto",
                stream=False,
                messages=[
                    dict(
                        role="user",
                        content="Call the synthetic_echo function once with color blue.",
                    )
                ],
            ),
        )
        response.raise_for_status()
        result = response.json(object_pairs_hook=unique)
        (choice,) = result["choices"]
        check(
            choice["message"]["role"] == "assistant"
            and choice["finish_reason"] == "tool_calls"
        )
        (call,) = choice["message"].get("tool_calls", [])
        check(
            call["id"]
            and call["type"] == "function"
            and call["function"]["name"] == NAME
        )
        arguments = json.loads(call["function"]["arguments"], object_pairs_hook=unique)
        same(arguments, {"color": "blue"})
        check(echo(**arguments) == "blue")
    return dict(
        layer="direct_model_only",
        engine="llama-server 1.2.0-dev 868803eb5",
        engine_sha256=LLAMA,
        model="Qwen2.5 0.5B",
        model_sha256=MODEL,
        turns=1,
        tool=NAME,
        tool_calls=1,
        arguments_match=True,
        bridge=False,
        codex=False,
        transport="private Unix socket",
        ip_sandbox=True,
        socket_removed=True,
    )
