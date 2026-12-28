"""R04 matched simulations. Use the same mixture and estimands as R03."""

from collections import Counter
from math import ceil
from random import Random

from tensorshift.evaluation.paired import (
    COUNTS,
    METRICS,
    Index,
    Row,
    _difference,
    _p95,
    _resampled,
    _summarize,
)
from tensorshift.evaluation.paired import PROFILES as PROFILES
from tensorshift.evaluation.predictive import BUDGET, TARGETS

ARMS = (
    "local",
    "api_only",
    "reactive",
    "v1",
    "new_original",
    "trend_selective",
    "v2",
    "disabled",
)
STRATA = ("all", "single", "multi", "private")
SEED = 84041
REPLICATES = 2000
PRICES = {target.target_id: target.quote_nusd for target in TARGETS}
GROUPS = {p: (p,) for p in PROFILES} | {"mix": PROFILES}
CONTRASTS = (
    ("v2", "reactive"),
    ("v2", "v1"),
    ("v2", "disabled"),
    ("v2", "trend_selective"),
    ("v2", "new_original"),
    ("v1", "reactive"),
    ("disabled", "reactive"),
    ("new_original", "v1"),
    ("trend_selective", "v1"),
    ("trend_selective", "disabled"),
)


def _check(row: Row) -> None:
    if any(
        type(row[k]) is not int or row[k] < 0
        for k in (*COUNTS, *PRICES, "switches", "repeat")
    ):
        raise ValueError("Invalid run count")
    n, sent = row["submitted"], row["attempts"]
    if (
        not n
        or sent != n - row["denied"]
        or sent != sum(row[k] for k in PRICES)
        or row["switches"] > max(0, sent - 1)
        or row["unknown_charges"] > sent
        or row["timely_verified"] + row["late"] > sent
        or not 0 <= row["verified_coverage"] <= 1
        or row["energy_j"] is not None
        or row["energy_scope"] is not None
    ):
        raise ValueError("Inconsistent R04 cohort")
    if not row["unknown_charges"] and row["known_nusd"] != sum(
        row[k] * price for k, price in PRICES.items()
    ):
        raise ValueError("Receipts disagree with target mix")
    elapsed, timely = row["elapsed_ms"], row["timely_elapsed_ms"]
    counts: Counter[int] = Counter(elapsed)
    if (
        len(elapsed) != n
        or len(timely) != row["timely_verified"]
        or any(type(t) is not int or t < 0 for t in elapsed)
        or any(type(t) is not int or not 0 < t <= 10_000 for t in timely)
        or counts[0] != row["denied"]
        or row["late"] != sum(t > 10_000 for t in elapsed)
        or Counter[int](timely) - counts
        or _p95(counts) != row["p95_ms"]
    ):
        raise ValueError("Latency and outcome counts disagree")


def _index(rows: list[Row]) -> tuple[Index, list[int]]:
    index: Index = {}
    repeats: set[int] = set()
    for row in rows:
        _check(row)
        key = (row["profile"], row["repeat"], row["policy"], row["stratum"])
        if key in index:
            raise ValueError("Duplicate run")
        index[key] = row
        repeats.add(row["repeat"])
    expected = {
        (p, i, a, s) for p in PROFILES for i in repeats for a in ARMS for s in STRATA
    }
    if not rows or index.keys() != expected or repeats != set(range(len(repeats))):
        raise ValueError("Incomplete paired workload")
    seen = set()
    for p in PROFILES:
        for i in repeats:
            digest = index[p, i, "reactive", "all"]["arrivals_digest"]
            if not digest or digest in seen:
                raise ValueError("Missing or repeated trace")
            seen.add(digest)
            for a in ARMS:
                for s in STRATA:
                    row = index[p, i, a, s]
                    if (
                        row["arrivals_digest"] != digest
                        or row["submitted"] != index[p, i, "reactive", s]["submitted"]
                    ):
                        raise ValueError("Mismatched paired workload")
                total, single, multi, private = (index[p, i, a, s] for s in STRATA)
                # Private jobs overlap single and multi. Never count them a second time.
                if any(
                    total[k] != single[k] + multi[k] or private[k] > total[k]
                    for k in (*COUNTS, *PRICES)
                ):
                    raise ValueError("Inconsistent stratum counts")
                for k in ("elapsed_ms", "timely_elapsed_ms"):
                    counts: Counter[int] = Counter(total[k])
                    if (
                        counts != Counter(single[k] + multi[k])
                        or Counter[int](private[k]) - counts
                    ):
                        raise ValueError("Inconsistent stratum durations")
    return index, sorted(repeats)


def _effects(index: Index, repeats: list[int], totals: Row, replicates: int) -> Row:
    rng = Random(SEED)
    samples: dict[tuple[str, str, str, str], list[float]] = {
        (a, b, p, key): [] for a, b in CONTRASTS for p in GROUPS for key in METRICS
    }
    for _ in range(replicates):
        # A draw includes every arm and every job in the selected queue histories.
        draw = {p: rng.choices(repeats, k=len(repeats)) for p in PROFILES}
        for p, profiles in GROUPS.items():
            ratios = {a: _resampled(index, draw, profiles, a) for a in ARMS}
            for a, b in CONTRASTS:
                for key in METRICS:
                    value = _difference(ratios[a], ratios[b], key)
                    if value is not None:
                        samples[a, b, p, key].append(value)
    effects: Row = {}
    for (a, b, p, key), values in samples.items():
        values.sort()
        effects.setdefault(f"{a}-{b}", {}).setdefault(p, {})[key] = {
            "estimate": _difference(totals[p][a]["all"], totals[p][b]["all"], key),
            "ci95": [
                values[ceil(q * len(values)) - 1] if values else None
                for q in (0.025, 0.975)
            ],
            "undefined": replicates - len(values),
        }
    return effects


def compare(runs: list[Row], *, replicates: int = REPLICATES) -> Row:
    if type(replicates) is not int or replicates <= 0:
        raise ValueError("Positive bootstrap size required")
    index, repeats = _index(runs)
    totals: Row = {}
    for p, profiles in GROUPS.items():
        totals[p] = {}
        for a in ARMS:
            totals[p][a] = {}
            for s in STRATA:
                cohort = _summarize(index, repeats, profiles, a, s)
                for k in PRICES:
                    cohort[k] = sum(
                        index[q, i, a, s][k] for q in profiles for i in repeats
                    )
                totals[p][a][s] = cohort
    effects = _effects(index, repeats, totals, replicates)
    primary = effects["v2-reactive"]
    candidate, reference = (totals["mix"][a]["all"] for a in ("v2", "reactive"))
    upper = primary["mix"]["cost_per_timely_nusd"]["ci95"][1]
    gates = {
        "independent_repeats": len(repeats) >= 12,
        "bootstrap_size": replicates == REPLICATES,
        "complete_evidence": all(
            r["verified_coverage"] == 1 and not r["unknown_charges"] for r in runs
        ),
        "hard_limits": all(
            not (r["cap_violations"] or r["privacy_violations"])
            and r["known_nusd"] <= BUDGET
            and max(r["elapsed_ms"]) <= 5000
            and (r["stratum"] != "private" or r["gpu"] + r["api"] == 0)
            for r in runs
        ),
        "defined": all(
            not metric["undefined"] and metric["estimate"] is not None
            for profile in primary.values()
            for metric in profile.values()
        ),
        "timely_by_stratum": all(
            totals[p]["v2"][s]["timely_rate"] >= 0.90
            for p in PROFILES
            for s in ("single", "multi")
        ),
        "quality_lower_bound": primary["mix"]["timely_rate"]["ci95"][0] >= -0.02,
        "latency": candidate["p95_ms"] <= min(10_000, 1.20 * reference["p95_ms"]),
        "denials": all(primary[p]["denial_rate"]["estimate"] <= 0 for p in GROUPS),
        "cost_upper_bound": upper is not None and upper < 0,
    }
    failed = [k for k, passed in gates.items() if not passed]
    return {
        "seed": SEED,
        "repeats_per_profile": len(repeats),
        "replicates": replicates,
        "mix": "Equal mass per workload profile before division. Counts are raw. Switches per submission. Private is a subgroup.",
        "totals": totals,
        "effects": effects,
        "gates": gates,
        "failed_gates": failed,
        "energy_comparable": False,
        "recommendation": "retain_fixed" if failed else "eligible_for_review",
        "active": "fixed/mock-b",
    }
