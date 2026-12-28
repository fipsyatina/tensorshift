"""Recompute the evidence packet from sanitized events without any provider calls."""

import json
import sys
from pathlib import Path

from tensorshift.evaluation.bench import observations
from tensorshift.evaluation.comparison import compare
from tensorshift.evaluation.metrics import cohorts, summarize
from tensorshift.evaluation.replay import replay
from tensorshift.routing.adaptive import calibrate, rank


def main(directory: Path) -> None:
    report = json.loads((directory / "report.json").read_text())
    events = {}
    for stage, count in (("calibration", 400), ("validation", 300), ("test", 600)):
        rows = [
            json.loads(s)
            for s in (directory / (stage + ".jsonl")).read_text().splitlines()
        ]
        assert len(rows) == len({r["key"] for r in rows}) == count
        assert cohorts(rows) == report["results"][stage]
        assert summarize(rows)["known_nusd"] == report["collection_nusd"][stage]
        events[stage] = rows
    assert sum(report["collection_nusd"].values()) == report["spent_nusd"]
    assert compare(events["test"]) == report["comparison"]
    print(json.dumps(report["comparison"], indent=2))
    print(json.dumps(replay(directory), indent=2))
    for label, condition in (
        ("A", lambda r: r["policy"] == "adaptive" and r["stratum"] == "single"),
        ("B", lambda r: r["policy"] == "adaptive" and r["stratum"] == "multi"),
        ("Fallback", lambda r: r["policy"] == "cheapest" and len(r["attempts"]) == 2),
    ):
        row = next(r for r in events["test"] if condition(r))
        print(label, row["key"], row["decisions"], row["cost_nusd"], "nUSD")
    # Each adjacent pair represents both endpoints on the same calibration case.
    sparse = rank(calibrate(observations(events["calibration"][:198])), "single")
    assert sparse.ranked == ("mock-b",) and not sparse.fallback
    print("99 pairs", sparse.reason, sparse.ranked, "fallback", sparse.fallback)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent)
