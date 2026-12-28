"""R03 only. Compare complete independent runs without executing any route."""

from collections import Counter
from math import ceil, isfinite, lcm
from random import Random
from typing import Any

POLICIES = ("local", "api_only", "reactive", "predictive")
PROFILES = ("steady", "burst", "overload")
STRATA = ("all", "single", "multi")
SEED = 39441
REPLICATES = 2000
COUNTS = (
    "submitted",
    "attempts",
    "denied",
    "timely_verified",
    "late",
    "known_nusd",
    "unknown_charges",
    "privacy_violations",
    "cap_violations",
)
METRICS = ("cost_per_timely_nusd", "timely_rate", "denial_rate")
type Row = dict[str, Any]
type Index = dict[tuple[str, int, str, str], Row]


def _p95(freq: Counter[int]) -> int | None:
    remaining = (19 * freq.total() + 19) // 20
    for value, n in sorted(freq.items()):
        remaining -= n
        if remaining <= 0:
            return value
    return None


def _index(rows: list[Row]) -> tuple[Index, list[int]]:
    index: Index = {}
    repeats: set[int] = set()
    for r in rows:
        key = (r["profile"], r["repeat"], r["policy"], r["stratum"])
        if key in index or type(r["repeat"]) is not int or r["repeat"] < 0:
            raise ValueError("Invalid run key")
        index[key] = r
        repeats.add(r["repeat"])
        if any(type(r[k]) is not int or r[k] < 0 for k in (*COUNTS, "switches")):
            raise ValueError("Invalid count")
        n = r["submitted"]
        if (
            not n
            or r["timely_verified"] + r["denied"] + r["late"] > n
            or r["unknown_charges"] > r["attempts"]
            or r["attempts"] != n - r["denied"]
            or not 0 <= r["verified_coverage"] <= 1
        ):
            raise ValueError("Inconsistent totals")
        if r["energy_j"] is not None and (
            not isfinite(r["energy_j"]) or r["energy_j"] < 0
        ):
            raise ValueError("Invalid energy")
        if (
            len(r["elapsed_ms"]) != n
            or len(r["timely_elapsed_ms"]) != r["timely_verified"]
            or any(t < 0 or not isfinite(t) for t in r["elapsed_ms"])
            or Counter(r["timely_elapsed_ms"]) - Counter(r["elapsed_ms"])
            or _p95(Counter(r["elapsed_ms"])) != r["p95_ms"]
        ):
            raise ValueError("Missing or inconsistent durations")
    required = {
        (p, i, a, s)
        for p in PROFILES
        for i in repeats
        for a in POLICIES
        for s in STRATA
    }
    if not rows or index.keys() != required:
        raise ValueError("Incomplete paired workload")
    for profile in PROFILES:
        seen = set()
        for i in repeats:
            arms = [[index[profile, i, a, s] for s in STRATA] for a in POLICIES]
            digest = arms[0][0]["arrivals_digest"]
            if (
                not digest
                or digest in seen
                or any(
                    r["arrivals_digest"] != digest
                    or r["submitted"] != arms[0][j]["submitted"]
                    for arm in arms
                    for j, r in enumerate(arm)
                )
            ):
                raise ValueError("Mismatched or reused arrival trace")
            seen.add(digest)
            for total, single, multi in arms:
                if any(total[k] != single[k] + multi[k] for k in COUNTS) or any(
                    Counter(total[k]) != Counter(single[k] + multi[k])
                    for k in ("elapsed_ms", "timely_elapsed_ms")
                ):
                    raise ValueError("Stratum totals do not reconcile")
    return index, sorted(repeats)


def _ratios(jobs: int, success: int, denied: int, cost: int, unknown: int) -> Row:
    return {
        "cost_per_timely_nusd": cost / success if success and not unknown else None,
        "timely_rate": success / jobs,
        "denial_rate": denied / jobs,
    }


def _summarize(
    index: Index, repeats: list[int], profiles: tuple[str, ...], arm: str, stratum: str
) -> Row:
    # Each source profile supplies the same total mixture mass, regardless of load.
    denominators = {
        p: sum(index[p, i, arm, "all"]["submitted"] for i in repeats) for p in profiles
    }
    base = lcm(*denominators.values())
    rows = [
        (index[p, i, arm, stratum], base // denominators[p])
        for p in profiles
        for i in repeats
    ]
    raw = {k: sum(r[k] for r, _ in rows) for k in (*COUNTS, "switches")}

    def weighted(k: str) -> int:
        return sum(r[k] * w for r, w in rows)

    def duration(k: str) -> int | None:
        freq: Counter[int] = Counter()
        for r, w in rows:
            for t in r[k]:
                freq[t] += w
        return _p95(freq)

    n = weighted("submitted")
    passed = weighted("timely_verified")
    covered = [
        (r, w) for r, w in rows if r["energy_j"] is not None and r["energy_scope"]
    ]
    scopes = {r["energy_scope"] for r, _ in covered}
    comparable = len(covered) == len(rows) and len(scopes) == 1
    return {
        **raw,
        **_ratios(
            n,
            passed,
            weighted("denied"),
            weighted("known_nusd"),
            raw["unknown_charges"],
        ),
        "switch_rate": weighted("switches") / n,
        "verified_coverage": sum(
            r["verified_coverage"] * r["submitted"] * w for r, w in rows
        )
        / n,
        "p95_ms": duration("elapsed_ms"),
        "timely_p95_ms": duration("timely_elapsed_ms"),
        "energy_scope": next(iter(scopes)) if comparable else None,
        "energy_coverage": sum(r["submitted"] * w for r, w in covered) / n,
        "energy_per_timely_j": sum(r["energy_j"] * w for r, w in covered) / passed
        if comparable and passed
        else None,
    }


def _resampled(
    index: Index, draw: dict[str, list[int]], profiles: tuple[str, ...], policy: str
) -> Row:
    groups = [[index[p, i, policy, "all"] for i in draw[p]] for p in profiles]
    denominators = [sum(r["submitted"] for r in rows) for rows in groups]
    base = lcm(*denominators)

    def total(key: str) -> int:
        return sum(
            sum(r[key] for r in rows) * (base // n)
            for rows, n in zip(groups, denominators, strict=True)
        )

    return _ratios(
        base * len(groups),
        total("timely_verified"),
        total("denied"),
        total("known_nusd"),
        total("unknown_charges"),
    )


def _difference(pred: Row, react: Row, key: str) -> float | None:
    if pred[key] is None or react[key] is None:
        return None
    return round(float(pred[key] - react[key]), 12)


def compare(runs: list[Row], *, replicates: int = REPLICATES) -> Row:
    if replicates <= 0:
        raise ValueError("Positive bootstrap size required")
    index, repeats = _index(runs)
    groups: dict[str, tuple[str, ...]] = {p: (p,) for p in PROFILES}
    groups["mix"] = PROFILES
    totals = {
        p: {
            a: {s: _summarize(index, repeats, profiles, a, s) for s in STRATA}
            for a in POLICIES
        }
        for p, profiles in groups.items()
    }
    rng = Random(SEED)
    samples: dict[str, dict[str, list[float]]] = {
        p: {key: [] for key in METRICS} for p in groups
    }
    for _ in range(replicates):
        # One draw per profile across both policies. Never resample individual jobs.
        draw = {p: rng.choices(repeats, k=len(repeats)) for p in PROFILES}
        for p, profiles in groups.items():
            pred = _resampled(index, draw, profiles, "predictive")
            react = _resampled(index, draw, profiles, "reactive")
            for key in METRICS:
                value = _difference(pred, react, key)
                if value is not None:
                    samples[p][key].append(value)
    effects: Row = {}
    for p, series in samples.items():
        effects[p] = {}
        for key, values in series.items():
            values.sort()
            estimate = _difference(
                totals[p]["predictive"]["all"], totals[p]["reactive"]["all"], key
            )
            effects[p][key] = {
                "estimate": estimate,
                "ci95": [
                    values[ceil(q * len(values)) - 1] if values else None
                    for q in (0.025, 0.975)
                ],
                "undefined": replicates - len(values),
            }
    predicted = totals["mix"]["predictive"]["all"]
    reference = totals["mix"]["reactive"]["all"]
    upper = effects["mix"]["cost_per_timely_nusd"]["ci95"][1]
    gates = {
        "independent_repeats": len(repeats) >= 12,
        "complete_evidence": all(
            r["verified_coverage"] == 1 and not r["unknown_charges"] for r in runs
        ),
        "hard_limits": all(
            not (r["privacy_violations"] or r["cap_violations"]) for r in runs
        ),
        "defined": all(
            not m["undefined"] and m["estimate"] is not None
            for profile in effects.values()
            for m in profile.values()
        ),
        "timely_by_stratum": all(
            totals[p]["predictive"][s]["timely_rate"] >= 0.90
            for p in PROFILES
            for s in ("single", "multi")
        ),
        "quality_lower_bound": effects["mix"]["timely_rate"]["ci95"][0] >= -0.02,
        "latency": predicted["p95_ms"] <= min(10_000, 1.20 * reference["p95_ms"]),
        "denials": all(
            profile["denial_rate"]["estimate"] <= 0 for profile in effects.values()
        ),
        "cost_upper_bound": upper is not None and upper < 0,
    }
    failed = [k for k, passed in gates.items() if not passed]
    return {
        "seed": SEED,
        "repeats_per_profile": len(repeats),
        "replicates": replicates,
        "mix": "Equal profile weights per submitted job. Counts are raw. Ratios and percentiles are weighted.",
        "totals": totals,
        "paired_differences": effects,
        "energy_comparable": predicted["energy_scope"] is not None
        and predicted["energy_scope"] == reference["energy_scope"]
        and all(a["energy_per_timely_j"] is not None for a in (predicted, reference)),
        "gates": gates,
        "failed_gates": failed,
        "recommendation": "retain_fixed" if failed else "eligible_for_review",
        "active": "fixed/mock-b",
    }
