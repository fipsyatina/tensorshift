"""Reject empty, skipped or failing pytest runs, even if pytest exits zero."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def check(report: Path) -> int:
    root = ET.parse(report).getroot()
    cases = root.findall(".//testcase")
    suites = list(root.iter("testsuite"))
    if (
        not cases
        or sum(int(s.attrib["tests"]) for s in suites) != len(cases)
        or any(
            int(s.attrib[k]) for s in suites for k in ("skipped", "errors", "failures")
        )
        or any(
            case.find(k) is not None
            for case in cases
            for k in ("skipped", "error", "failure")
        )
    ):
        raise SystemExit(
            "Expected a complete, nonempty test run without skips or failures"
        )
    return len(cases)


if __name__ == "__main__":
    print(f"{check(Path(sys.argv[1]))} passed, no skips")
