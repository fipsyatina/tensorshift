"""Verify the offline comparison's inputs, accounting and generated file."""

import gzip
import json
import shutil
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pytest

from routing_lab import build
from tensorshift.evaluation.paired import Row


@pytest.fixture(scope="module")
def archived() -> tuple[list[Row], Row]:
    runs, report = build.read_sources(build.ROOT)
    return json.loads(gzip.decompress(runs)), json.loads(report)["comparison"]


def test_lab_matches_archive(archived: tuple[list[Row], Row]) -> None:
    rows, comparison = archived
    data = build.render()
    assert data == build.DATA.read_bytes()
    study = json.loads(data.removeprefix(b"const STUDY = ").removesuffix(b";\n"))
    assert (
        study["source_sha256"] == sha256(build.read_sources(build.ROOT)[0]).hexdigest()
    )

    # Check every bin against original observations, including the denied jobs
    # that the API-only control never sent. Private is a subgroup, not additive.
    expected: dict[tuple[str, str, str], Counter[int]] = {}
    for row in rows:
        key = row["profile"], row["policy"], row["stratum"]
        expected.setdefault(key, Counter()).update(row["elapsed_ms"])
    assert len(expected) == 3 * 8 * 4
    for (profile, policy, stratum), freq in expected.items():
        cohort = study["profiles"][profile][policy][stratum]
        bins = cohort.pop("elapsed_ms")
        assert bins == [freq[i] for i in range(max(freq) + 1)]
        assert bins[0] == cohort["denied"]
        assert sum(bins) == cohort["submitted"]
        totals = comparison["totals"][profile][policy][stratum]
        assert cohort == {
            k: totals[k]
            for k in (
                "submitted",
                "timely_verified",
                "denied",
                "known_nusd",
                "mac",
                "gpu",
                "api",
            )
        }


def test_lab_rejects_source_drift(tmp_path: Path) -> None:
    files = (
        "evidence/public-inputs.csv",
        "reports/predictive-v2/runs.json.gz",
        "reports/predictive-v2/report.json",
    )
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(build.ROOT / name, path)
    for name in files:
        path = tmp_path / name
        path.write_bytes(b"invalid")
        with pytest.raises(ValueError, match="Unexpected"):
            build.render(tmp_path)
        shutil.copyfile(build.ROOT / name, path)


def test_lab_rejects_incomplete_evidence(archived: tuple[list[Row], Row]) -> None:
    rows, comparison = archived
    for change in ({"unknown_charges": 1}, {"verified_coverage": 0.99}):
        with pytest.raises(ValueError, match="Incomplete R04 charges or verdicts"):
            build.aggregate([rows[0] | change, *rows[1:]], comparison)


def test_lab_rejects_unpaired_trace(archived: tuple[list[Row], Row]) -> None:
    rows, comparison = archived
    bad_row = rows[0] | {"arrivals_digest": "different"}
    with pytest.raises(ValueError, match="Mismatched paired workload"):
        build.aggregate([bad_row, *rows[1:]], comparison)


def test_lab_rejects_report_drift(archived: tuple[list[Row], Row]) -> None:
    rows, comparison = archived
    altered = json.loads(json.dumps(comparison))
    altered["totals"]["mix"]["v2"]["all"]["known_nusd"] += 1
    with pytest.raises(ValueError, match="R04 report mismatch: mix/v2/all"):
        build.aggregate(rows, altered)


def test_lab_check_detects_stale_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "data.js"
    path.write_bytes(b"stale")
    monkeypatch.setattr(build, "DATA", path)
    monkeypatch.setattr(build, "render", lambda: b"current")
    monkeypatch.setattr(sys, "argv", ["build", "--check"])
    with pytest.raises(SystemExit) as exc:
        build.main()
    assert exc.value.code == 1
    assert path.read_bytes() == b"stale"
    old = tmp_path / "previous.js"
    old.hardlink_to(path)
    monkeypatch.setattr(sys, "argv", ["build"])
    build.main()
    assert path.read_bytes() == b"current"
    assert old.read_bytes() == b"stale"


def test_portable_lab_contains_only_bundled_scripts() -> None:
    from base64 import b64encode

    from routing_lab.__main__ import standalone

    page = standalone()
    assert page.count(b"<script>") == 3
    assert b"src=" not in page and b"href=" not in page
    assert b"default-src 'none'" in page and b"script-src 'self'" not in page
    assert b"<style>" + (build.HERE / "lab.css").read_bytes() + b"</style>" in page
    for name in ("data.js", "metrics.js", "view.js"):
        code = (build.HERE / name).read_bytes()
        assert b"<script>" + code + b"</script>" in page
        assert b"'sha256-" + b64encode(sha256(code).digest()) + b"'" in page
