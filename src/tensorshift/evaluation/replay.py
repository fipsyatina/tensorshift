"""Offline selection replay. Never infer a fallback latency from a direct call."""

import json
from dataclasses import asdict
from pathlib import Path

from tensorshift.domain import Candidate
from tensorshift.routing.adaptive import Snapshot, rank, read_snapshot
from tensorshift.routing.filters import choose

from .dataset import VERSIONS
from .metrics import Row


def _check(row: Row, snapshot: Snapshot | None) -> int:
    if row["version"] != "event-v1" or row["versions"] != VERSIONS:
        raise ValueError("Unsupported event revisions")
    pre = dict(row["before"])
    candidates = tuple(Candidate(**c) for c in pre.pop("candidates"))
    fallback = pre.pop("fallback")
    pre["ranked"] = tuple(pre["ranked"])
    if pre["policy"] == "adaptive":
        if snapshot is None or row["snapshot_id"] != snapshot.snapshot_id:
            raise ValueError("Missing or stale calibration")
        proposed = rank(snapshot, row["stratum"])
        if (proposed.ranked, proposed.fallback) != (pre["ranked"], fallback):
            raise ValueError("Changed adaptive inputs")
    previous: list[str] = []
    calls = row["attempts"]
    decisions = row["decisions"]
    if not 1 <= len(decisions) <= 2 or len(calls) > len(decisions):
        raise ValueError("Invalid attempt history")
    for ordinal, expected in enumerate(decisions):
        if ordinal:
            prior = calls[ordinal - 1]
            if (
                not fallback
                or prior["reason"] not in {"schema", "pre_dispatch"}
                or prior["cost_nusd"] is None
            ):
                raise ValueError("Illegal fallback")
            pre["budget"] -= prior["cost_nusd"]
            pre["remaining_ms"] -= prior["elapsed_ms"]
            previous.append(prior["backend"])
        decision = choose(candidates, attempted=tuple(previous), **pre)
        if json.dumps(asdict(decision), sort_keys=True) != json.dumps(
            expected, sort_keys=True
        ):
            raise ValueError("Selection could not be reproduced")
        backend = calls[ordinal]["backend"] if ordinal < len(calls) else None
        if decision.backend != backend:
            raise ValueError("Decision and adapter differ")
    return len(decisions)


def replay_rows(rows: list[Row], snapshot: Snapshot | None = None) -> Row:
    count = sum(_check(row, snapshot) for row in rows)
    first_calls = {
        (r["case_id"], r["attempts"][0]["backend"]): r["attempts"][0]
        for r in rows
        if r["attempts"]
    }
    estimates = 0
    unknown = 0
    for row in rows:
        served = row["decisions"][0]["backend"]
        for candidate in row["before"]["candidates"]:
            other = candidate["backend"]
            if other == served:
                continue
            if (row["case_id"], other) in first_calls:
                estimates += 1
            else:
                unknown += 1
    return {
        "jobs": len(rows),
        "decisions_reproduced": count,
        "alternative_direct_estimates": estimates,
        "unknown_alternatives": unknown,
        "direct_coverage": estimates / (estimates + unknown)
        if estimates + unknown
        else None,
        "alternative_kind": "counterfactual estimates from direct observations only",
        "unobserved_second_call_latency_ms": None,
    }


def replay(path: Path) -> Row:
    report = json.loads((path / "report.json").read_text())
    stage = "test" if "test" in report["results"] else "validation"
    rows = [
        json.loads(line)
        for line in (path / (stage + ".jsonl")).read_text().splitlines()
    ]
    snapshot = (
        read_snapshot(path / "snapshot.json")
        if "adaptive" in report["results"][stage]
        else None
    )
    return {"stage": stage, **replay_rows(rows, snapshot)}
