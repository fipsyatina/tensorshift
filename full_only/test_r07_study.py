"""Development-only challenges. Do not generate any final family here."""

from pathlib import Path

import pytest

from research.r05.study import encode
from research.r07 import study
from research.r07.design import config, roster
from tensorshift.evaluation.predictive import encode as compact


def test_archive_drift_and_fresh_only(tmp_path: Path) -> None:
    with pytest.raises(FileExistsError):
        study.validate(tmp_path)
    (tmp_path / "source.zip").write_bytes(study.archive())
    (tmp_path / "config.json").write_bytes(encode(config()))
    (tmp_path / "selection.json").write_bytes(encode(dict(repeats=16)))
    (tmp_path / "development").mkdir()
    (tmp_path / "roster.json").write_bytes(compact(roster(study.holdout(16))))
    (tmp_path / "freeze.json").write_bytes(encode(study.locked(tmp_path)))
    assert study.require_lock(tmp_path).repeats == 16
    (tmp_path / "development" / "extra").write_text("drift")
    with pytest.raises(ValueError, match="Freeze"):
        study.require_lock(tmp_path)
    (tmp_path / "source.zip").write_bytes(b"drift")
    with pytest.raises(ValueError, match="Source"):
        study.require_lock(tmp_path)
