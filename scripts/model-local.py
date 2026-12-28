"""Ephemeral loopback Ollama with no global settings, cloud or account."""

import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from postgres import BASE


def main():
    binary = Path(os.environ.get("TS_OLLAMA_BIN", ".tools/ollama/ollama")).resolve()
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryFile() as logs:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        host = f"127.0.0.1:{port}"
        env = {
            "HOME": home,
            "PATH": "/usr/bin:/bin",
            "OLLAMA_HOST": host,
            "OLLAMA_NO_CLOUD": "1",
            "OLLAMA_MODELS": str(BASE / "ollama-models"),
            "OLLAMA_CONTEXT_LENGTH": "2048",
            "OLLAMA_NUM_PARALLEL": "1",
            "OLLAMA_MAX_LOADED_MODELS": "1",
        }
        server = subprocess.Popen([binary, "serve"], env=env, stdout=logs, stderr=logs)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise SystemExit("Local Ollama process exited")
                try:
                    with httpx.Client(
                        base_url="http://" + host, trust_env=False, timeout=1
                    ) as client:
                        version = (
                            client.get("/api/version")
                            .raise_for_status()
                            .json()["version"]
                        )
                        print("Ollama", version, "on loopback", flush=True)
                        break
                except httpx.HTTPError:
                    time.sleep(0.1)
            else:
                raise SystemExit("Local setup timeout")
            return subprocess.call(
                [sys.executable, *sys.argv[1:]],
                env={
                    **os.environ,
                    "TS_OLLAMA_PORT": str(port),
                    "TS_OLLAMA_PID": str(server.pid),
                },
            )
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    sys.exit(main())
