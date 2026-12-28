"""Resample complete independent pairs, including those with no episode."""

from math import ceil
from random import Random
from statistics import median, stdev

from tensorshift.evaluation.predictive import Row

from .design import (
    BOOTSTRAP,
    CLASSES,
    CONTROLS,
    DRAWS_MIN,
    GRID,
    PRIMARY,
    PROFILES,
    SEEDS,
    TWINS,
    VARIANTS,
)
from .score import aggregate, common, group


def utility(pairs: list[Row], m: str) -> Row:
    table = aggregate(pairs, m, "attributed")
    cost = sum(
        len(p["twins"][t][m]["false"]) + 8 * p["twins"][t][m]["missing"]
        for p in pairs
        for t in TWINS
    )
    return dict(
        utility=8 * table["accurate"] + table["hits"] - cost,
        attributed=table,
        shock=aggregate(pairs, m, "shock"),
        placebo=aggregate(pairs, m, "placebo"),
    )


def win(p: Row, m: str) -> int:
    return sum(int(r["accurate"]) for r in group(p, m, "attributed"))


def choose(pairs: list[Row]) -> Row:
    if len(pairs) != 24:
        raise ValueError("Incomplete development pairs")
    scores = {m: utility(pairs, m) for m in (*CONTROLS, *VARIANTS)}
    chosen = max(VARIANTS, key=lambda m: scores[m]["utility"])
    sizing: Row = {}
    target = 0
    for kind in CLASSES:
        sizing[kind] = {}
        informative = [
            p for p in pairs if p["kind"] == kind and p["attributed"] is not None
        ]
        for c in PRIMARY:
            differences = [win(p, chosen) - win(p, c) for p in informative]
            sd = stdev(differences) if len(differences) > 1 else 1.0
            raw = ceil(max(18, (1.96 * sd / 0.15) ** 2) * 4 / max(1, len(differences)))
            sizing[kind][c] = dict(
                pairs=12,
                events=len(differences),
                sd=sd,
                required_per_cell=raw,
                expected_at_ceiling=len(differences) * 5,
            )
            target = max(target, raw)
    return dict(
        model=chosen,
        repeats=max(12, min(20, target)),
        parameters=VARIANTS[chosen],
        sizing=sizing,
        scores=scores,
    )


def interval(values: list[float]) -> Row:
    ordered = sorted(values)
    n = len(ordered)

    def bounds(k: int) -> list[float | None]:
        if not ordered:
            return [None, None]
        return [ordered[ceil(n / k) - 1], ordered[ceil((k - 1) * n / k) - 1]]

    return dict(
        valid=n,
        missing=BOOTSTRAP - n,
        ci95=bounds(40),
        adjusted=bounds(160),
        degenerate=not n or bounds(160)[0] == bounds(160)[1],
        enough_draws=n >= DRAWS_MIN,
    )


def _sample(rows: list[Row], estimator: str) -> Row:
    return dict(
        accurate=sum(win(p, estimator) for p in rows),
        alarms=sum(len(p["twins"][t][estimator]["false"]) for p in rows for t in TWINS),
    )


def compare(pairs: list[Row], kind: str, candidate: str) -> Row:
    # Each cell has the same number of independent pairs. Its mass is 1/3.
    strata = [[p for p in pairs if p["profile"] == profile] for profile in PROFILES]
    n = len(strata[0])
    if not n or any(len(cell) != n for cell in strata):
        raise ValueError("Imbalanced comparison")
    models = (*CONTROLS, candidate)
    effects: dict[str, list[float]] = {m: [] for m in CONTROLS}
    rates: dict[str, list[float]] = {m: [] for m in models}
    false: dict[str, list[float]] = {m: [] for m in models}
    quantiles: dict[str, dict[str, list[float]]] = {
        m: {
            k: []
            for k in (
                "candidate_median",
                "control_median",
                "candidate_p90",
                "control_p90",
            )
        }
        for m in CONTROLS
    }
    exposure = len(pairs) * 2 * len(GRID) * 15 / 3600
    rng = Random(SEEDS[kind])
    units: list[list[Row]] = [
        [
            dict(
                event=int(p["attributed"] is not None),
                scores={m: _sample([p], m) for m in models},
                common={m: common(p, candidate, m, "attributed") for m in CONTROLS},
            )
            for p in cell
        ]
        for cell in strata
    ]
    for _ in range(BOOTSTRAP):
        draw = [unit for cell in units for unit in rng.choices(cell, k=n)]
        denominator = sum(u["event"] for u in draw)
        counts = {m: sum(u["scores"][m]["accurate"] for u in draw) for m in models}
        for m in models:
            false[m].append(sum(u["scores"][m]["alarms"] for u in draw) / exposure)
            if denominator:
                rates[m].append(100 * counts[m] / denominator)
        if not denominator:
            continue
        for c in CONTROLS:
            effects[c].append(100 * (counts[candidate] - counts[c]) / denominator)
            paired = [e for u in draw for e in u["common"][c]]
            if paired:
                for i, key in enumerate(("candidate", "control")):
                    vals = sorted(abs(e[i]) for e in paired)
                    quantiles[c][key + "_median"].append(median(vals))
                    quantiles[c][key + "_p90"].append(vals[ceil(0.9 * len(vals)) - 1])
    totals = {m: _sample(pairs, m) for m in models}
    fa = totals[candidate]["alarms"] / exposure
    excess = fa - totals[PRIMARY[0]]["alarms"] / exposure
    events = sum(p["attributed"] is not None for p in pairs)
    comparisons: Row = {}
    for m in CONTROLS:
        gain = (
            100 * (totals[candidate]["accurate"] - totals[m]["accurate"]) / events
            if events
            else None
        )
        ci = interval(effects[m])
        discordant = sum(win(p, candidate) != win(p, m) for p in pairs)
        enough = (
            events >= 18
            and n >= 12
            and discordant >= 4
            and ci["enough_draws"]
            and not ci["degenerate"]
        )
        comparisons[m] = dict(
            gain_pp=gain,
            discordant=discordant,
            interval_pp=ci,
            support=enough,
            clears_zero=bool(ci["adjusted"][0] is not None and ci["adjusted"][0] > 0),
            worthwhile=bool(gain is not None and gain >= 5),
            common_abs_error_s={k: interval(v) for k, v in quantiles[m].items()},
        )
    support = all(comparisons[m]["support"] for m in PRIMARY)
    positive = all(
        comparisons[m]["clears_zero"] and comparisons[m]["worthwhile"] for m in PRIMARY
    )
    guard = fa <= 4 and excess <= 1
    decision = (
        "INCONCLUSIVE"
        if not support
        else "SUPPORTED"
        if positive and guard
        else "NOT_SUPPORTED"
    )
    return dict(
        decision=decision,
        repeats=n,
        events=events,
        alarm_guard=guard,
        false_h=fa,
        excess_false_h=excess,
        comparisons=comparisons,
        seed=SEEDS[kind],
        draws=BOOTSTRAP,
        timing_percent={m: interval(rates[m]) for m in models},
        false_h_ci={m: interval(false[m]) for m in models},
    )
