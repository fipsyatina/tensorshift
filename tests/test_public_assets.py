"""Use synthetic payloads so negative cases never need the original captures."""

import gzip
import io
import runpy
import stat
import tarfile
import zipfile
from base64 import b64encode
from hashlib import sha256
from pathlib import Path

import pytest

guard = runpy.run_path("scripts/check-assets.py")
SAMPLE = b"stand-in for a withheld payload"


def package(name: str, data: bytes = SAMPLE) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, data)
    return buf.getvalue()


@pytest.mark.parametrize("nested", [False, True])
def test_digest_after_rename(nested: bool) -> None:
    scan = guard["Scan"](Path.cwd())
    assert len(scan.digests) == 15
    scan.digests.add(sha256(SAMPLE).hexdigest())
    data = (
        gzip.compress(package("other", package("report", SAMPLE))) if nested else SAMPLE
    )
    with pytest.raises(ValueError, match="Withheld digest"):
        scan.inspect("innocent.txt", data)
    if nested:
        with pytest.raises(ValueError, match="Encoded"):
            scan.inspect("inline.txt", b64encode(data))


@pytest.mark.parametrize(
    "data",
    [
        b"prefix\x89PNG\r\n\x1a\n",
        b"data:" + b"image/png;" + b"base64,abc",
        b"iVBOR" + b"w0KGgo=",
        b"\x00\x01",
    ],
    ids=("inline-prefix", "data-uri", "encoded", "opaque"),
)
def test_embedded_or_opaque(data: bytes) -> None:
    with pytest.raises(ValueError):
        guard["Scan"](Path.cwd()).inspect("data.json", package("nested", data))


def test_unsafe_members() -> None:
    scan = guard["Scan"](Path.cwd())
    for name in (
        "../../foo",
        "/absolute",
        "C:\\bad",
        "private/export",
        "reports/ui/panel.PNG",
    ):
        with pytest.raises(ValueError):
            scan.inspect("outer", package(name))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("a", SAMPLE)
        archive.writestr("A", SAMPLE)
    with pytest.raises(ValueError, match="Duplicate"):
        scan.inspect("outer", buf.getvalue())


def test_archive_links() -> None:
    scan = guard["Scan"](Path.cwd())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        entry = zipfile.ZipInfo("mask")
        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
        z.writestr(entry, "file")
    with pytest.raises(ValueError, match="ZIP link"):
        scan.inspect("outer", buf.getvalue())
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as t:
        link = tarfile.TarInfo("alias")
        link.type = tarfile.LNKTYPE
        link.linkname = "file"
        t.addfile(link)
    with pytest.raises(ValueError, match="TAR link"):
        scan.inspect("outer", raw.getvalue())


def test_asset_manifest_is_pinned(tmp_path: Path) -> None:
    manifest = tmp_path / "evidence/omissions.json"
    manifest.parent.mkdir()
    manifest.write_text("[]")
    with pytest.raises(ValueError, match="manifest"):
        guard["Scan"](tmp_path)
    manifest.unlink()
    manifest.symlink_to(Path("evidence/omissions.json").resolve())
    with pytest.raises(ValueError, match="Link"):
        guard["Scan"](tmp_path)
