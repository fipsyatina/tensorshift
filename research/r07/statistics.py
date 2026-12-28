"""Family-level estimates. One index selects all observations of a pair."""

from collections import Counter
from math import ceil, sqrt
from random import Random
from statistics import NormalDist, fmean, median, variance

from research.r05.spikes.design import PROFILES, TWINS
from tensorshift.evaluation.predictive import Row

from .design import CEILING, DELTA, DRAWS, FLOOR, SEEDS
from .observer import MODELS, PRIMARY
from .scoring import LEADS


def ratio(a: int, b: int) -> float | None:
    return a / b if b else None


def distribution(ms: list[int]) -> Row:
    return dict(
        n=len(ms),
        mean_s=fmean(ms) / 1000 if ms else None,
        median_s=median(ms) / 1000 if ms else None,
        p90_s=sorted(ms)[ceil(0.9 * len(ms)) - 1] / 1000 if ms else None,
    )


def effects(pair: Row) -> Row:
    result: Row = {}
    for side in TWINS:
        view = pair["twins"][side]
        result[side] = view["5"][PRIMARY]["delay"] - view["15"][PRIMARY]["delay"]
    result["specific"] = result["shock"] - result["placebo"]
    result["false_count"] = sum(
        len(pair["twins"][s]["5"][PRIMARY]["false"])
        - len(pair["twins"][s]["15"][PRIMARY]["false"])
        for s in TWINS
    )
    return result


def strata(rows: list[Row]) -> list[list[Row]]:
    grouped = [[p for p in rows if p["profile"] == profile] for profile in PROFILES]
    if not rows or any(len(cell) * 3 != len(rows) for cell in grouped):
        raise ValueError("Unbalanced family roster")
    return grouped


def size(rows: list[Row]) -> Row:
    groups = strata([r for r in rows if r["kind"] == "surprise"])
    needs: Row = {}
    for name in ("shock", "specific"):
        cells = [[effects(p)[name] / 1000 for p in group] for group in groups]
        sd = sqrt(fmean(variance(v) for v in cells))
        useful = sum(x != 0 for v in cells for x in v)
        fraction = useful / (3 * len(cells[0]))
        needs[name] = dict(
            sd_s=sd,
            informative=useful,
            fraction=fraction,
            variance_n=ceil(((2.242 + 0.842) * sd / DELTA) ** 2 / 3),
            support_n=ceil(18 / (3 * max(fraction, 1 / 18))),
            power_at_ceiling=NormalDist().cdf(DELTA * sqrt(3 * CEILING) / sd - 2.242)
            if sd
            else None,
        )
    required = max(max(r["variance_n"], r["support_n"]) for r in needs.values())
    return dict(
        model=PRIMARY,
        delta_s=DELTA,
        planning=needs,
        unclipped=required,
        limited=required > CEILING,
        repeats=min(CEILING, max(FLOOR, required)),
        limitations="Small validation cells. Marginal normal approximation only. Joint power unknown.",
    )


def inference(rows: list[Row], kind: str) -> Row:
    cells = strata(rows)
    n = len(rows)
    rng = Random(SEEDS[kind])
    totals = [effects(p) for p in rows]
    metrics = ("shock", "placebo", "specific", "false_count")
    draws: dict[str, list[int]] = {k: [] for k in metrics}
    by_id = {p["seed"]: outcome for p, outcome in zip(rows, totals, strict=True)}
    if len(by_id) != n or any(r["kind"] != kind for r in rows):
        raise ValueError("Duplicate or misclassified family")
    for _ in range(DRAWS):
        selected = [group[rng.randrange(len(group))] for group in cells for _ in group]
        sample = [by_id[r["seed"]] for r in selected]
        for k in metrics:
            draws[k].append(sum(x[k] for x in sample))
    result: Row = {}
    for k, data in draws.items():
        data.sort()
        multiplier, denominator = (
            (3600, 1080 * n) if k == "false_count" else (1, 1000 * n)
        )
        informative = sum(r[k] != 0 for r in totals)
        result["false_h" if k == "false_count" else k] = dict(
            point=sum(r[k] for r in totals) * multiplier / denominator,
            lower=data[29] * multiplier / denominator,
            upper=data[2369] * multiplier / denominator,
            valid=len(data),
            invalid=DRAWS - len(data),
            informative=informative,
            faster_or_lower=sum(r[k] < 0 for r in totals),
            slower_or_higher=sum(r[k] > 0 for r in totals),
            support=n >= 3 * FLOOR
            and informative >= 18
            and len(data) >= 2000
            and data[29] < data[2369],
        )
    return result


def episode_summary(matches: list[Row]) -> Row:
    hits = [e for e in matches if e["first"] is not None]
    accurate = sum(e["accurate"] for e in hits)
    return dict(
        n=len(matches),
        hits=len(hits),
        accurate=accurate,
        rate=ratio(accurate, len(matches)),
        lead=distribution([e["onset"] - e["first"] for e in hits]),
        reaction=distribution(
            [e["reaction"] for e in matches if e["reaction"] is not None]
        ),
        missing_reaction=dict(Counter(e["reason"] for e in matches if e["reason"])),
    )


def measure(rows: list[Row], side: str, grid: str, model: str) -> Row:
    data = [p["twins"][side][grid][model] for p in rows]
    n = len(data)
    seconds = 540 * n
    positives = sum(r["positives"] for r in data)
    active = sum(r["active"] for r in data)
    misses = sum(r["miss"] for r in data)
    false = sum(len(r["false"]) for r in data)
    scheduled = sum(r["scheduled"] for r in data)
    result: Row = dict(
        n=n,
        exposure_s=seconds,
        positives=positives,
        raw_h=3600 * positives / seconds,
        below=sum(len(r["alerts"]) for r in data),
        false=false,
        false_h=3600 * false / seconds,
        active=active,
        active_fraction=active / n,
        misses=misses,
        response_rate=(n - misses) / n,
        new_pre_at_post=[sum(r["new"][i] for r in data) for i in range(3)],
        breached=sum(r["breached"] is True for r in data),
        below_response=sum(r["breached"] is False for r in data),
        duty=positives / scheduled,
        latched=sum(r["latched_ms"] for r in data) / (1000 * seconds),
        drain_positive=sum(r["drain_positive"] for r in data),
        drain_scheduled=sum(r["drain_scheduled"] for r in data),
        scheduled=scheduled,
        coverage=scheduled * int(grid) / seconds,
        capped=distribution([r["delay"] for r in data]),
        detected=distribution([r["delay"] for r in data if not r["miss"]]),
        all_episodes=episode_summary([e for r in data for e in r["matches"]]),
    )
    if side == "placebo":
        prefix_s = sum(p["change"] // 1000 - 60 for p in rows)
        result["unaffected_prefix"] = dict(
            exposure_s=prefix_s,
            raw_h=3600 * sum(r["prefix_positives"] for r in data) / prefix_s,
            false_h=3600
            * sum(
                t * 1000 <= p["change"] for p, r in zip(rows, data) for t in r["false"]
            )
            / prefix_s,
        )
        return result
    background = []
    injected = []
    feasible = feasible_accurate = 0
    sources: Counter[str] = Counter()
    for p, r in zip(rows, data, strict=True):
        for e in r["matches"]:
            if e["onset"] != p["attributed"]:
                background.append(e)
                continue
            injected.append(e)
            possible = p["opening"][grid]["attributed"]["change"][-1] > 0
            feasible += int(possible)
            feasible_accurate += int(possible and e["accurate"])
            if (t := e["first"]) is not None:
                key = "pre" if t < p["change"] else "at" if t == p["change"] else "post"
                sources[key] += 1
                sources[key + "_accurate"] += e["accurate"]
    success = sources["post_accurate"]
    result["background"] = episode_summary(background)
    result["attributed"] = episode_summary(injected) | dict(
        feasible=feasible,
        feasible_accurate_all_sources=feasible_accurate,
        conditional_all_sources=ratio(feasible_accurate, feasible),
        too_fast=len(injected) - feasible,
        sources=dict(sources),
        accurate_post=success,
        over_all=ratio(success, len(injected)),
        conditional=ratio(success, feasible),
        warning="NO_EPISODES"
        if not injected
        else "INFEASIBLE"
        if not feasible
        else "NONE_OBSERVED"
        if not success
        else "OBSERVED",
    )
    return result


def opportunity(rows: list[Row], grid: str) -> Row:
    table: Row = {}
    for target in ("first", "sustained", "sampled", "attributed"):
        support = [
            p["opening"][grid][target] for p in rows if p["opening"][grid][target]
        ]
        counts: Row = dict(n=len(support), lead_s=LEADS)
        for key in ("change", "change_action", "observable", "observable_action"):
            counts[key] = [
                sum(p[key][i] > 0 for p in support) for i in range(len(LEADS))
            ]
            counts[key + "_ticks"] = [
                sum(p[key][i] for p in support) for i in range(len(LEADS))
            ]
        table[target] = counts
    return table


def summary(rows: list[Row], kind: str) -> Row:
    n = len(rows)
    intervals = inference(rows, kind)
    clocks: Row = {}
    for side in TWINS:
        labels = [r["truth"][side] for r in rows]
        clocks[side] = dict(
            work={
                k: sum(r["work"][k] for r in labels)
                for k in ("offers", "attempts", "timely", "nusd")
            },
            counts={
                k: sum(r[k] for r in labels)
                for k in (
                    "busy",
                    "high_at_change",
                    "spans",
                    "sustained_count",
                    "long_count",
                )
            },
            first_duration=distribution(
                [r["first_duration"] for r in labels if r["first_duration"] is not None]
            ),
            from_change={
                k: distribution(
                    [
                        r[k] - p["change"]
                        for r, p in zip(labels, rows)
                        if r[k] is not None
                    ]
                )
                for k in (
                    "first",
                    "sustained",
                    "sustained_clear",
                    "sampled",
                    "observable",
                    "added",
                )
            },
        )
    tables: Row = {}
    for g in ("5", "15"):
        data = {
            s: {m: measure(rows, s, g, m) for m in (*MODELS, "current")} for s in TWINS
        }
        counts = {
            m: sum(data[s][m]["false"] for s in TWINS) for m in (*MODELS, "current")
        }
        a = counts[PRIMARY]
        f = counts["flow-smooth-v2"]
        tables[g] = dict(
            sides=data,
            opening=opportunity(rows, g),
            counts=counts,
            pooled_false_h={k: v * 3600 / (n * 1080) for k, v in counts.items()},
            cap=10 * a <= 12 * n,
            flow=10 * (a - f) <= 3 * n,
        )
    direct = (
        20 * (tables["5"]["counts"][PRIMARY] - tables["15"]["counts"][PRIMARY]) <= 3 * n
    )
    guards = dict(
        alarm=tables["5"]["cap"] and tables["5"]["flow"] and direct,
        direct=direct,
        coverage=all(
            r["coverage"] == 1
            for g in tables.values()
            for s in TWINS
            for r in g["sides"][s].values()
        ),
        useful=intervals["shock"]["upper"] < -DELTA,
        specific=intervals["specific"]["upper"] < 0,
        support=all(intervals[k]["support"] for k in ("shock", "specific")),
    )
    return dict(
        n=n,
        clocks=clocks,
        intervals=intervals,
        grids=tables,
        guards=guards,
        profiles={
            p: dict(
                n=len(v),
                mean_shock_s=fmean(effects(r)["shock"] for r in v) / 1000,
                mean_placebo_s=fmean(effects(r)["placebo"] for r in v) / 1000,
                by_grid={g: measure(v, "shock", g, PRIMARY) for g in ("5", "15")},
            )
            for p, v in zip(PROFILES, strata(rows))
        },
    )


def results(rows: list[Row]) -> Row:
    report = {k: summary([r for r in rows if r["kind"] == k], k) for k in SEEDS}
    primary = report["surprise"]["guards"]
    evidence = (
        "INCONCLUSIVE"
        if not primary["support"]
        else "SUPPORTED"
        if primary["useful"] and primary["specific"]
        else "NOT_SUPPORTED"
    )
    operation = all(
        report[k]["guards"]["coverage"] and report[k]["guards"]["alarm"] for k in SEEDS
    )
    return report | dict(
        evidence=evidence,
        operational=operation,
        decision="CHECK_OVERHEAD"
        if evidence == "SUPPORTED" and operation
        else "NO_TRIAL",
    )
