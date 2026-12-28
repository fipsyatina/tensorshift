from dataclasses import replace

import pytest

from tensorshift.evaluation.dataset import generate, validate
from tensorshift.evaluation.metrics import summarize


def test_manifest_and_family_isolation():
    cases = generate()
    assert cases == generate() and len(cases) == 500
    validate(cases)
    left, right = cases[0], cases[101]
    for field in ("case_id", "family", "text"):
        changed = replace(right, **{field: getattr(left, field)})
        with pytest.raises(ValueError):
            validate(cases[:101] + (changed,) + cases[102:])


def test_unknown_bills_and_zero_success():
    row = dict(
        status="succeeded",
        verified=False,
        elapsed_ms=70,
        cost_nusd=3,
        attempts=[{"cost_nusd": 3, "schema_ok": True}],
    )
    no_success = summarize([row])
    assert no_success["cost_per_verified_nusd"] is None
    assert no_success["success_p95_ms"] is None
    unknown = dict(
        row,
        cost_nusd=None,
        verified=True,
        attempts=[{"cost_nusd": None, "schema_ok": True}],
    )
    cohort = summarize([row, unknown])
    assert cohort["known_nusd"] == 3 and cohort["unknown_charges"] == 1
    assert cohort["cost_per_verified_nusd"] is None
    assert summarize([dict(row, verified=None)])["coverage"] == 0


def test_validation_is_sealed(tmp_path, monkeypatch):
    import json
    from pathlib import Path

    from tensorshift.evaluation import bench
    from tensorshift.evaluation.dataset import reference

    def labels(case, *, stage):
        assert case.split == stage and stage != "test"
        return reference(case, stage=stage)

    monkeypatch.setattr(bench, "reference", labels)
    first, second = tmp_path / "first", tmp_path / "second"
    report = bench.run(first, validation=True)
    assert report == bench.run(second, validation=True)
    for path in first.iterdir():
        assert path.read_bytes() == (second / path.name).read_bytes()
    assert not (first / "test.jsonl").exists()
    assert json.loads((first / "manifest.json").read_text()) == json.loads(
        Path("datasets/orders-v1/manifest.json").read_text()
    )
    pairs = [
        json.loads(s) for s in (first / "calibration.jsonl").read_text().splitlines()
    ]
    assert len({r["case_id"] for r in pairs}) == 200
    assert len(bench.observations(pairs)) == 400
    assert all(r["attempts"][0]["backend"] == r["policy"] for r in pairs)
    assert all(
        r["policy"] == ("mock-a", "mock-b", "mock-b", "mock-a")[i % 4]
        for i, r in enumerate(pairs)
    )
    assert {r["stratum"] for r in pairs} == {"single", "multi"}
    assert report["collection_nusd"]["calibration"] == 2_600_000_000
    assert report["results"]["validation"]["fixed"]["all"]["submitted"] == 100
    with pytest.raises(ValueError):
        bench.observations([dict(pairs[0], stage="test")])
    with pytest.raises(ValueError):
        bench.observations([dict(pairs[0], versions={})])
    with pytest.raises(ValueError):
        bench.observations([dict(pairs[0], cost_nusd=0)])
    for key in (
        "expected",
        "text",
        "messages",
        "fault",
        "content",
        "total_cents",
        "order_id",
    ):
        assert f'"{key}"' not in (first / "calibration.jsonl").read_text()
