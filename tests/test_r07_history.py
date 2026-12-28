"""Small hand-counted adversarial examples for the archived comparison."""

from pathlib import Path

import pytest

from research.r07 import history
from tensorshift.evaluation.predictive import Row


def test_reject_broken_manifest_before_deserializing(tmp_path: Path) -> None:
    folder = tmp_path / "allocation"
    folder.mkdir()
    (folder / "manifest.json").write_text("not JSON")
    with pytest.raises(ValueError, match="allocation"):
        history.preflight(tmp_path)


def test_tied_admission_and_completion_keep_span_open() -> None:
    jobs = [dict(ms=100, elapsed=2500, target="mac") for _ in range(8)]
    jobs.extend(
        [
            dict(ms=100, elapsed=500, target="mac"),
            dict(ms=600, elapsed=500, target="mac"),
            dict(ms=1100, elapsed=500, target="gpu"),
        ]
    )
    assert history.breaches(jobs) == [(100, 1100)]


def test_right_closed_buckets_count_finishes_before_sample() -> None:
    rows: list[Row] = [
        dict(
            ms=14450,
            elapsed=550,
            target="mac",
            nusd=1000000,
            private=False,
            remaining=7000000,
        ),
        dict(
            ms=15000,
            elapsed=550,
            target="mac",
            nusd=1000000,
            private=True,
            remaining=6000000,
        ),
    ]
    first, second, *_ = history.buckets(rows, 1000)
    assert (
        first.offered,
        first.private,
        first.signal.arrivals,
        first.signal.completions,
    ) == (2, 1, 2, 1)
    assert (first.signal.queue, first.signal.headroom_bytes) == (0, 11 * 2**29)
    assert (second.signal.completions, second.signal.headroom_bytes) == (1, 12 * 2**29)


def test_offer_surge_evicts_before_processing_batch() -> None:
    jobs = [dict(ms=t) for t in [10] * 11 + [5010] + [6000] * 11]
    assert history.surge(jobs, 10) == 6000
    assert history.surge(jobs, 6000) is None


def test_first_unmatched_clusters_and_no_later_repair() -> None:
    rows: list[Row] = [
        dict(origin=t, model="f", reason=None, peak=8, cross=cross)
        for t, cross in [(60, 15), (75, 105), (195, 15), (225, 15), (270, 15)]
    ]
    queue = {r["origin"]: 0 for r in rows}
    timed, n = history.matches({"issued": rows}, queue, [180], "f")
    assert timed == []
    assert n == 2


def test_openings_strict_change_exact_observation_and_exact_lead() -> None:
    rows: list[Row] = [
        dict(change=75000, observable=75000, first=105000),
        dict(change=74999, observable=75000, first=105000),
        dict(change=74999, observable=75001, first=105000),
        dict(change=74999, observable=None, first=105000),
        dict(change=74999, observable=75000, first=None),
    ]
    assert history.openings(rows, 15, "observable", "first", 30000) == dict(
        families=1, ticks=1
    )


def test_persistence_requires_elapsed_time_and_recovery() -> None:
    jobs = [dict(ms=300001, case="S5-1-x-0")]
    rows = history.timeline(
        dict(seed=1, change=300, duration=90),
        dict(shock=dict(jobs=jobs), placebo=dict(jobs=[])),
        [(301000, 301999), (314950, 315950), (345950, 346950)],
        315,
    )
    assert rows["first"] == 301000
    assert rows["sustained"] == 314950
    assert rows["sustained_after_clear"] == 345950
