"""Accounting arithmetic fixture from docs/routing.md, unrelated to orders-v1."""

import pytest

from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.evaluation import verify
from tensorshift.services.dispatcher import dispatch


@pytest.mark.parametrize(
    ("baseline", "a_calls", "b_calls", "total_nusd"),
    [
        ("mock-a", 100, 4, 340_000_000),
        ("mock-b", 1, 100, 1_003_000_000),
    ],
)
def test_fallback_accounting(
    baseline: str, a_calls: int, b_calls: int, total_nusd: int
) -> None:
    calls_a = calls_b = spent = successes = 0
    failed: list[int] = []
    for case in range(100):
        key = f"ARITH-{case}"
        text = f"Order {key} contains one notebook. Total USD 12.50."
        # Four bad outputs on A, one on B, with one double failure.
        a = Mock("mock-a", "invalid" if case < 4 else "valid")
        b = Mock("mock-b", "extra" if case == 0 else "valid")
        result = dispatch(Request(text), (a, b), baseline=baseline, fallback=True)
        assert result.attempts[0].candidate.backend == baseline
        assert len(result.attempts) == a.calls + b.calls
        assert max(a.calls, b.calls) == 1
        assert result.cost_nusd == a.calls * 3_000_000 + b.calls * 10_000_000
        calls_a += a.calls
        calls_b += b.calls
        spent += result.cost_nusd
        if result.content is None:
            assert len(result.attempts) == 2
            assert all(t.schema_ok is False for t in result.attempts)
            failed.append(case)
        else:
            expected = {"order_id": key, "total_cents": 1250, "currency": "USD"}
            assert verify(result.content, expected) is True
            successes += 1
    assert (calls_a, calls_b, spent) == (a_calls, b_calls, total_nusd)
    assert failed == [0] and successes == 99
