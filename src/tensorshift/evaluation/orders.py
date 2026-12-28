"""Only the offline verifier receives a reference answer."""

import json
import re


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def parse_order(text: str) -> dict[str, object] | None:
    """Check a complete buffered response without consulting any labels."""
    try:
        row: object = json.loads(text, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return None
    if not isinstance(row, dict) or row.keys() != {
        "order_id",
        "total_cents",
        "currency",
    }:
        return None
    name, cents, code = row["order_id"], row["total_cents"], row["currency"]
    if not isinstance(name, str) or not name.strip():
        return None
    if type(cents) is not int or cents < 0:
        return None
    if not isinstance(code, str) or not re.fullmatch("[A-Z]{3}", code):
        return None
    return row


def verify(text: str, expected: dict[str, object] | None) -> bool | None:
    """Compare all fields after delivery, leaving unlabeled output unscored."""
    if expected is None:
        return None
    return parse_order(text) == expected
