from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.evaluation import verify
from tensorshift.services.dispatcher import dispatch


def demo() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for i, fault in enumerate(
        (
            "valid",
            "wrong_total",
            "invalid",
            "extra",
            "pre_dispatch",
            "delay",
            "valid",
            "valid",
            "valid",
            "valid",
        )
    ):
        backend = "mock-b" if i % 2 == 0 else "mock-a"
        key = f"TS-{101 + i}"
        text = f"Order {key} contains one notebook. Total USD {12 + i}.50."
        result = dispatch(
            Request(text, request_id=f"temporary-{i + 1:02}"),
            (Mock(backend, fault),),
            baseline=backend,
        )
        expected = {"order_id": key, "currency": "USD", "total_cents": 1250 + 100 * i}
        rows.append(
            {
                "id": result.request_id,
                "order": key,
                "backend": backend,
                "reason": result.decisions[0].reason,
                "status": result.status,
                "schema": result.attempts[0].schema_ok,
                "verified": verify(result.content, expected)
                if result.content
                else None,
                "elapsed_ms": result.elapsed_ms,
                "synthetic_nusd": result.cost_nusd,
            }
        )
    return rows
