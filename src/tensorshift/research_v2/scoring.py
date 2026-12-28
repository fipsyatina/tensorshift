"""Forecast errors are descriptive. Resample whole traces for warning contrasts."""

from collections import Counter
from random import Random
from statistics import fmean

from tensorshift.evaluation.predictive import CONTEXT, Row
from tensorshift.forecasting.estimator import ESTIMATORS, HORIZON
from tensorshift.forecasting.score import METRICS, summary

from .forecast import END, FLOW, LAST, STEP, WARM
from .paired import PROFILES, REPLICATES
from .simulation import Result
from .workload import Trace

GRID = tuple(range(WARM, LAST + 1, STEP))
EXPOSURE = len(GRID) * STEP / 3600
SEED = 84042


def episodes(queue: tuple[int | None, ...], rows: list[Row]) -> Row:
    """One match per clear-to-breach onset. Missing issues do not erase events."""
    origins = {r["origin"]: r for r in rows}
    if set(origins) != set(GRID) or len(rows) != len(GRID) or len(queue) < END // STEP:
        raise ValueError("Incomplete primary grid")
    onsets = []
    unknown = 0
    for i in range(4, END // STEP):
        t = (i + 1) * STEP
        if not any(30 <= t - o <= HORIZON for o in GRID):
            continue
        if None in queue[i - 4 : i + 1]:
            unknown += 1
        elif (queue[i] or 0) >= CONTEXT.queue_limit and all(
            (v or 0) < CONTEXT.queue_limit for v in queue[i - 4 : i]
        ):
            onsets.append(t)
    warned: dict[int, int] = {}
    unmatched = []
    missing = 0
    for o in GRID:
        r = origins[o]
        if not r["eligible"]["queue"] or r["current"] is None:
            missing += 1
            continue
        if (
            r["current"] >= CONTEXT.queue_limit
            or r["predicted_breach_s"]["queue"] is None
        ):
            continue
        match = next((t for t in onsets if 30 <= t - o <= HORIZON), None)
        if match is None:
            unmatched.append(o)
        else:
            warned.setdefault(match, match - o)
    false = sum(i == 0 or o - unmatched[i - 1] > 30 for i, o in enumerate(unmatched))
    leads = list(warned.values())
    return dict(
        events=len(onsets),
        hits=len(leads),
        misses=len(onsets) - len(leads),
        false_alarms=false,
        leads_s=leads,
        missing=missing,
        unknown_onset_samples=unknown,
        score=len(leads) - false / 4 + sum(leads) / 1200 - 2 * missing,
        onsets_s=onsets,
        warnings=[(t, t - lead) for t, lead in warned.items()],
        spike_hits=sum(720 < t <= 750 for t in warned),
        spike_events=sum(720 < t <= 750 for t in onsets),
    )


def _aggregate(rows: list[Row]) -> Row:
    keys = (
        "events",
        "hits",
        "misses",
        "false_alarms",
        "missing",
        "unknown_onset_samples",
        "spike_hits",
        "spike_events",
    )
    out = {k: sum(r[k] for r in rows) for k in keys}
    leads = [t for r in rows for t in r["leads_s"]]
    return dict(
        **out,
        traces=len(rows),
        exposure_hours=EXPOSURE * len(rows),
        false_per_hour=out["false_alarms"] / (EXPOSURE * len(rows)),
        mean_lead_s=fmean(leads) if leads else None,
        score=(
            1200 * out["hits"]
            - 300 * out["false_alarms"]
            + sum(leads)
            - 2400 * out["missing"]
        )
        / 1200,
        recall=out["hits"] / out["events"] if out["events"] else None,
    )


def _windows(data: dict[str, list[Row]]) -> Row:
    report: Row = {}
    common = {
        k: set.intersection(
            *(
                {(r["run"], r["origin"]) for r in rows if r["eligible"][k]}
                for rows in data.values()
            )
        )
        for k in METRICS
    }
    for model, rows in data.items():
        scores = summary(rows)
        for k in METRICS:
            errors = [
                r["signed_errors"][k]
                for r in rows
                if (r["run"], r["origin"]) in common[k]
            ]
            scores[k]["matched"] = dict(
                n=len(errors),
                mae=fmean(map(abs, errors)) if errors else None,
                bias=fmean(errors) if errors else None,
            )
        report[model] = dict(
            metrics=scores,
            abstentions=dict(Counter(r["abstention"] for r in rows if r["abstention"])),
            current=summary(
                [r for r in rows if r["current"] is not None and r["current"] >= 8]
            )["queue"],
            clear=summary(
                [r for r in rows if r["current"] is not None and r["current"] < 8]
            )["queue"],
        )
    return report


def _intervals(table: dict[str, list[Row]], model: str) -> Row:
    rng = Random(SEED)
    values: dict[str, dict[str, list[float]]] = {
        m: {"score": [], "hits": [], "false_alarms": []} for m in ESTIMATORS
    }
    for _ in range(REPLICATES):
        draw = [r for p in PROFILES for r in rng.choices(table[p], k=len(table[p]))]
        for m, fields in values.items():
            for k, samples in fields.items():
                samples.append(sum(r[model][k] - r[m][k] for r in draw))
    return {
        m: {k: [sorted(s)[49], sorted(s)[1949]] for k, s in fields.items()}
        for m, fields in values.items()
    }


def passive_report(samples: list[tuple[Trace, Result]], models: tuple[str, ...]) -> Row:
    table: dict[str, list[Row]] = {p: [] for p in PROFILES}
    by_period: Row = {
        period: {m: [] for m in models} for period in ("primary", "drain")
    }
    for trace, result in samples:
        entry: Row = dict(seed=trace.seed)
        for model in models:
            rows = [r for r in result.outcomes if r["estimator"] == model]
            if any(r["intervened"] for r in rows):
                raise ValueError("Passive allocation changed")
            for r in rows:
                by_period[r["period"]][model].append(r)
            entry[model] = episodes(
                result.queue, [r for r in rows if r["period"] == "primary"]
            )
            if trace.profile != "burst":
                entry[model].update(spike_hits=0, spike_events=0)
        table[trace.profile].append(entry)
    by_group = table | {"all": [r for p in PROFILES for r in table[p]]}
    aggregates = {
        p: {m: _aggregate([r[m] for r in group]) for m in models}
        for p, group in by_group.items()
    }
    return dict(
        windows={k: _windows(data) for k, data in by_period.items()},
        episodes=aggregates,
        traces=table,
        paired_ci95={m: _intervals(table, m) for m in models if m in FLOW},
        seed=SEED,
        replicates=REPLICATES,
    )


def select(validation: Row) -> str:
    """Only receives passive validation summaries, never a case or future schedule."""
    scores = validation["episodes"]["all"]
    return max(FLOW, key=lambda m: scores[m]["score"])
