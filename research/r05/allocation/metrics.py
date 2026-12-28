"""One independent observation is a complete trajectory, including its denials."""

from bisect import bisect_right
from collections import Counter, defaultdict
from math import ceil, lcm
from random import Random

from tensorshift.evaluation.predictive import Row
from tensorshift.research_v2.paired import PROFILES

from .design import ARMS, DRAWS, ITEMS, MIN_CHANGED, MIN_SWAPPED, PAIRS, SEED

GROUPS = ("all", *ITEMS, "private", "public")
CONTRASTS = (
    ("swap", "wait"),
    ("wait", "reactive"),
    ("swap", "reactive"),
    ("v2_swap", "v2_wait"),
    ("v2_wait", "v2"),
    ("v2_swap", "v2"),
    ("v2", "disabled"),
    ("local", "reactive"),
    ("api_only", "reactive"),
)
METRICS = ("timely_rate", "denial_rate", "cost_nusd", "p95_ms")
PROJECTIONS = {"mix": PROFILES} | {p: (p,) for p in PROFILES}
type Index = dict[tuple[str, int, str, str], Row]


def summarize(events: list[Row]) -> dict[str, Row]:
    groups: dict[str, list[Row]] = {k: [] for k in GROUPS}
    for e in events:
        groups["all"].append(e)
        groups[e["stratum"]].append(e)
        groups["private" if e["private"] else "public"].append(e)
    results = {}
    for key, rows in groups.items():
        targets = Counter(e["target"] for e in rows)
        results[key] = dict(
            offers=len(rows),
            denied=targets[None],
            mac=targets["mac"],
            gpu=targets["gpu"],
            api=targets["api"],
            timely=sum(e["timely"] for e in rows),
            paid_failures=sum(e["verified"] is False for e in rows),
            unknown_verdicts=sum(
                e["verified"] is None and e["target"] is not None for e in rows
            ),
            unknown_charges=sum(e["nusd"] is None for e in rows),
            nusd=sum(e["nusd"] for e in rows if e["nusd"] is not None),
            hard_violations=sum(
                (e["private"] and e["target"] not in (None, "mac"))
                or e["remaining"] < 0
                or (e["nusd"] or 0) > 4_000_000
                or e["end"] - e["flush"] > 5_000
                or e["end"] - e["arrival"] > 10_000
                for e in rows
            ),
            times=sorted(e["end"] - e["arrival"] for e in rows),
        )
    return results


def match(reference: list[Row], swapped: list[Row]) -> Row:
    """Compare actual slots and separately join outcomes by order identity."""
    slots = (
        "flush",
        "start",
        "end",
        "target",
        "nusd",
        "remaining",
        "mac_exclusion",
        "semantic",
        "opportunity",
    )
    diff = sum(
        any(a[k] != b[k] for k in slots)
        for a, b in zip(reference, swapped, strict=True)
    )
    ids = {e["order"]: e for e in swapped}
    if set(ids) != set(range(len(reference))):
        raise ValueError("Invalid identity permutation")
    slots_gpu = [e for e in reference if e["target"] == "gpu"]
    singles = [e for e in slots_gpu if e["stratum"] == "single" and not e["private"]]
    available = {
        e["flush"]
        for e in reference
        if e["target"] == "mac" and e["stratum"] == "multi" and not e["private"]
    }
    return dict(
        gpu=len(slots_gpu),
        necessary=sum(e["mac_exclusion"] is not None for e in slots_gpu),
        discretionary=sum(e["mac_exclusion"] is None for e in slots_gpu),
        gpu_single_public=len(singles),
        co_present=sum(e["flush"] in available for e in singles),
        feasible=sum(e["opportunity"] for e in singles),
        swaps=sum(e["order"] != e["slot"] and e["target"] == "gpu" for e in swapped),
        discretionary_swaps=sum(
            e["order"] != e["slot"]
            and e["target"] == "gpu"
            and e["mac_exclusion"] is None
            for e in swapped
        ),
        single_losses=sum(
            e["timely"] and not ids[e["order"]]["timely"] and e["stratum"] == "single"
            for e in reference
        ),
        multi_gains=sum(
            not e["timely"] and ids[e["order"]]["timely"] and e["stratum"] == "multi"
            for e in reference
        ),
        changed=sum(e["timely"] != ids[e["order"]]["timely"] for e in reference),
        slot_mismatches=diff,
        delta_nusd=sum(e["nusd"] for e in swapped) - sum(e["nusd"] for e in reference),
        denial_changes=sum(
            (e["target"] is None) != (ids[e["order"]]["target"] is None)
            for e in reference
        ),
        private_changes=sum(
            e["private"]
            and any(
                e[k] != ids[e["order"]][k] for k in ("slot", "target", "end", "timely")
            )
            for e in reference
        ),
    )


def funnel(matches: list[Row]) -> Row:
    result: Row = {}
    for p, profiles in PROJECTIONS.items():
        result[p] = {}
        for _, arm in PAIRS:
            rows = [r["matches"][arm] for r in matches if r["profile"] in profiles]
            result[p][arm] = dict(
                **{k: sum(r[k] for r in rows) for k in rows[0]},
                informative=sum(r["swaps"] > 0 for r in rows),
                traces=len(rows),
                unequal=sum(
                    any(
                        r[k] != 0
                        for k in (
                            "slot_mismatches",
                            "delta_nusd",
                            "denial_changes",
                            "private_changes",
                        )
                    )
                    for r in rows
                ),
            )
    return result


def pooled(
    index: Index,
    draw: dict[str, list[int]],
    profiles: tuple[str, ...],
    arm: str,
    group: str = "all",
    *,
    raw: bool = False,
) -> Row:
    """Use integer weights for exact mixture quantiles, including ties at the cutoff."""
    ns = [sum(index[p, i, arm, "all"]["offers"] for i in draw[p]) for p in profiles]
    unit = lcm(*ns)
    rows = [
        (index[p, i, arm, group], unit // n)
        for p, n in zip(profiles, ns, strict=True)
        for i in draw[p]
    ]

    def weighted(k: str) -> int:
        return sum(r[k] * w for r, w in rows)

    n, wins = weighted("offers"), weighted("timely")
    cost = weighted("nusd") / wins if wins and not weighted("unknown_charges") else None
    p95 = None
    if n:
        rank = (19 * n + 19) // 20
        times = [(r["times"], w) for r, w in rows if r["times"]]
        lo, hi = 0, max(data[-1] for data, _ in times)
        while lo < hi:
            mid = (lo + hi) // 2
            if sum(bisect_right(data, mid) * w for data, w in times) >= rank:
                hi = mid
            else:
                lo = mid + 1
        p95 = lo
    result = dict(
        timely_rate=wins / n if n else None,
        denial_rate=weighted("denied") / n if n else None,
        cost_nusd=cost,
        p95_ms=p95,
    )
    if raw:
        result.update(
            {k: sum(r[k] for r, _ in rows) for k in rows[0][0] if k != "times"}
        )
    return result


def difference(a: Row, b: Row, metric: str) -> float | None:
    if a[metric] is None or b[metric] is None:
        return None
    return float(a[metric] - b[metric])


def interval(values: list[float], estimate: float | None, budget: int) -> Row:
    values.sort()
    bounds = [
        values[ceil(q * len(values)) - 1] if values else None for q in (0.025, 0.975)
    ]
    return dict(
        estimate=estimate,
        ci95=bounds,
        valid=len(values),
        missing=budget - len(values),
        informative=len(values) >= DRAWS
        and bounds[0] != bounds[1]
        and estimate is not None,
    )


def evaluate(index: Index, n: int, pairs: Row, draws: int = DRAWS) -> Row:
    full = {p: list(range(n)) for p in PROFILES}
    totals = {
        p: {
            a: {s: pooled(index, full, profiles, a, s, raw=True) for s in GROUPS}
            for a in ARMS
        }
        for p, profiles in PROJECTIONS.items()
    }
    samples: dict[tuple[str, str, str, str], list[float]] = defaultdict(list)
    rng = Random(SEED)
    for _ in range(draws):
        draw = {p: rng.choices(full[p], k=n) for p in PROFILES}
        for p, profiles in PROJECTIONS.items():
            ratios = {a: pooled(index, draw, profiles, a) for a in ARMS}
            for a, b in CONTRASTS:
                for m in METRICS:
                    v = difference(ratios[a], ratios[b], m)
                    if v is not None:
                        samples[p, a, b, m].append(v)
    effects: Row = {}
    for p, total in totals.items():
        effects[p] = {
            f"{a}-{b}": {
                m: interval(
                    samples[p, a, b, m],
                    difference(total[a]["all"], total[b]["all"], m),
                    draws,
                )
                for m in METRICS
            }
            for a, b in CONTRASTS
        }
    gates = decisions(totals, effects, pairs)
    return dict(totals=totals, effects=effects, gates=gates)


def decisions(totals: Row, effects: Row, pairs: Row) -> Row:
    mix = totals["mix"]
    candidate = mix["swap"]["all"]
    common = dict(
        complete=all(
            not mix[a]["all"]["unknown_verdicts"]
            and not mix[a]["all"]["unknown_charges"]
            for a in ARMS
        ),
        hard_limits=all(not mix[a]["all"]["hard_violations"] for a in ARMS),
        quality_by_item=all(
            (totals[p]["swap"][s]["timely_rate"] or 0) >= 0.9
            for p in PROFILES
            for s in ITEMS
        ),
    )
    out: Row = {}
    for contrast, base in (("fixed_spend", "wait"), ("savings", "reactive")):
        change = effects["mix"]["swap-" + base]
        quality, cost = change["timely_rate"], change["cost_nusd"]
        low = quality["ci95"][0]
        checks = common | dict(
            latency=candidate["p95_ms"]
            <= min(10_000, 1.20 * mix[base]["all"]["p95_ms"]),
            denials=all(
                effects[p]["swap-" + base]["denial_rate"]["estimate"] <= 0
                for p in PROJECTIONS
            ),
        )
        support = dict(
            quality_interval=quality["informative"],
            populated=all(
                totals[p]["swap"][s]["offers"] > 0 for p in PROFILES for s in ITEMS
            ),
        )
        if contrast == "fixed_spend":
            pair = pairs["mix"]["swap"]
            support.update(
                informative_traces=pair["informative"] >= MIN_SWAPPED,
                discordant=pair["changed"] >= MIN_CHANGED,
            )
            checks.update(
                exact_slots_spend_privacy=pair["unequal"] == 0,
                item_loss=all(
                    (d := difference(mix["swap"][s], mix["wait"][s], "timely_rate"))
                    is not None
                    and d >= -0.001
                    for s in ITEMS
                ),
                positive_lower=low is not None and low > 0,
            )
        else:
            support.update(cost_interval=cost["informative"])
            upper = cost["ci95"][1]
            checks.update(
                quality_lower=low is not None and low >= -0.02,
                negative_cost_upper=upper is not None and upper < 0,
            )
        decision = (
            "INCONCLUSIVE"
            if not all(support.values())
            else "SUPPORTED"
            if all(checks.values())
            else "NOT_SUPPORTED"
        )
        out[contrast] = dict(decision=decision, support=support, checks=checks)
    return out
