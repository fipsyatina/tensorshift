"""Verify the P02 evidence subset. Never certifies the full P01 inventory."""

import argparse
import csv
import json
import os
import stat
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
LIST = "evidence/public-inputs.csv"
OMIT = "evidence/omissions.json"
TABLE = "evidence/restore.csv"
STRICT = "scripts/restore-evidence.py"
GROUPS = {
    "R05": ("reports/r05/protected.sha256", "", 322),
    "rc1": ("evidence/rc1/SHA256SUMS", "dist/", 6),
    "R07": ("reports/r07/inputs.sha256", "", 89),
    "R08": ("reports/r08/evidence.sha256", "", 22),
}


def primitives() -> ModuleType:
    """Share the original no-follow, descriptor-relative operations verbatim."""
    path = ROOT / STRICT
    expected = "f37d12f15c1d3eb9523e38d4b07b479c0e48108957b31ca7aa3760b23b61355d"
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"Changed {STRICT}")
    source = path.read_bytes()
    if sha256(source).hexdigest() != expected:
        raise ValueError(f"Changed {STRICT}")
    mod = ModuleType("strict_evidence")
    mod.__file__ = str(path)
    # Use verified source even when an old .pyc exists. Do not write a cache.
    exec(compile(source, str(path), "exec"), mod.__dict__)
    return mod


@dataclass(frozen=True)
class Pin:
    size: int
    digest: str
    mode: int


SEALS = {
    LIST: Pin(
        43533, "5e2ee2df03011506be762e3192836a7376f677a913513bb3c82dc4130dd420be", 0o644
    ),
    OMIT: Pin(
        3986, "fa02e7de6a75c45dcd04ed6f872760920e7b2108f150833629e10a224f42ffe4", 0o644
    ),
}


@dataclass
class Result:
    paths: dict[str, str] = field(default_factory=dict)
    groups: dict[str, list[str]] = field(default_factory=dict)
    restored: int = 0

    def counts(self, names: list[str]) -> dict[str, int]:
        counts = Counter(self.paths[p] for p in names)
        return {
            key: counts[key] for key in ("verified", "withheld", "missing", "changed")
        }

    def report(self) -> dict[str, object]:
        return {
            "scope": "P02",
            "full_P01": "unavailable",
            **self.counts(list(self.paths)),
            "restored": self.restored,
            "inventories": {k: self.counts(v) for k, v in self.groups.items()},
            "issues": {
                n: s for n, s in self.paths.items() if s in {"missing", "changed"}
            },
        }


def members(root: Path, folder: str) -> Iterator[str]:
    """Inventory dedicated data directories without descending through links."""
    path = root / folder
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if not stat.S_ISDIR(info.st_mode):
        yield folder
        return
    for entry in path.iterdir():
        name = f"{folder}/{entry.name}"
        if entry.is_symlink() or not entry.is_dir():
            yield name
        else:
            yield from members(root, name)


def verify(root: Path, result: Result, *, write: bool) -> None:
    io = primitives()
    pins = SEALS.copy()
    data: dict[str, bytes] = {}

    checked: set[str] = set()

    def exact_parents(name: str) -> None:
        # A case-insensitive filesystem can open a different spelling.
        prefix = ""
        for part in name.split("/")[:-1]:
            prefix = f"{prefix}/{part}" if prefix else part
            if prefix not in checked:
                with io.parent(root, prefix) as (fd, leaf):
                    os.stat(leaf, dir_fd=fd, follow_symlinks=False)
                    if leaf not in os.listdir(fd):
                        raise ValueError(prefix)
                checked.add(prefix)

    def inspect(name: str, pin: Pin, *, withheld: bool = False) -> None:
        try:
            exact_parents(name)
            with io.parent(root, name) as (fd, leaf):
                info = os.stat(leaf, dir_fd=fd, follow_symlinks=False)
                if (
                    withheld
                    or info.st_nlink != 1
                    or stat.S_IMODE(info.st_mode) != pin.mode
                    or leaf not in os.listdir(fd)
                ):
                    raise ValueError(name)
            data[name] = io.verified(root, name, pin.size, pin.digest)
            result.paths[name] = "verified"
        except FileNotFoundError:
            result.paths[name] = "withheld" if withheld else "missing"
        except (ValueError, OSError):
            result.paths[name] = "changed"

    for name, pin in SEALS.items():
        inspect(name, pin)
    if set(data) != set(SEALS):
        return
    for row in csv.DictReader(data[LIST].decode().splitlines()):
        name = row["path"]
        if name in pins:
            raise ValueError("Duplicate input")
        pins[name] = Pin(int(row["bytes"]), row["sha256"], int(row["mode"], 8))
        inspect(name, pins[name])
    excluded: dict[str, Pin] = {}
    for record in json.loads(data[OMIT]):
        name = record["path"]
        if not record["reason"] or name in pins or name in excluded:
            raise ValueError("Invalid omission")
        excluded[name] = Pin(record["bytes"], record["sha256"], int(record["mode"], 8))
        inspect(name, excluded[name], withheld=True)
    if len(excluded) != 15 or len(pins) != 405:
        raise ValueError("Input roster drift")
    result.groups["inputs"] = list(pins) + list(excluded)
    if TABLE not in data:
        return
    dests: dict[str, str] = {}
    for dest, source, size, digest in list(
        csv.reader(data[TABLE].decode().splitlines(), strict=True)
    )[1:]:
        pin = Pin(int(size), digest, 0o600)
        original = pins.get(source) or excluded[source]
        if (
            dest in dests
            or dest in pins
            or not dest.startswith(("dist/", "runs/r04/"))
            or original.size != pin.size
            or original.digest != pin.digest
        ):
            raise ValueError("Unapproved mapping")
        dests[dest] = source
        if source in excluded:
            excluded[dest] = pin
        else:
            pins[dest] = pin
        inspect(dest, pin, withheld=source in excluded)
    result.groups["mappings"] = list(dests)
    all_pins = pins | excluded
    if (
        len(dests) != 74
        or len(excluded) != 16
        or sum(pins[p].size for p in dests if p in pins) != 60_908_551
    ):
        raise ValueError("Mapping membership drift")
    for key, (listing, prefix, total) in GROUPS.items():
        if listing not in data:
            continue
        roster = []
        for line in data[listing].decode().splitlines():
            digest, relative = line.split("  ", 1)
            name = prefix + relative
            if name not in all_pins or all_pins[name].digest != digest:
                raise ValueError(f"Unexpected {key} entry")
            roster.append(name)
        if len(set(roster)) != total or len(roster) != total:
            raise ValueError(f"Duplicate or missing {key} entry")
        if key == "R05" and set(dests) != {
            p for p in roster if p.startswith(("runs/r04/", "dist/"))
        }:
            raise ValueError("Unexpected destination set")
        result.groups[key] = roster
    for folder in ("reports", "evidence/rc1", "evidence/r04", "dist", "runs/r04"):
        if (root / folder.split("/")[0]).is_symlink():
            result.paths[folder] = "changed"
            continue
        for extra in set(members(root, folder)) - all_pins.keys():
            result.paths[extra] = "changed"
    if not write or any(
        s == "changed" or (s == "missing" and n not in dests)
        for n, s in result.paths.items()
    ):
        return
    # Nothing is published until all sources, pins and existing files pass.
    for dest, source in dests.items():
        if result.paths[dest] == "missing":
            try:
                io.install(root, dest, data[source])
            except OSError:
                result.paths[dest] = "changed"
                raise
            inspect(dest, pins[dest])
            if result.paths[dest] != "verified":
                raise ValueError("Installed evidence changed")
            result.restored += 1
    if result.restored:
        # Recheck the namespace after publishing the last missing target.
        verify(root, result, write=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--restore", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = Result()
    try:
        verify(ROOT, result, write=args.restore)
    except (OSError, ValueError, csv.Error, KeyError) as error:
        result.paths.setdefault(str(error), "changed")
    report = result.report()
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print("P02 evidence | full P01 unavailable")
        for group, names in {"all paths": list(result.paths), **result.groups}.items():
            print(group, " ".join(f"{n} {s}" for s, n in result.counts(names).items()))
        print(f"{result.restored} restored")
        for path, status in result.paths.items():
            if status in {"missing", "changed"}:
                print(status, path, file=sys.stderr)
    return int(bool(report["issues"]))


if __name__ == "__main__":
    sys.exit(main())
