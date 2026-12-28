"""Cohort counts retain denials, failed attempts, and missing evidence."""

from math import ceil
from typing import Any

from .dataset import STRATA

type Row = dict[str, Any]


def p95(values: list[int]) -> int | None:
    return sorted(values)[ceil(len(values) * 0.95) - 1] if values else None


def summarize(rows: list[Row]) -> Row:
    calls = [a for row in rows for a in row["attempts"]]
    known = sum(a["cost_nusd"] for a in calls if a["cost_nusd"] is not None)
    unknown = sum(a["cost_nusd"] is None for a in calls)
    verified = [r for r in rows if r["verified"] is True]
    unlabeled = sum(r["verified"] is None and r["status"] == "succeeded" for r in rows)
    return {
        "submitted": len(rows),
        "attempts": len(calls),
        "rejections": sum(not r["attempts"] for r in rows),
        "fallbacks": sum(len(r["attempts"]) == 2 for r in rows),
        "schema_failures": sum(a["schema_ok"] is False for a in calls),
        "semantic_failures": sum(
            r["status"] == "succeeded" and r["verified"] is False for r in rows
        ),
        "failed_jobs": sum(
            r["status"] != "succeeded" or r["verified"] is False for r in rows
        ),
        "verified": len(verified),
        "unverified_deliveries": unlabeled,
        "success_rate": len(verified) / len(rows) if rows else None,
        "coverage": 1 - unlabeled / len(rows) if rows else None,
        "p95_ms": p95([r["elapsed_ms"] for r in rows]),
        "success_p95_ms": p95([r["elapsed_ms"] for r in verified]),
        "known_nusd": known,
        "unknown_charges": unknown,
        "cost_per_verified_nusd": known / len(verified)
        if verified and not unknown
        else None,
    }


def cohorts(rows: list[Row]) -> Row:
    return {
        policy: {
            group: summarize(
                [
                    r
                    for r in rows
                    if r["policy"] == policy
                    and (group == "all" or r["stratum"] == group)
                ]
            )
            for group in ("all", *STRATA)
        }
        for policy in sorted({r["policy"] for r in rows})
    }
