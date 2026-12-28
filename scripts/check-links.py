"""Check repository-local Markdown, HTML and SVG links without network access."""

import argparse
import csv
import hashlib
import html
import json
import os
import posixpath
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LEGACY = "docs/legacy-links.csv"
LEGACY_SHA = "b1d887710c79c8db1417e466f195711002d76f4091cdbecffa3505365fb43520"
GENERATED = {
    ".git",
    ".tools",
    ".local",
    "__pycache__",
    "dist",
    "build",
    "runs",
    "private",
}
DOC = {".md", ".markdown", ".html", ".htm", ".svg"}


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.targets: list[str] = []
        self.anchors: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for key, value in attrs:
            if key in {"href", "xlink:href", "src", "poster"}:
                self.targets.append(value or "")
            if value and (key == "id" or (tag == "a" and key == "name")):
                self.anchors.add(value)

    def markdown(self, text: str) -> None:
        # The repository uses ATX headings and inline Markdown links/images.
        # Avoid treating code examples as navigation. Fail closed on new reference syntax.
        fence = ""
        visible = []
        for line in text.splitlines():
            if fence:
                if re.fullmatch(r" {0,3}" + fence + r"+\s*", line):
                    fence = ""
            elif start := re.match(r" {0,3}(`{3,}|~{3,})", line):
                fence = start[1]
            elif heading := re.match(r" {0,3}#{1,6}\s+(.+)", line):
                label = re.sub(r"\[([^]]*)\]\([^)]+\)", r"\1", heading[1])
                slug = re.sub(
                    r"[^\w -]", "", html.unescape(label.strip()).lower()
                ).replace(" ", "-")
                anchor, index = slug, 0
                while anchor in self.anchors:
                    index += 1
                    anchor = f"{slug}-{index}"
                self.anchors.add(anchor)
                visible.append(line)
            else:
                visible.append(line)
        if fence:
            raise ValueError("Unclosed fenced code")
        raw = re.sub(r"(`+)[^`\n]*?\1", "code", "\n".join(visible))
        if re.search(r"(?m)^ {0,3}\[[^\]\n]+\]:", raw):
            raise ValueError("Reference-style links need review. Use inline links.")
        for match in re.finditer(
            r"\]\(\s*(?:<([^>]+)>|((?:[^\s()]|\([^()]*\))*))(?:\s+[\"'][^\"']*[\"'])?\s*\)",
            raw,
        ):
            self.targets.append(html.unescape(match[1] or match[2] or ""))
        self.feed(raw)


def source_paths() -> set[str]:
    """Use directory entry spellings even on a case-insensitive filesystem."""
    paths = {"."}

    def fail(error: OSError) -> None:
        raise error

    for base, directories, files in os.walk(ROOT, onerror=fail):
        directories[:] = [
            d
            for d in directories
            if d not in GENERATED
            and not d.startswith(".venv")
            and not (d.startswith(".") and d.endswith("_cache"))
        ]
        for name in directories + files:
            path = Path(base, name)
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise ValueError(
                    f"Unexpected link or special file: {path.relative_to(ROOT)}"
                )
            paths.add(path.relative_to(ROOT).as_posix())
    return paths


def reviewed() -> Counter[tuple[str, str]]:
    data = (ROOT / LEGACY).read_bytes()
    if hashlib.sha256(data).hexdigest() != LEGACY_SHA:
        raise ValueError("Legacy exception roster changed")
    return Counter(
        {
            (r["document"], r["target"]): int(r["occurrences"])
            for r in csv.DictReader(data.decode().splitlines())
        }
    )


def document(path: Path) -> Links:
    doc = Links()
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".md", ".markdown"}:
        doc.markdown(text)
    else:
        doc.feed(text)
    doc.close()
    return doc


def omission_refs(paths: set[str]) -> dict[str, object]:
    """Count literal names and pins separately from prose and actual links."""
    omissions = json.loads((ROOT / "evidence/omissions.json").read_bytes())
    needles = {
        key: item["path"]
        for item in omissions
        for key in (Path(item["path"]).name, item["sha256"])
    }
    literal = []
    context = []
    for path in sorted(paths):
        file = ROOT / path
        if not file.is_file():
            continue
        try:
            text = file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for key, name in needles.items():
            if key in text:
                literal.append(
                    {
                        "document": path,
                        "asset": name,
                        "form": "hash" if len(key) == 64 else "filename",
                        "occurrences": text.count(key),
                    }
                )
        if file.suffix.lower() in DOC | {".py", ".sh"}:
            for n, line in enumerate(text.splitlines(), 1):
                if re.search(
                    r"reports/operations/ui|\.png\b|source\.tar\.gz|\bscreenshots?\b|\bcaptures\b|dashboard images|source (?:archive|tarball|tar\b)",
                    line,
                    re.IGNORECASE,
                ):
                    context.append({"document": path, "line": n})
    return {
        "literal": literal,
        "context_candidates": context,
        "scope": "UTF-8 checkout files. Context candidates include unrelated terminology. Counted independently of navigation and binary inspection.",
    }


def check(reports: Path | None) -> None:
    paths = source_paths()
    docs = {
        p: document(ROOT / p) for p in sorted(paths) if Path(p).suffix.lower() in DOC
    }
    expected = reviewed()
    absent: Counter[tuple[str, str]] = Counter()
    resolved: Counter[tuple[str, str]] = Counter()
    external = fragments = 0
    for name, doc in docs.items():
        for target in doc.targets:
            url = urlsplit(target)
            if url.scheme in {"http", "https"} and url.netloc:
                external += 1
                continue
            path = unquote(url.path, errors="strict")
            anchor = unquote(url.fragment, errors="strict")
            if (
                not target
                or url.scheme
                or url.netloc
                or path.startswith("/")
                or "\\" in path
            ):
                raise ValueError(f"Unsupported link in {name}: {target!r}")
            dest = (
                posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
                if path
                else name
            )
            if (name, target) in expected and os.path.lexists(ROOT / dest):
                raise ValueError(f"Historical path unexpectedly present: {dest}")
            if dest not in paths or (path.endswith("/") and not (ROOT / dest).is_dir()):
                absent[name, target] += 1
            elif anchor and (dest not in docs or anchor not in docs[dest].anchors):
                raise ValueError(f"Invalid anchor in {name}: {target}")
            else:
                resolved[name, target] += 1
                fragments += bool(anchor)
    if absent != expected:
        raise ValueError(
            f"Unexpected missing: {absent - expected}. Removed exceptions: {expected - absent}"
        )
    if reports:
        if not reports.is_dir() or reports.resolve().is_relative_to(ROOT):
            raise ValueError("Choose an existing report directory outside the checkout")

        def save(key: str, data: object) -> None:
            with NamedTemporaryFile(
                dir=reports, mode="w", encoding="utf-8", delete=False
            ) as out:
                out.write(json.dumps(data, indent=2) + "\n")
            os.replace(out.name, reports / f"links-{key}.json")

        def entries(counts: Counter[tuple[str, str]]) -> list[dict[str, object]]:
            return [
                {"document": p, "target": t, "occurrences": n}
                for (p, t), n in sorted(counts.items())
            ]

        save(
            "current",
            {
                "documents": list(docs),
                "verified": sum(resolved.values()),
                "anchors": fragments,
                "external_not_fetched": external,
                "unexpected_failures": 0,
                "links": entries(resolved),
            },
        )
        save(
            "legacy",
            {
                "unavailable": sum(absent.values()),
                "destinations": len({t for _, t in absent}),
                "reason": "Private historical runs excluded",
                "links": entries(absent),
            },
        )
        save("omissions", omission_refs(paths))
    print(
        f"PASS {len(docs)} documents, {sum(resolved.values())} resolved local links including {fragments} anchors. "
        f"{sum(absent.values())} historical private references unavailable. {external} external links not fetched."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reports", type=Path, help="Existing directory outside the checkout"
    )
    try:
        check(parser.parse_args().reports)
    except (OSError, ValueError) as error:
        raise SystemExit(f"FAIL {error}") from None
