"""Publish only the locked R03 aggregates into a private PostgreSQL study projection."""

import json
import os
from pathlib import Path

import psycopg

from tensorshift.evaluation.paired import compare


def load():
    src = Path(__file__).resolve().parents[1] / "reports/predictive-v1"
    result = compare(json.loads((src / "runs.json").read_bytes()))
    if result != json.loads((src / "report.json").read_bytes())["comparison"]:
        raise ValueError("Frozen experiment mismatch")
    with psycopg.connect(os.environ["TS_MIGRATION_URL"]) as db:
        if db.execute("SELECT current_user").fetchone()[0] != "ts_owner":
            raise ValueError("Expected workspace migration role")
        for profile, policies in result["totals"].items():
            if profile == "mix":
                continue
            bounds = result["paired_differences"][profile]["cost_per_timely_nusd"][
                "ci95"
            ]
            for policy, groups in policies.items():
                for stratum, r in groups.items():
                    limits = (
                        bounds
                        if policy == "predictive" and stratum == "all"
                        else [None, None]
                    )
                    db.execute(
                        """INSERT INTO study_totals VALUES ('predictive-v1',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                        ON CONFLICT DO NOTHING""",
                        (
                            profile,
                            policy,
                            stratum,
                            r["submitted"],
                            r["attempts"],
                            r["timely_verified"],
                            r["denied"],
                            r["submitted"] - r["timely_verified"],
                            r["p95_ms"],
                            r["known_nusd"],
                            r["cost_per_timely_nusd"],
                            r["verified_coverage"],
                            r["energy_coverage"],
                            r["energy_per_timely_j"],
                            r["energy_scope"],
                            *limits,
                        ),
                    )
        print(
            "Verified R03 cohort rows",
            db.execute("SELECT count(*) FROM ops_study").fetchone()[0],
        )


if __name__ == "__main__":
    load()
