"""Download one public, checksum-pinned local model. Never invoke inference."""

import hashlib
import json
import subprocess
from pathlib import Path

from postgres import BASE

REGISTRY = "https://registry.ollama.ai/v2/library/qwen2.5"
DIGEST = "a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67"


def fetch(url: str, dest: Path, checksum: str):
    dest.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = dest.with_suffix(".partial")
    file = dest if dest.exists() else tmp
    if not dest.exists():
        subprocess.run(
            [
                "curl",
                "-qfsSL",
                "--proto",
                "=https",
                "--proto-redir",
                "=https",
                "--max-time",
                "300",
                "--retry",
                "2",
                url,
                "-o",
                str(tmp),
            ],
            check=True,
        )
    with file.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
            raise SystemExit("Digest mismatch. Refusing model installation.")
    return file


def main():
    directory = BASE / "ollama-models"
    manifest = directory / "manifests/registry.ollama.ai/library/qwen2.5/0.5b"
    file = fetch(REGISTRY + "/manifests/0.5b", manifest, DIGEST)
    data = json.loads(file.read_text())
    for layer in [data["config"], *reversed(data["layers"])]:
        digest = layer["digest"]
        dest = directory / "blobs" / digest.replace(":", "-")
        tmp = fetch(REGISTRY + "/blobs/" + digest, dest, digest.split(":")[1])
        assert tmp.stat().st_size == layer["size"]
        if layer["mediaType"].endswith("license"):
            assert "Apache License" in tmp.read_text()
        if tmp != dest:
            tmp.rename(dest)
        print(layer["mediaType"], layer["size"], "bytes verified", flush=True)
    if file != manifest:
        file.rename(manifest)


if __name__ == "__main__":
    main()
