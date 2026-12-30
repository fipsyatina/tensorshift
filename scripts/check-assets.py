"""Inspect a public source copy or an explicit build without extracting its archives."""

import argparse
import gzip
import io
import json
import os
import re
import stat
import subprocess
import tarfile
import unicodedata
import zipfile
import zlib
from base64 import b64encode
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OMISSIONS = "fa02e7de6a75c45dcd04ed6f872760920e7b2108f150833629e10a224f42ffe4"
# SHA-256 of sorted "<sha256>  <path>\n" records for 30 containers and 8 visual assets.
REVIEWED = "d540a1b9198a8eb974008f6dc071eb434bd1793ffb76172e254834be53fe81c3"
# New source pages have independent pins. Keep the 38 original assets sealed.
ADDITIONS = {
    "routing_lab/index.html": "ae6a354c20f367a8de10090e4edb735f6930482d39b8bb725286a4decb0abe12"
}
MAX_MEMBER = 220 * 1024**2  # The largest frozen JSONL expands to 188,891,192 bytes.
CACHES = {".ruff_cache", ".mypy_cache", ".pytest_cache", "__pycache__", ".venv"}
TRANSIENT = {"runs", "dist", ".git"}
RASTER = (".png", ".jpeg", ".jpg", ".gif", ".webp", ".avif", ".bmp", ".ico")
# Prefix lengths are multiples of three to avoid padding or partial sextets.
ENCODED = tuple(
    b64encode(prefix) for prefix in (b"\x89PNG\r\n", b"PK\x03", b"\x1f\x8b\x08")
)
INLINE = re.compile(
    rb"data\s*:\s*image/|;\s*base64\s*,|<(?:image|img)\b", re.IGNORECASE
)


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def unavailable(error: OSError) -> None:
    raise error


def read(path: Path) -> bytes:
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Link or special file")
    require(info.st_size <= MAX_MEMBER, "Oversized file")
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb"
    ) as f:
        require(os.path.samestat(info, os.fstat(f.fileno())), "File replaced")
        data = f.read(info.st_size + 1)
    require(len(data) == info.st_size, "Size changed")
    return data


class Names:
    """Reject ambiguous names, including file-as-parent and case collisions."""

    def __init__(self) -> None:
        self.entries: set[str] = set()
        self.parents: set[str] = set()
        self.files: set[str] = set()

    def add(self, name: str, folder: bool) -> None:
        key = unicodedata.normalize("NFC", name).casefold()
        parts = key.split("/")
        require(
            not set(parts).intersection({"", ".", "..", "private"} | CACHES | TRANSIENT)
            and not any(c in key for c in ("\\", ":", "\0"))
            and not any(ord(c) < 32 for c in key),
            "Unsafe archive or source path",
        )
        require(key not in self.entries, "Duplicate entry")
        self.entries.add(key)
        for i in range(1, len(parts)):
            parent = "/".join(parts[:i])
            require(parent not in self.files, "File shadows directory")
            self.parents.add(parent)
        if not folder:
            require(key not in self.parents, "File shadows directory")
            self.files.add(key)


class Scan:
    def __init__(self, root: Path) -> None:
        evidence = root / "evidence"
        require(not evidence.is_symlink(), "Linked evidence directory")
        data = read(evidence / "omissions.json")
        require(sha256(data).hexdigest() == OMISSIONS, "Unreviewed omission manifest")
        rows = json.loads(data)
        self.digests = {item["sha256"] for item in rows}
        self.banned = {Path(item["path"]).name.casefold() for item in rows}
        self.counts: Counter[str] = Counter()

    def bound(self, size: int) -> None:
        require(0 <= size <= MAX_MEMBER, "Oversized member")
        require(self.counts["bytes"] + size <= 2 * 1024**3, "Expansion limit")

    def inspect(self, name: str, data: bytes, depth: int = 0) -> str:
        self.bound(len(data))
        self.counts["bytes"] += len(data)
        self.counts["files"] += 1
        require(depth <= 8 and self.counts["files"] <= 10000, "Archive limits exceeded")
        digest = sha256(data).hexdigest()
        require(digest not in self.digests, "Withheld digest")
        leaf = name.rsplit("/", 1)[-1].casefold()
        require(
            leaf not in self.banned and not leaf.endswith(RASTER), "Forbidden asset"
        )
        require(b"\x89PNG\r\n\x1a\n" not in data, "Embedded PNG")
        if data.startswith(b"\x1f\x8b"):
            self.counts["gzip"] += 1
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
                self.inspect(
                    name.removesuffix(".gz"), gz.read(MAX_MEMBER + 1), depth + 1
                )
        elif data.startswith(b"PK\x03\x04"):
            self.counts["zip"] += 1
            self.zip(data, depth)
        elif data[257:262] == b"ustar":
            self.counts["tar"] += 1
            self.tar(data, depth)
        else:
            require(
                not leaf.endswith((".whl", ".zip", ".tar", ".gz")), "Invalid container"
            )
            require(b"\0" not in data, "Opaque data")
            if not data.isascii():
                data.decode("utf-8")
            # Long immutable telemetry streams contain only JSON text. Check signatures
            # in all streams and markup in source files or embedded objects.
            require(not any(prefix in data for prefix in ENCODED), "Encoded binary")
            if b"<" in data or b";" in data or b"image/" in data.lower():
                require(INLINE.search(data) is None, "Unreviewed embedded media")
        return digest

    def zip(self, data: bytes, depth: int) -> None:
        names = Names()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(not z.comment and data[-22:-18] == b"PK\x05\x06", "ZIP trailer")
            require(len(z.infolist()) <= 10000, "ZIP limit")
            for m in z.infolist():
                folder = m.is_dir()
                names.add(m.orig_filename.removesuffix("/"), folder)
                kind = stat.S_IFMT(m.external_attr >> 16)
                require(
                    kind in {0, stat.S_IFDIR if folder else stat.S_IFREG},
                    "ZIP link or special file",
                )
                require(
                    not m.comment and not m.extra and not m.flag_bits & 1,
                    "Unreviewed ZIP metadata",
                )
                self.bound(m.file_size)
                content = z.read(m)
                require(len(content) == m.file_size, "ZIP size")
                if folder:
                    require(not content, "Directory payload")
                else:
                    self.inspect(m.filename, content, depth + 1)

    def tar(self, data: bytes, depth: int) -> None:
        names = Names()
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as bundle:
            for i, member in enumerate(bundle):
                require(i < 10000, "TAR limit")
                names.add(member.name, member.isdir())
                require(
                    member.type in (b"0", b"\0", b"5") and not member.linkname,
                    "TAR link or special file",
                )
                if member.isdir():
                    require(not member.size, "Directory payload")
                    continue
                self.bound(member.size)
                stream = bundle.extractfile(member)
                if stream is None:
                    raise ValueError("Unreadable TAR file")
                with stream:
                    content = stream.read(member.size + 1)
                require(len(content) == member.size, "TAR size")
                self.inspect(member.name, content, depth + 1)
            require(not data[bundle.offset :].strip(b"\0"), "Unreviewed TAR trailer")

    def source(self, root: Path) -> None:
        reviewed: dict[str, str] = {}
        names = Names()
        # Ignore only reproducible working directories. A forced Git addition to
        # any of them invalidates the source boundary even in a populated checkout.
        require(not (root / ".git").is_symlink(), "Linked Git metadata")
        if (root / ".git").exists():
            tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
            for record in tracked.split(b"\0")[:-1]:
                parts = Path(os.fsdecode(record)).parts
                require(
                    parts[0] not in TRANSIENT and not CACHES.intersection(parts),
                    "Tracked transient",
                )
        for folder, dirs, files in root.walk(on_error=unavailable):
            for child in dirs.copy():
                if child in CACHES or (folder == root and child in TRANSIENT):
                    dirs.remove(child)
                    continue
                names.add((folder / child).relative_to(root).as_posix(), True)
            for child in files:
                path = folder / child
                name = path.relative_to(root).as_posix()
                names.add(name, False)
                data = read(path)
                digest = self.inspect(name, data)
                self.counts["source_files"] += 1
                if (
                    path.suffix.casefold()
                    in {".gz", ".zip", ".whl", ".tar", ".svg", ".html", ".cast"}
                    or name.startswith("ops/grafana/dashboards/")
                    or data.startswith((b"PK\x03\x04", b"\x1f\x8b"))
                    or data[257:262] == b"ustar"
                ):
                    reviewed[name] = digest
        self.counts["reviewed_assets"] = len(reviewed)
        for name, expected in ADDITIONS.items():
            require(
                reviewed.pop(name, None) == expected,
                f"Missing or changed asset: {name}",
            )
        records = "".join(f"{h}  {n}\n" for n, h in sorted(reviewed.items()))
        require(
            sha256(records.encode()).hexdigest() == REVIEWED,
            "Reviewed asset roster changed",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--file", type=Path, help="inspect a separate build instead of the source tree"
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        scan = Scan(ROOT)
        if args.file:
            scan.inspect(args.file.name, read(args.file))
        else:
            scan.source(ROOT)
    except (
        OSError,
        EOFError,
        ValueError,
        tarfile.TarError,
        zipfile.BadZipFile,
        zlib.error,
        RuntimeError,
    ) as error:
        raise SystemExit(f"FAIL asset scan. {error}") from None
    print(
        json.dumps(scan.counts, sort_keys=True)
        if args.json
        else f"PASS asset scan {dict(scan.counts)}"
    )


if __name__ == "__main__":
    main()
