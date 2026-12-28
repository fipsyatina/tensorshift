import json
import os
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tensorshift.adapters.mock import Mock
from tensorshift.api import create_app
from tensorshift.evaluation.bench import observations
from tensorshift.routing.adaptive import calibrate
from tensorshift.services.workspace import Workspace


@pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs disposable PostgreSQL"
)
def test_shadow_is_passive():
    lines = Path("reports/validation-v1/calibration.jsonl").read_text().splitlines()
    snapshot = calibrate(observations([json.loads(s) for s in lines]))
    inputs = [
        ("Order TS-101\nITEM 2 pad USD 1.00\nTotal USD 2.00.", "mock-a", "single"),
        (
            "Order TS-102\nITEM 1 pad USD 1.00\nITEM 1 pen USD 1.00\nTotal USD 2.00.",
            "mock-b",
            "multi",
        ),
        ("Order TS-103 contains an item. Total USD 2.00.", "mock-b", None),
    ]
    outputs = []
    for proposal in (None, snapshot):
        a, b = Mock("mock-a"), Mock("mock-b")
        config = replace(Workspace.load(), shadow=proposal)
        with TestClient(create_app(config, (a, b))) as client:
            served = []
            for text, expected, stratum in inputs:
                h = {
                    "Authorization": "Bearer " + config.client,
                    "X-TS-Task": "extract_order",
                    "Idempotency-Key": str(uuid4()),
                }
                response = client.post(
                    "/v1/chat/completions",
                    headers=h,
                    json={
                        "model": "tensorshift/auto",
                        "messages": [
                            {"role": "system", "content": "ITEM 2 pen USD 3.00"},
                            {"role": "user", "content": text},
                        ],
                    },
                )
                assert response.status_code == 200
                detail = client.get(
                    "/v1/requests/" + response.json()["id"], headers=h
                ).json()
                assert detail["snapshot"]["stratum"] == stratum
                shadow = detail["snapshot"]["shadow"]
                if proposal:
                    assert shadow["backend"] == expected
                    assert shadow["screen"]["minimum"] == 100
                    assert shadow["screen"]["threshold"] == 0.9
                    assert shadow["screen"]["scores"][0]["matched"] == 100
                else:
                    assert shadow is None
                assert (
                    len(detail["attempts"]) == 1
                    and detail["attempts"][0]["backend"] == "mock-b"
                )
                served.append((response.json()["choices"], detail["cost_nusd"]))
            assert (a.calls, b.calls) == (0, len(inputs))
            outputs.append(served)
    assert outputs[0] == outputs[1]


def test_stale_price_disables_proposal():
    from tensorshift.domain import Candidate
    from tensorshift.routing.adaptive import read_snapshot
    from tensorshift.routing.shadow import propose

    table = read_snapshot(Path("reports/adaptive-v1/snapshot.json"))
    result = propose(
        table,
        (
            Candidate("mock-a", "mock-a-v1", 16_000_000),
            Candidate("mock-b", "mock-b-v1", 10_000_000),
        ),
        stratum="single",
        task="extract_order",
        privacy="local_only",
        units=72,
        allowance=128,
        cap=20_000_000,
        remaining_ms=10_000,
    )
    assert result["backend"] is None
