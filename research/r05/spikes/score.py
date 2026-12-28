"""First advance warning is frozen before looking at predicted crossing error."""

from math import ceil
from statistics import fmean, median

from tensorshift.evaluation.predictive import Row
from tensorshift.research_v2.forecast import END, STEP

from .design import CONTROLS, GRID, ISSUES, TWINS


def onsets(queue: dict[int, int]) -> list[int]:
    return [
        t
        for t in range(75, END + 1, STEP)
        if queue[t] >= 8
        and max(queue[t - i * STEP] for i in range(1, 5)) < 8
        and any(30 <= t - o <= 300 for o in GRID)
    ]


def attribute(
    start: int,
    duration: int,
    queue: dict[int, int],
    shock: list[int],
    placebo: list[int],
) -> int | None:
    boundary = start // STEP * STEP
    if max(queue[boundary - i * STEP] for i in range(4)) >= 8:
        return None
    first = next((x for x in shock if start < x <= start + duration + 15), None)
    if first is None or any(abs(first - y) <= 30 for y in placebo):
        return None
    return first


def evaluate(
    queue: dict[int, int],
    issues: list[Row],
    episodes: list[int],
    change: int,
    duration: int,
) -> Row:
    if tuple(r["origin"] for r in issues) != ISSUES:
        raise ValueError("Incomplete or reordered issue grid")
    alerts = []
    positive = []
    missing = 0
    busy = 0
    busy_positive = 0
    for r in issues:
        o = r["origin"]
        if r["reason"]:
            missing += int(o in GRID)
            continue
        alarm = r["peak"] >= 8
        if o in GRID and queue[o] >= 8:
            busy += 1
            busy_positive += int(alarm)
        if alarm:
            positive.append(o)
            if o in GRID and queue[o] < 8:
                alerts.append(o)
    first: dict[int, int] = {}
    unmatched = []
    for o in alerts:
        event = next((t for t in episodes if 30 <= t - o <= 300), None)
        if event is None:
            unmatched.append(o)
        else:
            first.setdefault(event, o)
    false = [t for i, t in enumerate(unmatched) if i == 0 or t - unmatched[i - 1] > 30]
    crossing = {r["origin"]: r["cross"] for r in issues}
    matches = []
    for i, t in enumerate(episodes):
        o = first.get(t)
        err = None if o is None or crossing[o] is None else o + crossing[o] - t
        next_event = episodes[i + 1] if i + 1 < len(episodes) else END + 1
        response = next(
            (s - t for s in positive if t <= s <= t + 60 and s < next_event), None
        )
        matches.append(
            dict(
                onset=t,
                first=o,
                lead=None if o is None else t - o,
                error=err,
                accurate=err is not None and abs(err) <= 30,
                reaction=response,
            )
        )
    return dict(
        matches=matches,
        pre_cross={str(o): crossing[o] for o in alerts if o < change},
        unmatched=unmatched,
        false=false,
        alerts=alerts,
        pre=[o for o in alerts if o < change],
        missing=missing,
        busy=busy,
        busy_positive=busy_positive,
        response=next(
            (o - change for o in positive if change < o <= change + duration), None
        ),
    )


def score(meta: Row, twins: Row, models: tuple[str, ...]) -> Row:
    queues = {
        t: {
            i * STEP: s["signal"]["queue"] for i, s in enumerate(twins[t]["signals"], 1)
        }
        for t in TWINS
    }
    events = {t: onsets(queues[t]) for t in TWINS}
    attributed = attribute(
        meta["change"],
        meta["duration"],
        queues["shock"],
        events["shock"],
        events["placebo"],
    )
    return dict(
        seed=meta["seed"],
        kind=meta["kind"],
        profile=meta["profile"],
        change=meta["change"],
        attributed=attributed,
        twins={
            t: {
                m: evaluate(
                    queues[t],
                    [r for r in twins[t]["issued"] if r["model"] == m],
                    events[t],
                    meta["change"],
                    meta["duration"],
                )
                for m in models
            }
            for t in TWINS
        },
    )


def group(pair: Row, model: str, category: str) -> list[Row]:
    if category in TWINS:
        return list(pair["twins"][category][model]["matches"])
    return [
        r
        for r in pair["twins"]["shock"][model]["matches"]
        if (r["onset"] == pair["attributed"]) == (category == "attributed")
    ]


def ratio(n: float, d: float) -> float | None:
    return n / d if d else None


def errors(values: list[int]) -> Row:
    absolute = sorted(map(abs, values))
    return dict(
        n=len(values),
        signed_mean_s=fmean(values) if values else None,
        median_abs_s=median(absolute) if absolute else None,
        p90_abs_s=absolute[ceil(0.9 * len(absolute)) - 1] if absolute else None,
    )


def aggregate(pairs: list[Row], model: str, category: str) -> Row:
    events = [(e, p["change"]) for p in pairs for e in group(p, model, category)]
    true = [(e, c) for e, c in events if e["first"] is not None]
    timed = [e["error"] for e, c in true if e["error"] is not None]
    accurate = sum(abs(x) <= 30 for x in timed)
    reactions = [e["reaction"] for e, c in events if e["reaction"] is not None]
    table = dict(
        events=len(events),
        hits=len(true),
        misses=len(events) - len(true),
        accurate=accurate,
        timing_rate=ratio(accurate, len(events)),
        recall=ratio(len(true), len(events)),
        pre=sum(e["first"] < c for e, c in true),
        at_change=sum(e["first"] == c for e, c in true),
        post=sum(e["first"] > c for e, c in true),
        accurate_pre=sum(e["first"] < c and e["accurate"] for e, c in true),
        accurate_post=sum(e["first"] > c and e["accurate"] for e, c in true),
        untimed=len(true) - len(timed),
        onset_errors=errors(timed),
        mean_lead_s=fmean(e["lead"] for e, c in true) if true else None,
        reaction_observed=len(reactions),
        reaction_censored=sum(
            e["reaction"] is None and e["onset"] + 60 > ISSUES[-1] for e, _ in events
        ),
        reaction_absent=sum(
            e["reaction"] is None and e["onset"] + 60 <= ISSUES[-1] for e, _ in events
        ),
        drain_reactions=sum(
            e["reaction"] is not None and e["onset"] + e["reaction"] > GRID[-1]
            for e, _ in events
        ),
        mean_reaction_s=fmean(reactions) if reactions else None,
    )
    if category in TWINS:
        values = [p["twins"][category][model] for p in pairs]
        alarms = sum(len(r["false"]) for r in values)
        exposure_s = len(values) * len(GRID) * STEP
        delays = [r["response"] for r in values if r["response"] is not None]
        table.update(
            false_clusters=alarms,
            exposure_s=exposure_s,
            false_h=ratio(3600 * alarms, exposure_s),
            precision=ratio(len(true), len(true) + alarms),
            pre_change_alerts=sum(len(r["pre"]) for r in values),
            change_reactions=len(delays),
            mean_from_change_s=fmean(delays) if delays else None,
            missing=sum(r["missing"] for r in values),
            current_overload=sum(r["busy"] for r in values),
            current_positive=sum(r["busy_positive"] for r in values),
        )
    return table


def common(
    pair: Row, candidate: str, control: str, category: str
) -> list[tuple[int, int]]:
    return [
        (e["error"], f["error"])
        for e, f in zip(
            group(pair, candidate, category),
            group(pair, control, category),
            strict=True,
        )
        if e["error"] is not None and f["error"] is not None
    ]


def describe(pairs: list[Row], candidate: str) -> Row:
    result: Row = {}
    for cat in ("attributed", "background", *TWINS):
        result[cat] = {m: aggregate(pairs, m, cat) for m in (*CONTROLS, candidate)}
        for m in CONTROLS:
            paired = [x for p in pairs for x in common(p, candidate, m, cat)]
            result[cat][m]["common_with_candidate"] = dict(
                candidate=errors([x[0] for x in paired]),
                control=errors([x[1] for x in paired]),
            )
    exposed = [p for p in pairs if p["attributed"] is not None]
    too_fast = sum(
        not any(o > p["change"] and 30 <= p["attributed"] - o <= 300 for o in GRID)
        for p in exposed
    )
    result["opportunity"] = dict(
        pairs=len(pairs),
        attributed=len(exposed),
        too_fast=too_fast,
        no_post_change_issue_fraction=ratio(too_fast, len(exposed)),
    )
    result["placebo_check"] = {}
    for m in (*CONTROLS, candidate):
        result["placebo_check"][m] = {}
        for t in TWINS:
            coincident = []
            for p in exposed:
                v = p["twins"][t][m]
                o = next(
                    (x for x in v["pre"] if 30 <= p["attributed"] - x <= 300), None
                )
                if o is not None:
                    d = v["pre_cross"][str(o)]
                    coincident.append(
                        d is not None and abs(o + d - p["attributed"]) <= 30
                    )
            result["placebo_check"][m][t] = dict(
                hits=len(coincident), accurate=sum(coincident)
            )
    return result
