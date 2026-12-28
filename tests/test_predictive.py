import io
import json

import pytest

from tensorshift.evaluation.predictive import (
    CATALOG,
    Arrival,
    digest,
    generate,
    send,
    simulate,
)


def test_paired_arrivals():
    a = generate("burst", 921)
    assert a == generate("burst", 921)
    assert digest(a) != digest(generate("burst", 922))
    assert all(0 < r.at_ms <= 600000 for r in a)
    with pytest.raises(ValueError):
        generate("hidden", 123)


def test_single_verdict_and_forbidden_send():
    case = Arrival("fixture", 1, "multi", "local_only", 101, 0)
    assert send(case, CATALOG["mac"], 550, "test") == (1000000, False)
    with pytest.raises(ValueError):
        send(case, CATALOG["gpu"], 290, "test")


def test_simulated_clock():
    jobs = [
        Arrival(
            str(i),
            50000 + i,
            "multi" if i % 2 else "single",
            "local_only" if i % 4 == 0 else "allowed",
            20,
            94,
        )
        for i in range(60)
    ]
    fitted = {(k, s): (1000, 950) for k in CATALOG for s in ("single", "multi")}
    for arm in ("api_only", "reactive", "predictive", "local"):
        files = {k: io.BytesIO() for k in ("jobs", "signals", "issued", "outcomes")}
        rows, obs = simulate("steady", 0, arm, jobs, fitted, files)
        total = rows[0]
        assert total["submitted"] == 60 and total["attempts"] + total["denied"] == 60
        assert total["cap_violations"] == total["privacy_violations"] == 0
        if arm == "api_only":
            assert total["denied"] >= 15
        if arm == "reactive":
            assert len(obs) == 39 and not any(o["intervened"] for o in obs)
        assert (
            sum(
                json.loads(line)["nusd"]
                for line in files["jobs"].getvalue().splitlines()
            )
            == total["known_nusd"]
        )
