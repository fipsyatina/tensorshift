"""Verify or recover the frozen rc1 and R04 inputs from a local checkout."""

import argparse
import csv
import os
import secrets
import stat
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLE = "evidence/restore.csv"
TABLE_SHA256 = "4769e035f076ed1eb7bc160ef6d19c0a4490389be7d1ceebf8d07b1af0712ffb"


@contextmanager
def parent(root: Path, name: str, *, create: bool = False) -> Iterator[tuple[int, str]]:
    """Resolve each component relative to an open directory without following links."""
    *folders, leaf = name.split("/")
    if any(part in {"", ".", ".."} or "\\" in part for part in [*folders, leaf]):
        raise ValueError("Unsafe path in evidence table")
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    with ExitStack() as stack:
        fd = os.open(root, flags)
        stack.callback(os.close, fd)
        for folder in folders:
            if create:
                try:
                    os.mkdir(folder, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            fd = os.open(folder, flags, dir_fd=fd)
            stack.callback(os.close, fd)
        yield fd, leaf


def verified(root: Path, path: str, size: int, digest: str) -> bytes:
    with parent(root, path) as (fd, name):
        info = os.stat(name, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or info.st_size != size:
            raise ValueError(f"Expected a regular file of {size} bytes at {path}")
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                raise ValueError(f"File changed during verification at {path}")
            data = stream.read(size + 1)
    if len(data) != size or sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch at {path}")
    return data


def install(root: Path, path: str, data: bytes) -> None:
    with parent(root, path, create=True) as (fd, name):
        temp = f".restore-{secrets.token_hex(16)}"
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
        tmp = os.open(temp, flags, 0o600, dir_fd=fd)
        try:
            with os.fdopen(tmp, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            # Publish the complete file atomically. link fails if the name now exists.
            os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=fd)


def restore(root: Path, *, write: bool) -> int:
    # Pin the complete mapping, including exact names and byte counts.
    data = verified(root, TABLE, 10600, TABLE_SHA256)
    rows = csv.reader(data.decode("ascii").splitlines(), strict=True)
    next(rows)
    targets: set[str] = set()
    missing: dict[str, bytes] = {}
    unique: dict[str, bytes] = {}
    for dest, source, count, digest in rows:
        if (
            dest in targets
            or not dest.startswith(("dist/", "runs/r04/"))
            or not source.startswith(("evidence/", "reports/"))
        ):
            raise ValueError("Duplicate or unexpected evidence mapping")
        targets.add(dest)
        content = verified(root, source, int(count), digest)
        try:
            verified(root, dest, int(count), digest)
        except FileNotFoundError:
            if not write:
                raise ValueError(f"Missing {dest}. Run with --restore.") from None
            missing[dest] = unique.setdefault(digest, content)
    # Finish checking every input and existing destination before the first write.
    for path, content in missing.items():
        install(root, path, content)
    return len(missing)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="read only")
    mode.add_argument("--restore", action="store_true", help="install missing files")
    args = parser.parse_args()
    try:
        count = restore(ROOT, write=args.restore)
    except (OSError, ValueError, csv.Error) as error:
        raise SystemExit(f"Evidence check failed. {error}") from None
    print(f"74 pinned paths verified, {count} restored.")


if __name__ == "__main__":
    main()
