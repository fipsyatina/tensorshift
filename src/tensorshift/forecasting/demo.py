"""A synthetic, clock-controlled example in an explicitly disposable workspace."""

from uuid import uuid4

from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.evaluation import verify
from tensorshift.forecasting.estimator import Context, Signal, issue
from tensorshift.forecasting.history import History, Resource
from tensorshift.services.dispatcher import dispatch
from tensorshift.storage import Ledger


def demonstration(ledger: Ledger, scenario: str = "matched") -> str:
    if scenario not in ("matched", "diverted", "false_alarm", "missed"):
        raise ValueError
    ctx = Context("mac", "unified", allocation=scenario, cadence_s=60)
    noon = 1_767_268_800
    past_peak = 1 if scenario == "missed" else 8
    past_memory = 3 << 30 if scenario == "missed" else 3 << 29
    past = [
        Signal(t, t, past_peak, past_memory, 10, 10, 2_400_000, 850, ctx)
        for t in range(noon - 120, noon + 1, 60)
    ]
    forecast = issue(past, noon, ctx)
    book = History(ledger)
    book.append(forecast)
    claim = ledger.claim(
        str(uuid4()),
        {"synthetic_fixture": scenario},
        snapshot={"stratum": "single", "experiment": "clock-v1"},
    )
    request = Request(
        "Order TS-101 contains one notebook. Total USD 12.50.",
        request_id=claim.request_id,
    )
    result = dispatch(request, (Mock("mock-b"),), ledger=ledger)
    if not result.content:
        raise RuntimeError("Fixture delivery failed")
    aid = result.attempts[0].attempt_id
    book.link(
        forecast,
        result.request_id,
        aid,
        "mock-b",
        "mock-a" if forecast.queue_breach_s else "mock-b",
        "passive_fixture",
        Resource(
            "controlled-clock-v1", "emulated_apple", "host", 0, past_peak, past_memory
        ),
    )
    passed = verify(
        result.content, {"order_id": "TS-101", "currency": "USD", "total_cents": 1250}
    )
    ledger.verify(
        result.request_id, aid, "orders-v1", "exact-v1", "pass" if passed else "fail"
    )
    quiet = scenario in ("false_alarm", "diverted")
    actual = [
        Signal(
            t,
            t,
            1 if quiet else 10,
            3 << 30 if quiet else 1 << 30,
            10,
            10,
            3_000_000,
            850,
            ctx,
        )
        for t in range(noon + 60, noon + 301, 60)
    ]
    changed = ("queue", "memory", "spend", "latency") if scenario == "diverted" else ()
    book.mature(forecast, actual, noon + 300, intervened=changed)
    return claim.request_id
