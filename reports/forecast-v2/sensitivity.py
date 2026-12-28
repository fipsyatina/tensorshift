"""Descriptive timing check on locked hits only. No refitting or policy replays."""

import gzip
import json
from collections import Counter
from pathlib import Path


def main():
    directory = Path(__file__).parent
    samples = json.loads(gzip.decompress((directory / "samples.json.gz").read_bytes()))
    report = json.loads((directory / "report.json").read_bytes())
    totals = {
        m: Counter(
            dict(
                nonspike_events=0,
                nonspike_hits=0,
                stress_events=0,
                stress_hits=0,
                first_warning_within_30s_of_onset=0,
                stress_within_30s=0,
            )
        )
        for m in report["episodes"]["all"]
    }
    for sample in samples:
        trace = sample["trace"]
        entry = report["traces"][trace["profile"]][trace["repeat"]]
        assert trace["seed"] == entry["seed"]
        predictions = {
            (r["estimator"], r["origin"]): r["predicted_breach_s"]["queue"]
            for r in sample["outcomes"]
            if r["period"] == "primary"
        }
        for model, counts in totals.items():
            outcomes = entry[model]
            hits = dict(outcomes["warnings"])
            assert len(hits) == outcomes["hits"]
            for t in outcomes["onsets_s"]:
                stress = trace["profile"] == "burst" and 720 < t <= 750
                group = "stress" if stress else "nonspike"
                counts[group + "_events"] += 1
                if t not in hits:
                    continue
                counts[group + "_hits"] += 1
                origin = hits[t]
                assert 30 <= t - origin <= 300
                error = abs(t - origin - predictions[model, origin])
                if error <= 30:
                    counts["first_warning_within_30s_of_onset"] += 1
                    counts["stress_within_30s"] += int(stress)
    print(json.dumps(totals, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
