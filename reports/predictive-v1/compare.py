"""Recompute the paired study directly from sanitized complete run summaries."""

import json
import sys
from pathlib import Path

from tensorshift.evaluation.paired import compare


def main(directory: Path) -> None:
    runs = json.loads((directory / "runs.json").read_text())
    actual = compare(runs)
    expected = json.loads((directory / "report.json").read_text())["comparison"]
    if actual != expected:
        raise SystemExit("Paired results differ from the frozen report")
    print(
        json.dumps(
            {key: value for key, value in actual.items() if key != "totals"}, indent=2
        )
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent)
