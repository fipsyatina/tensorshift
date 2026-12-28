import json

import pytest

from tensorshift.evaluation import parse_order, verify

EXPECTED: dict[str, object] = {
    "order_id": "TS-101",
    "total_cents": 1250,
    "currency": "USD",
}
VALID = json.dumps(EXPECTED)


def test_shape_and_meaning_are_independent() -> None:
    assert parse_order(f"\n{VALID} ") == EXPECTED
    assert verify(VALID, EXPECTED) is True
    assert verify("unlabeled chat", None) is None
    for field, value in (
        ("order_id", "TS-102"),
        ("currency", "EUR"),
        ("total_cents", 1251),
    ):
        other = EXPECTED | {field: value}
        assert parse_order(json.dumps(other)) == other
        assert verify(json.dumps(other), EXPECTED) is False


@pytest.mark.parametrize(
    "text",
    [
        "",
        "null",
        "[]",
        "false",
        "{}",
        VALID + VALID,
        VALID + " trailer",
        '{"order_id":"evil",' + VALID[1:],
        r'{"\u006frder_id":"TS-101",' + VALID[1:],
        '{"order_id":"A","total_cents":0}',
        "[" * 2000 + "]" * 2000,
    ],
)
def test_one_complete_object(text: str) -> None:
    assert parse_order(text) is None
    assert verify(text, EXPECTED) is False


@pytest.mark.parametrize(
    "change",
    [
        {"order_id": ""},
        {"order_id": " \t\n"},
        {"order_id": 1},
        {"order_id": None},
        {"total_cents": -1},
        {"total_cents": False},
        {"total_cents": True},
        {"total_cents": "1250"},
        {"total_cents": 1250.0},
        {"total_cents": float("nan")},
        {"currency": "UЅD"},
        {"currency": "usd"},
        {"currency": "AB"},
        {"currency": "USD\n"},
        {"currency": None},
        {"extra": "no"},
    ],
)
def test_strict_order_fields(change: dict[str, object]) -> None:
    assert parse_order(json.dumps(EXPECTED | change)) is None


def test_free_order() -> None:
    free = EXPECTED | {"total_cents": 0}
    assert verify(json.dumps(free), free) is True
