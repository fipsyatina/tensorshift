"""ITEM grammar v1. Classification uses only the final user message."""

import re

PARSER_VERSION = "item-v1"
ITEM = re.compile(r"ITEM [1-9][0-9]{0,2} [a-z]+ ([A-Z]{3}) [0-9]{1,5}\.[0-9]{2}")
TOTAL = re.compile(r"Total ([A-Z]{3}) [0-9]{1,12}\.[0-9]{2}\.")


def classify(text: str) -> str | None:
    lines = text.removesuffix("\n").split("\n")
    if len(lines) < 3 or not re.fullmatch("Order TS-[0-9]{3,9}", lines[0]):
        return None
    total = TOTAL.fullmatch(lines[-1])
    if not total:
        return None
    for line in lines[1:-1]:
        item = ITEM.fullmatch(line)
        if not item or item[1] != total[1]:
            return None
    return "single" if len(lines) == 3 else "multi"
