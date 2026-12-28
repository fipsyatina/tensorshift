import os
from dataclasses import replace
from uuid import uuid4

import pytest

from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.forecasting.estimator import Context, Signal, issue
from tensorshift.forecasting.history import History, Resource
from tensorshift.services.dispatcher import dispatch
from tensorshift.services.workspace import Workspace
from tensorshift.storage import LedgerError


@pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs disposable PostgreSQL"
)
def test_forecast_durability():
    config = Workspace.load()
    ledger = config.ledger()
    ctx = Context("mac", "unified", cadence_s=60)
    now = 1767268800
    before = [
        Signal(t, t, 8, 3 << 29, 10, 10, 2_400_000, 850, ctx)
        for t in range(now - 120, now + 1, 60)
    ]
    after = [
        Signal(t, t, 10, 1 << 30, 10, 10, 3_000_000, 850, ctx)
        for t in range(now + 60, now + 301, 60)
    ]
    f = issue(before, now, ctx)
    try:
        log = History(ledger)
        assert log.append(f) and not log.append(f)
        with pytest.raises(LedgerError):
            log.append(replace(f, peak_queue=100))
        rid = ledger.claim(str(uuid4()), {}).request_id
        served = dispatch(
            Request(
                "Order TS-101 contains one notebook. Total USD 12.50.", request_id=rid
            ),
            (Mock("mock-b"),),
            ledger=ledger,
        )
        aid = served.attempts[0].attempt_id
        resource = Resource("fixture-1", "mock", "host", 0, 8, 3 << 29)
        with pytest.raises(LedgerError):
            log.link(f, rid, aid, "wrong", None, "fixture", resource)
        log.link(f, rid, aid, "mock-b", "mock-a", "fixture", resource)
        assert ledger.explain(rid)["forecasts"][0]["observation"] is None
        with pytest.raises(LedgerError):
            log.mature(f, after, now + 299)
        held = [replace(r, spend_nusd=None) for r in after]
        first = log.mature(f, held, now + 300)
        assert first == log.mature(f, held, now + 300)
        with pytest.raises(LedgerError):
            log.mature(f, after, now + 300)
        final = log.mature(f, after, now + 320, version=2)
        assert final["errors"]["spend"] == 3_000_000
    finally:
        ledger.close()
    ledger = config.ledger()
    try:
        row = ledger.explain(rid)
        entry = row["forecasts"][0]
        assert entry["decision"]["attempt_id"] == aid
        assert (
            entry["forecast"]["peak_queue"] == 8
            and entry["observation"]["version"] == 2
        )
        assert row["cost_nusd"] == 10_000_000
    finally:
        ledger.close()


@pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs disposable PostgreSQL"
)
def test_mature_fixture_via_protected_route():
    from fastapi.testclient import TestClient

    from tensorshift.api import create_app
    from tensorshift.forecasting.demo import demonstration

    cfg = Workspace.load()
    app = create_app(cfg)
    with TestClient(app) as client:
        for scenario in ("matched", "diverted", "false_alarm", "missed"):
            rid = demonstration(app.state.ledger, scenario)
            url = "/v1/requests/" + rid
            assert client.get(url).status_code == 401
            body = client.get(
                url, headers={"Authorization": "Bearer " + cfg.client}
            ).json()
            state = body["forecasts"][0]
            assert state["observation"]["status"] == "mature"
            assert state["observation"]["eligible"]["queue"] == (scenario != "diverted")
            assert body["cost_nusd"] == 10_000_000 and len(body["attempts"]) == 1
