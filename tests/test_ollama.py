from tensorshift.adapters.ollama import MODEL, Ollama
from tensorshift.domain import Request
from tensorshift.services.dispatcher import dispatch


def test_unavailable_model():
    adapter = Ollama(11435)
    result = dispatch(Request("private"), (adapter,), baseline="ollama")
    assert result.status == "no_route" and adapter.calls == 0


def test_local_runtime_metadata(monkeypatch):
    adapter = Ollama(11435, available=True)

    async def local(request, timeout_ms):
        assert timeout_ms <= 5000
        return {
            "model": MODEL,
            "done": True,
            "done_reason": "stop",
            "message": {"content": "{}"},
        }

    monkeypatch.setattr(adapter, "_generate", local)
    result = dispatch(Request("private"), (adapter,), baseline="ollama")
    assert (
        result.status == "schema"
        and result.attempts[0].reply.usage.prompt_tokens is None
    )
    assert result.attempts[0].reply.usage.source == "local_estimate"
    assert result.cost_nusd <= 500_000


def test_observations():
    import json
    from pathlib import Path

    records = json.loads(Path("reports/local-smoke/observations.json").read_text())[
        "observations"
    ]
    assert len(records) == 40
    assert {(r["case"], r["mode"]) for r in records} == {
        (case, mode) for case in range(20) for mode in ("cold", "warm")
    }
    assert all(r["invoice_nusd"] is None and r["energy_j"] is None for r in records)
    for r in records:
        assert (
            r["before"]["observed_at"]
            <= r["before"]["available_at"]
            <= r["after"]["observed_at"]
        )
