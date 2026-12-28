"""Outcome labels and operational diagnostics. All internal comparisons use ms."""

from collections import Counter, deque
from itertools import groupby

from research.r05.spikes.design import TWINS
from research.r05.spikes.score import onsets
from tensorshift.evaluation.predictive import Row

from .observer import MODELS

type Span = tuple[int, int]
LEADS = (1, 5, 10, 30)


def breaches(jobs: list[Row]) -> list[Span]:
    delta: Counter[int] = Counter()
    for r in jobs:
        if r["target"] == "mac":
            delta[r["ms"]] += 1
            delta[r["ms"] + r["elapsed"]] -= 1
    count = start = 0
    spans = []
    for t, change in sorted(delta.items()):
        if count < 9 <= count + change:
            start = t
        elif count >= 9 > count + change:
            spans.append((start, t))
        count += change
    if count:
        raise ValueError("Unfinished service")
    return spans


def surges(jobs: list[Row]) -> list[int]:
    recent: deque[int] = deque()
    markers = []
    for t, batch in groupby(j["ms"] for j in jobs):
        while recent and recent[0] <= t - 5000:
            recent.popleft()
        before = len(recent)
        recent.extend(batch)
        if before < 12 <= len(recent):
            markers.append(t)
    return markers


def landmarks(r: Row, change: int, stop: int) -> Row:
    jobs = r["jobs"]
    spans = breaches(jobs)
    new = [
        a
        for (a, b), previous in zip(spans, [0] + [e for _, e in spans])
        if a - previous >= 30000 and 105000 <= a <= 900000
    ]
    within = [(a, b) for a, b in spans if change < a <= stop]
    sampled = onsets(
        {(i + 1) * 5: b[0][2] for i, b in enumerate(r["telemetry"]) if (i + 1) % 3 == 0}
    )
    return dict(
        episodes=new,
        busy=any(a <= change and b > change - 30000 for a, b in spans),
        high_at_change=any(a <= change < b for a, b in spans),
        spans=len(spans),
        sustained_count=sum(b - a >= 1000 for a, b in spans),
        long_count=sum(b - a >= 15000 for a, b in spans),
        first=within[0][0] if within else None,
        first_duration=within[0][1] - within[0][0] if within else None,
        sustained=next((a for a, b in within if b - a >= 1000), None),
        sustained_clear=next(
            (a for a, b in within if b - a >= 1000 and a in new), None
        ),
        sampled=next((t * 1000 for t in sampled if change < t * 1000 <= stop), None),
        observable=next((t for t in surges(jobs) if t > change), None),
        added=next((j["ms"] for j in jobs if "-x-" in j["case"]), None),
        work=dict(
            offers=len(jobs),
            attempts=sum(j["target"] is not None for j in jobs),
            timely=sum(j["timely"] for j in jobs),
            nusd=sum(j["nusd"] for j in jobs),
        ),
    )


def alarms(issued: list[Row], model: str, change: int, step: int) -> Row:
    if (
        [r["t"] for r in issued] != list(range(60, 901, step))
        or change + 60000 > 600000
        or change < 60000
    ):
        raise ValueError("Truncated observation")
    state = active = False
    clear: int | None = None
    opened = []
    latched_ms = positives = drain = 0
    for r in issued:
        t = r["t"] * 1000
        if 60000 < t <= 600000 and state:
            latched_ms += step * 1000
        if r["models"][model][0] >= 8:
            positives += int(60000 < t <= 600000)
            drain += int(t > 600000)
            if not state:
                opened.append(t)
            state = True
            clear = None
        else:
            if clear is None:
                clear = t
            if t - clear >= 15000:
                state = False
        if t <= change:
            active = state
    hit = next((o for o in opened if change < o <= change + 60000), None)
    current = next((r["q"] >= 8 for r in issued if r["t"] * 1000 == hit), None)
    return dict(
        active=active,
        miss=hit is None,
        delay=60000 if hit is None else hit - change,
        issue=hit,
        action=None if hit is None else hit + 2000,
        breached=current,
        new=[
            sum(60000 < o < change for o in opened),
            sum(o == change for o in opened),
            sum(change < o <= 600000 for o in opened),
        ],
        scheduled=540 // step,
        positives=positives,
        latched_ms=latched_ms,
        drain_positive=drain,
        drain_scheduled=300 // step,
    )


def warnings(issued: list[Row], model: str, episodes: list[int]) -> Row:
    first: dict[int, tuple[int, int]] = {}
    unmatched = []
    positive = []
    below = []
    for r in issued:
        t = r["t"] * 1000
        peak, cross = r["models"][model]
        if peak < 8:
            continue
        positive.append(t)
        if not (60000 < t <= 600000 and r["q"] < 8):
            continue
        below.append(t)
        onset = next((e for e in episodes if 30000 <= e - t <= 300000), None)
        if onset is None:
            unmatched.append(t)
        else:
            first.setdefault(onset, (t, t + 1000 * cross))
    clusters = [
        t // 1000
        for i, t in enumerate(unmatched)
        if i == 0 or t - unmatched[i - 1] > 30000
    ]
    matches = []
    for i, e in enumerate(episodes):
        issue = first[e][0] if e in first else None
        predicted = first[e][1] if e in first else None
        stop = episodes[i + 1] if i + 1 < len(episodes) else 901000
        response = next(
            (t - e for t in positive if e <= t <= e + 60000 and t < stop), None
        )
        matches.append(
            dict(
                onset=e,
                first=issue,
                predicted=predicted,
                accurate=predicted is not None and abs(predicted - e) <= 30000,
                reaction=response,
                censored=response is None and (e + 60000 > 900000 or stop <= e + 60000),
                reason=None
                if response is not None
                else "next_onset"
                if stop <= min(900000, e + 60000)
                else "end"
                if e + 60000 > 900000
                else "absent",
            )
        )
    return dict(false=clusters, matches=matches, alerts=below)


def opportunities(
    change: int, visible: int | None, onset: int | None, step: int
) -> Row:
    if onset is None:
        return {}
    ticks = [
        t
        for t in range(60000 + step * 1000, 600001, step * 1000)
        if change < t < onset and onset - t <= 300000
    ]
    result: Row = {}
    for name, available in (
        ("change", ticks),
        ("observable", [t for t in ticks if visible is not None and t >= visible]),
    ):
        for cost in (0, 2000):
            result[name + ("_action" if cost else "")] = [
                sum(onset - t - cost >= lead * 1000 for t in available)
                for lead in LEADS
            ]
    return result


def score(raw: Row) -> Row:
    change = raw["change"]
    stop = change + raw["duration"] + 15000
    truth = {k: landmarks(raw["twins"][k], change, stop) for k in TWINS}
    shock = truth["shock"]
    event = next((e for e in shock["episodes"] if change < e <= stop), None)
    if shock["busy"] or (
        event is not None
        and any(abs(e - event) <= 30000 for e in truth["placebo"]["episodes"])
    ):
        event = None
    records: Row = {}
    for side in TWINS:
        records[side] = {}
        for grid, issues in raw["twins"][side]["issued"].items():
            records[side][grid] = {
                m: alarms(issues, m, change, int(grid))
                | warnings(issues, m, truth[side]["episodes"])
                for m in (*MODELS, "current")
            }
            for m, row in records[side][grid].items():
                row["prefix_positives"] = sum(
                    r["models"][m][0] >= 8
                    for r in issues
                    if 60 < r["t"] <= change // 1000
                )
    opening = {
        str(step): {
            key: opportunities(change, shock["observable"], value, step)
            for key, value in dict(
                first=shock["first"],
                sustained=shock["sustained"],
                sampled=shock["sampled"],
                attributed=event,
            ).items()
        }
        for step in (5, 15)
    }
    return dict(
        seed=raw["seed"],
        kind=raw["kind"],
        profile=raw["profile"],
        change=change,
        attributed=event,
        truth=truth,
        twins=records,
        opening=opening,
    )
