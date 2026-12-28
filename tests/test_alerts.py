"""Private journal alert inputs, with transient Prometheus labels only."""

import os
from contextlib import closing
from dataclasses import replace
from uuid import uuid4

import pytest
from prometheus_client.parser import text_string_to_metric_families

from tensorshift.forecasting.estimator import Context, Signal, issue
from tensorshift.forecasting.history import History
from tensorshift.services.workspace import Workspace
from tensorshift.telemetry.journal import history


def metrics(ledger):
    return {
        s.name: s.value
        for family in text_string_to_metric_families(history(ledger).decode())
        for s in family.samples
        if not s.labels
    }


@pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs disposable PostgreSQL"
)
def test_alert_latest_comparable_outcome_only():
    with closing(Workspace.load().ledger()) as ledger:
        initial = metrics(ledger)
        log = History(ledger)
        now = 1767268800
        ctx = Context("mac", "unified", allocation=uuid4().hex, cadence_s=60)
        samples = [
            Signal(t, t, 1, 1 << 30, 10, 10, 100, 100, ctx)
            for t in (now - 120, now - 60, now)
        ]
        future = [
            Signal(t, t, 12, 4 << 30, 10, 10, 100, 100, ctx)
            for t in range(now + 60, now + 301, 60)
        ]
        f = issue(samples, now, ctx)
        assert log.append(f)
        log.mature(f, future, now + 300)
        log.mature(f, future, now + 300)
        alarms = "ts_forecast_memory_false_alarms"
        misses = "ts_forecast_queue_misses"
        firing = metrics(ledger)
        assert firing[alarms] == initial[alarms] + 1
        assert firing[misses] == initial[misses] + 1
        assert f.forecast_id.encode() not in history(ledger)
        log.mature(f, future, now + 301, version=2, intervened=("queue",))
        partial = metrics(ledger)
        assert partial[misses] == initial[misses] and partial[alarms] == firing[alarms]
        missing = [replace(s, headroom_bytes=None) for s in future]
        log.mature(f, missing, now + 302, version=3, intervened=("queue",))
        assert metrics(ledger)[alarms] == initial[alarms]


@pytest.mark.skipif(
    not os.getenv("TS_TEST_DATABASE_URL"), reason="Needs disposable PostgreSQL"
)
def test_active_jobs_are_outside_terminal_failure_rate():
    with closing(Workspace.load().ledger()) as ledger:
        before = metrics(ledger)
        rid = ledger.claim(str(uuid4()), {}).request_id
        for key in ("ts_recent_terminal_jobs", "ts_recent_failures"):
            assert metrics(ledger)[key] == before[key]
        ledger.finish(rid, "no_route")
        after = metrics(ledger)
        for key in ("ts_recent_terminal_jobs", "ts_recent_failures"):
            assert after[key] == before[key] + 1
