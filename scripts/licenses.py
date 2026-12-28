"""Write a short inventory from installed distribution metadata, without paths."""

import csv
from importlib.metadata import distributions
from pathlib import Path

with Path("reports/release/licenses.csv").open("w", newline="") as out:
    table = csv.writer(out, lineterminator="\n")
    table.writerow(["distribution", "version", "declared_license_or_classifier"])
    for dist in sorted(distributions(), key=lambda d: d.name.lower()):
        m = dist.metadata
        label = (
            m.get("License-Expression")
            or next(
                (
                    x.split(" :: ")[-1]
                    for x in m.get_all("Classifier", [])
                    if x.startswith("License ::")
                ),
                None,
            )
            or (m.get("License") or "Undecided").splitlines()[0][:80]
        )
        table.writerow([dist.name, dist.version, label])
