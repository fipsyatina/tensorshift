"""Generate public inputs. Reference labels have no serialized representation."""

import hashlib
import json
import random
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from tensorshift.orders import classify

SEED = 13217
STRATA = ("single", "multi")
SIZES = {"calibration": 100, "validation": 50, "test": 100}
VERSIONS = {
    "dataset": "orders-v1",
    "generator": "orders-gen-v1",
    "parser": "item-v1",
    "prompt": "order-v1",
    "decoder": "greedy-128",
    "validator": "exact-v1",
    "price": "mock-price-v1",
    "mock-a": "mock-a-v1",
    "mock-b": "mock-b-v1",
}
PRODUCTS = ("notebook", "pen", "folder", "pad", "book", "clip", "stapler")


@dataclass(frozen=True, slots=True)
class Case:
    case_id: str
    family: str
    split: str
    stratum: str
    ordinal: int
    text: str


def _text(number: int, stratum: str) -> str:
    rng = random.Random(f"{SEED}/order/{number}")
    currency = rng.choice(("USD", "EUR", "GBP"))
    lines = [f"Order TS-{number}"]
    total = 0
    count = 1 if stratum == "single" else rng.randint(2, 4)
    for name in rng.sample(PRODUCTS, count):
        quantity, price = rng.randint(1, 9), rng.randint(1, 9999)
        lines.append(
            f"ITEM {quantity} {name} {currency} {price // 100}.{price % 100:02d}"
        )
        total += price * quantity
    lines.append(f"Total {currency} {total // 100}.{total % 100:02d}.")
    return "\n".join(lines)


def generate() -> tuple[Case, ...]:
    cases = []
    rng = random.Random(SEED)
    numbers = rng.sample(range(10000, 100000), 500)
    for stratum in STRATA:
        for split, count in SIZES.items():
            for i in range(count):
                n = numbers.pop()
                cases.append(
                    Case(f"c{n}", f"f{n}", split, stratum, i, _text(n, stratum))
                )
    return tuple(cases)


def validate(cases: tuple[Case, ...]) -> None:
    expected = {(s, k): v for s in STRATA for k, v in SIZES.items()}
    if Counter((c.stratum, c.split) for c in cases) != expected:
        raise ValueError("Invalid split sizes")
    if len({c.family for c in cases}) != len(cases) or len(
        {c.case_id for c in cases}
    ) != len(cases):
        raise ValueError("Duplicate case or related variant")
    # Ignore the order identifier so renaming it cannot hide a copied order.
    if len({" ".join(c.text.split()[2:]) for c in cases}) != len(cases):
        raise ValueError("Duplicate canonical input")
    if any(
        not c.case_id or not c.family or classify(c.text) != c.stratum for c in cases
    ):
        raise ValueError("Invalid public case")


def serialize(cases: tuple[Case, ...]) -> str:
    return "".join(json.dumps(asdict(c), sort_keys=True) + "\n" for c in cases)


def manifest(cases: tuple[Case, ...]) -> dict[str, Any]:
    return {
        "versions": VERSIONS,
        "seed": SEED,
        "strata": STRATA,
        "per_stratum": SIZES,
        "sha256": hashlib.sha256(serialize(cases).encode()).hexdigest(),
    }


def export(folder: Path) -> None:
    cases = generate()
    validate(cases)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "inputs.jsonl").write_text(serialize(cases))
    (folder / "manifest.json").write_text(json.dumps(manifest(cases), indent=2) + "\n")


def reference(case: Case, *, stage: str) -> dict[str, object]:
    """Recover the generator's label from unit prices independently of the printed total."""
    if case.split != stage:
        raise ValueError("Reference outside active partition")
    lines = case.text.splitlines()
    cents = 0
    for line in lines[1:-1]:
        _, quantity, _, currency, price = line.split()
        cents += int(quantity) * int(price.replace(".", ""))
    return {"order_id": lines[0].split()[1], "total_cents": cents, "currency": currency}


if __name__ == "__main__":
    export(Path("datasets/orders-v1"))
