from tensorshift.adapters.mock import Mock
from tensorshift.domain import Request
from tensorshift.evaluation.demo import demo
from tensorshift.services.dispatcher import dispatch


def test_demo():
    rows = demo()
    assert rows == demo() and len(rows) == 10
    assert rows[1]["schema"] and rows[1]["verified"] is False
    assert rows[2]["schema"] is False
    assert rows[4]["synthetic_nusd"] == 0 and rows[5]["synthetic_nusd"] is None
    a, b = Mock("mock-a"), Mock("mock-b")
    result = dispatch(Request("Hello", task="chat"), (a, b))
    assert result.verified is None and result.content and b.calls == 1 and not a.calls


def test_duplicate_identity_cannot_bypass_locality():
    from dataclasses import replace

    import pytest

    class Remote(Mock):
        def capabilities(self):
            return replace(super().capabilities(), external=True)

    remote = Remote("mock-b")
    with pytest.raises(ValueError):
        dispatch(Request("private", task="chat"), (remote, Mock("mock-b")))
    assert remote.calls == 0
    with pytest.raises(ValueError):
        Mock("mock-b", "invalid_typo")
