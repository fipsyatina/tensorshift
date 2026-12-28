"""Reject incomplete or inconsistent offline evidence without invoking the study."""

from collections import Counter
from pathlib import Path
from runpy import run_path

import pytest

AUDIT = run_path(
    str(Path(__file__).resolve().parents[1] / "reports" / "predictive-v2" / "audit.py")
)


@pytest.mark.parametrize("names", [{}, {"../report.json": "unexpected"}])
def test_manifest_requires_exact_log_roster(tmp_path, names):
    with pytest.raises(ValueError, match="Manifest mismatch"):
        AUDIT["verify_manifest"](
            tmp_path, dict(freeze={}, traces=[], hashes=names), {}, []
        )


def test_wrong_run_bound_forecast_id():
    history = [dict(signal=dict(queue=0, headroom_bytes=2**32, spend_nusd=0))] * 80
    f = dict(forecast_id="wrong-id")
    streams = dict(
        issued=iter([dict(run="one", prediction=f)]),
        outcomes=iter([dict(run="one", forecast_id="wrong-id")]),
    )
    with pytest.raises(ValueError, match="Forecast or feature join"):
        AUDIT["outcomes"]("one", 0, ["trend-v1"], history, streams, [], Counter())
