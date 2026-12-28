"""Paired inference over recorded observations only. No router or adapter imports."""

from math import ceil
from random import Random

from .dataset import SEED, STRATA
from .metrics import Row, cohorts

REPLICATES = 2000
POLICIES = ("fixed", "cheapest", "adaptive")


def _paired(rows: list[Row]) -> dict[str, list[dict[str, Row]]]:
    index: dict[str, dict[str, Row]] = {}
    groups: dict[str, list[dict[str, Row]]] = {name: [] for name in STRATA}
    for row in rows:
        case = index.setdefault(row["case_id"], {})
        if row["policy"] in case:
            raise ValueError("Duplicate policy result")
        case[row["policy"]] = row
    for case in index.values():
        if (
            set(case) != set(POLICIES)
            or len({r["stratum"] for r in case.values()}) != 1
        ):
            raise ValueError("Unmatched cases")
        groups[case["fixed"]["stratum"]].append(case)
    if any(not pool for pool in groups.values()):
        raise ValueError("Missing stratum")
    return groups


def _integrity(row: Row) -> bool:
    attempts = row["attempts"]
    pre = row["before"]
    allowed = {
        c["backend"]: c["price_nusd"]
        for c in pre["candidates"]
        if c["ready"] and c["permitted"] and not c["external"]
    }
    if any(
        a["cost_nusd"] is None
        or a["source"] != "synthetic"
        or a["cost_nusd"] != allowed.get(a["backend"])
        for a in attempts
    ):
        return False
    return (
        len(set(a["backend"] for a in attempts)) == len(attempts) <= 2
        and sum(a["cost_nusd"] for a in attempts)
        == row["cost_nusd"]
        <= pre["budget"]
        <= 20_000_000
        and pre["privacy"] == "local_only"
        and (row["status"] != "succeeded" or row["verified"] is not None)
    )


def _deltas(
    sample: list[dict[str, Row]], baselines: list[str]
) -> dict[str, float | None]:
    rates = {}
    costs: dict[str, float | None] = {}
    for p in POLICIES:
        rows = [case[p] for case in sample]
        successes = sum(r["verified"] is True for r in rows)
        rates[p] = successes / len(sample)
        costs[p] = (
            sum(r["cost_nusd"] for r in rows) / successes
            if successes and all(r["cost_nusd"] is not None for r in rows)
            else None
        )
    result: dict[str, float | None] = {
        "success_minus_fixed": round(rates["adaptive"] - rates["fixed"], 12)
    }
    adaptive = costs["adaptive"]
    for p in baselines:
        cost = costs[p]
        result[f"nusd_minus_{p}"] = (
            adaptive - cost if adaptive is not None and cost is not None else None
        )
    options = [costs[p] for p in baselines]
    measured = [c for c in options if c is not None]
    result["nusd_minus_cheaper_eligible"] = (
        adaptive - min(measured)
        if adaptive is not None and measured and len(measured) == len(options)
        else None
    )
    return result


def compare(rows: list[Row], *, replicates: int = REPLICATES) -> Row:
    groups = _paired(rows)
    totals = cohorts(rows)
    gates: Row = {}
    for p in POLICIES:
        overall = totals[p]["all"]
        gates[p] = {
            "integrity": all(_integrity(row) for row in rows if row["policy"] == p),
            "quality": all(totals[p][s]["success_rate"] >= 0.90 for s in STRATA),
            "latency": overall["p95_ms"]
            <= min(10000, 1.20 * totals["fixed"]["all"]["p95_ms"]),
            "defined": overall["cost_per_verified_nusd"] is not None,
        }
    baselines = [p for p in ("fixed", "cheapest") if all(gates[p].values())]
    actual = _deltas([c for pool in groups.values() for c in pool], baselines)
    samples: dict[str, list[float]] = {name: [] for name in actual}
    rng = Random(SEED)
    for _ in range(replicates):
        resample = [
            entry
            for pool in groups.values()
            for entry in rng.choices(pool, k=len(pool))
        ]
        for name, value in _deltas(resample, baselines).items():
            if value is not None:
                samples[name].append(value)
    intervals: Row = {}
    for name, values in samples.items():
        values.sort()
        ci = (
            [values[ceil(p * len(values)) - 1] for p in (0.025, 0.975)]
            if values
            else [None, None]
        )
        intervals[name] = {
            "estimate": actual[name],
            "ci95": ci,
            "undefined": replicates - len(values),
        }
    failures = [
        f"adaptive_{key}" for key, passed in gates["adaptive"].items() if not passed
    ]
    if not baselines:
        failures.append("no_qualifying_baseline")
    if any(not g["integrity"] for g in gates.values()):
        failures.append("incomplete_or_invalid_evidence")
    if any(v["undefined"] for v in intervals.values()):
        failures.append("undefined_replicate")
    if intervals["success_minus_fixed"]["ci95"][0] < -0.02:
        failures.append("quality_lower_bound")
    if any(
        v["ci95"][1] is None or v["ci95"][1] >= 0
        for k, v in intervals.items()
        if k.startswith("nusd_")
    ):
        failures.append("cost_upper_bound")
    return {
        "seed": SEED,
        "replicates": replicates,
        "gates": gates,
        "qualifying_baselines": baselines,
        "paired_differences": intervals,
        "failed_gates": failures,
        "recommendation": "retain_fixed" if failures else "eligible_for_review",
        "active": "fixed/mock-b",
    }
