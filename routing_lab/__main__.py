"""Write a portable, offline Routing Lab HTML document to standard output."""

import sys
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent


def standalone() -> bytes:
    page = (HERE / "index.html").read_text(encoding="utf-8")

    def replace_once(marker: str, replacement: str) -> None:
        nonlocal page
        if page.count(marker) != 1:
            raise ValueError(f"Expected exactly one {marker}")
        page = page.replace(marker, replacement)

    css = (HERE / "lab.css").read_text(encoding="utf-8")
    replace_once('<link rel="stylesheet" href="lab.css">', f"<style>{css}</style>")
    hashes = []
    for name in ("data.js", "metrics.js", "view.js"):
        script = (HERE / name).read_text(encoding="utf-8")
        if "</script" in script.lower():
            raise ValueError(f"Unsafe inline script in {name}")
        digest = b64encode(sha256(script.encode()).digest()).decode()
        hashes.append(f"'sha256-{digest}'")
        replace_once(f'<script src="{name}"></script>', f"<script>{script}</script>")
    replace_once("script-src 'self'", "script-src " + " ".join(hashes))
    return page.encode()


if __name__ == "__main__":
    sys.stdout.buffer.write(standalone())
