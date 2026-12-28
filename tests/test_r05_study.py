"""Small independent fixtures for event matching, archived evidence and the phase boundary."""

from collections import Counter
from types import SimpleNamespace

import pytest

from research.r05 import diagnosis, study


def test_per_profile_mass_and_denied_jobs():
    counts = {
        "steady": Counter(offers=1, wins=0, nusd=0),
        "burst": Counter(offers=2, wins=2, nusd=4),
        "overload": Counter(offers=10, wins=5, nusd=10),
    }
    hist = dict(
        steady=Counter({0: 1}), burst=Counter({10: 2}), overload=Counter({20: 9, 50: 1})
    )
    mix = diagnosis.weighted(counts, hist)
    assert (mix["timely"], mix["cost_per_success"], mix["p95_ms"]) == (0.5, 2, 20)
    hist["steady"].clear()
    with pytest.raises(ValueError, match="denominator"):
        diagnosis.weighted(counts, hist)


def test_same_time_no_double_use():
    slot = dict(target="gpu", stratum="single", private=False, baseline="gpu")
    multi = dict(target="mac", stratum="multi", private=False, baseline="mac")
    f = diagnosis.funnel([slot, slot, multi, dict(multi, private=True)])
    assert f["feasible"] == f["no_partner"] == 1
    assert f["executed"] == 0


def test_first_warning_and_current_detection_do_not_merge():
    queue = {t: 8 if t in (150, 165, 240) else 0 for t in range(15, 901, 15)}
    issues = dict.fromkeys(diagnosis.PRIMARY)
    issues.update({60: 15, 75: 75, 150: 15, 585: 15, 600: 15})
    r = diagnosis.match(queue, issues)
    a, b = r["episodes"]
    assert a["first_s"] == 60 and a["signed_error_s"] == -75 and a["reaction_s"] == 0
    assert b["first_s"] is None and r["clusters"] == 1
    issues.pop(75)
    with pytest.raises(ValueError, match="origins"):
        diagnosis.match(queue, issues)


def test_drift_in_archived_inputs(monkeypatch):
    monkeypatch.setattr(study.old, "snapshot", lambda: b"corrupt")
    with pytest.raises(ValueError, match="dependency"):
        study.check_r04()


@pytest.fixture
def miniature(tmp_path, monkeypatch):
    base = tmp_path / "archive"
    folder = base / "allocation"
    folder.mkdir(parents=True)
    (folder / "protocol.md").write_text("v1")
    monkeypatch.setattr(study, "REPORTS", base)
    module = SimpleNamespace(
        config=lambda: {"test": True}, validate=lambda _: {"wait": 1}
    )
    monkeypatch.setattr(study, "import_module", lambda _: module)
    selection = tmp_path / "validation"
    study.validate("allocation", selection)
    for path in selection.iterdir():
        path.rename(folder / path.name)
    module.validate = lambda _: pytest.fail("Re-selected on test data")
    module.final = lambda *_: pytest.fail("Holdout opened")
    return folder, module


@pytest.mark.parametrize(
    "filename",
    [
        "protocol.md",
        "config.json",
        "selection.json",
        "source.zip",
        "development/extra.json",
        "freeze.json",
    ],
)
def test_locked_before_final(miniature, tmp_path, filename):
    folder, _ = miniature
    (folder / filename).write_bytes(b"drift")
    with pytest.raises(ValueError, match="drift"):
        study.final("allocation", tmp_path / "test", reproduce=False)
    assert not (tmp_path / "test").exists()


def test_exclusive_run_and_manifest(miniature, tmp_path):
    folder, module = miniature

    def execute(output, choice):
        assert choice == {"wait": 1}
        (output / "events").write_text("first")
        (output / "report.md").write_text("report")
        return {
            "export": dict(
                baseline="demo",
                effect=0.0,
                lower=None,
                upper=None,
                unit="percentage_points",
                decision="INCONCLUSIVE",
                limitations="fixture",
            )
        }

    module.final = execute
    module.audit = lambda output: {"checked": True}
    first = tmp_path / "first"
    study.final("allocation", first, reproduce=False)
    with pytest.raises(FileExistsError):
        study.final("allocation", first, reproduce=False)
    for path in first.iterdir():
        if path.name != "freeze.json":
            study.put(folder / path.name, path.read_bytes())
    second = tmp_path / "second"
    study.final("allocation", second, reproduce=True)
    assert study.hashes(first) == study.hashes(second)
    (second / "unexpected").touch()
    with pytest.raises(ValueError, match="membership"):
        study.verify("allocation", second, reproduce=True)
    (first / "events").write_text("changed")
    with pytest.raises(ValueError, match="digest"):
        study.verify("allocation", first, reproduce=True)


def test_interrupted_evaluation_retained(miniature, tmp_path):
    _, module = miniature

    def fail(output, choice):
        (output / "started").touch()
        raise RuntimeError("internal detail")

    module.final = fail
    output = tmp_path / "failed"
    with pytest.raises(RuntimeError):
        study.final("allocation", output, reproduce=False)
    assert (output / "started").exists()
    assert "internal detail" not in (output / "INVALID.txt").read_text()
    assert not (output / "manifest.json").exists()


def test_missing_effect_can_only_describe_inconclusive(tmp_path):
    study.put(tmp_path / "manifest.json", b"{}")
    summary = dict(
        baseline="demo",
        effect=None,
        lower=None,
        upper=None,
        unit="percentage_points",
        decision="INCONCLUSIVE",
        limitations="no events",
    )
    path = tmp_path / "summary.json"
    path.write_bytes(study.encode({"export": summary}))
    assert b'"effect": null' in study.export("spikes", tmp_path)
    for value in ("SUPPORTED", "NOT_SUPPORTED"):
        path.write_bytes(study.encode({"export": dict(summary, decision=value)}))
        with pytest.raises(ValueError, match="Invalid study export"):
            study.export("spikes", tmp_path)
