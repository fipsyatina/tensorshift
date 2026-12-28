"""Development-only challenges. Do not generate any final family here."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from research.r05.spikes.forecast import forecast
from research.r07 import study
from research.r07.design import CALIBRATION, family
from research.r07.observer import MODELS, PRIMARY, telemetry, window
from research.r07.scoring import alarms, breaches, score, surges, warnings
from research.r07.statistics import inference, measure, ratio, size


def test_ties_and_recovery() -> None:
    jobs = [dict(ms=100, elapsed=100 * i, target="mac") for i in range(1, 10)]
    jobs.append(dict(ms=200, elapsed=900, target="mac"))
    assert breaches(jobs) == [(100, 300)]
    assert surges([{"ms": t} for t in [1] * 11 + [5001] + [5002] * 11]) == [5002]


def test_elapsed_reset_is_not_a_count_of_samples() -> None:
    issued = [
        dict(t=t, q=8, models=dict(m=[8 if t in (90, 110, 135) else 0, None]))
        for t in range(60, 901, 5)
    ]
    out = alarms(issued, "m", 91000, 5)
    assert out["active"] and out["delay"] == 44000 and out["breached"]
    assert out["new"] == [1, 0, 1]


def test_warning_is_not_repaired_and_exact_lead_counts() -> None:
    def issue(t: int, cross: int) -> dict[str, object]:
        return dict(t=t, q=0, models=dict(m=[9, cross]))

    data = [
        issue(65, 180),
        issue(120, 30),
        issue(270, 60),
        issue(450, 45),
        issue(480, 60),
        issue(515, 90),
    ]
    result = warnings(data, "m", [150000, 300000])
    a, b = result["matches"]
    assert not a["accurate"] and a["first"] == 65000
    assert b["first"] == 270000 and b["accurate"]
    assert result["false"] == [450, 515]


@pytest.mark.parametrize("model", MODELS)
def test_missing_component_revisions_and_stale(model: str) -> None:
    raw = telemetry([], 0, 5)
    incomplete = window(raw[:10] + raw[11:], 60, 5)
    assert len(incomplete) == 3
    assert forecast(incomplete, 100, model).reason == "stale"
    missing = replace(raw[10], signal=replace(raw[10].signal, spend_nusd=None))
    features = window([*raw[:10], missing, *raw[11:]], 60, 5)
    assert forecast(features, 60, model).reason == "missing_signal"


def test_empty_attribution_has_no_success_rate() -> None:
    p = score(family((CALIBRATION, 0, 0)))
    p["attributed"] = None
    rates = measure([p], "shock", "5", PRIMARY)["attributed"]
    assert (
        rates["n"] == 0 and rates["conditional"] is None and rates["over_all"] is None
    )
    assert ratio(0, 0) is None


def test_null_effect_or_duplicate_family_cannot_qualify() -> None:
    rows = [score(family((CALIBRATION, i, 0))) for i in (3, 4, 5)]
    for p in rows:
        for side in p["twins"].values():
            side["5"] = side["15"]
    effect = inference(rows, "surprise")["shock"]
    assert not effect["support"] and effect["valid"] == 2400 and effect["point"] == 0
    with pytest.raises(ValueError, match="Duplicate"):
        inference(rows + rows, "surprise")
    with pytest.raises(ValueError, match="Unbalanced"):
        size(rows[:2])


@pytest.mark.parametrize("repeats", [False, 0, 15, 25])
def test_bad_size(repeats: int) -> None:
    with pytest.raises(ValueError, match="sample size"):
        study.holdout(repeats)


def test_failure_marked_without_replacing_output(tmp_path: Path) -> None:
    folder = tmp_path / "candidate"

    def fail(*args: object) -> None:
        folder.mkdir()
        raise RuntimeError("interrupted")

    with (
        patch.object(study, "require_lock", return_value=CALIBRATION),
        patch.object(study, "collect", side_effect=fail),
    ):
        with pytest.raises(RuntimeError):
            study.final(folder, reproduce=False)
        with pytest.raises(FileExistsError):
            study.final(folder, reproduce=False)
    assert "RuntimeError" in (folder / "INVALID.txt").read_text()
