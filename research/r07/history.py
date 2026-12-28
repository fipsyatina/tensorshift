"""Read-only R05 compatibility checks. No generator, dispatch or fitting."""

import argparse
import gzip
import json
from collections import Counter, defaultdict, deque
from dataclasses import asdict
from pathlib import Path
from random import Random
from statistics import median

from research.r05.spikes.forecast import forecast
from research.r05.study import digest, encode, put, verify
from research.r07.observer import telemetry, window
from tensorshift.evaluation.predictive import CONTEXT, Row
from tensorshift.forecasting.estimator import Signal
from tensorshift.research_v2.forecast import Bucket

PINS = {
    "allocation": "91ecedb73c7968678ec0024952bd9123115f839cb1254c16bc9b3c02900c6ee8",
    "spikes": "c95172d6994eae528816fddffb5281a156c5ec2179a5e37d3b24f40f39536165",
}
MODELS = ("persistence-v1", "trend-v1", "flow-smooth-v2", "dual-2-4-4")
type Interval = tuple[int, int]


def check(ok: bool, label: str) -> None:
    if not ok:
        raise ValueError(f"R05 mismatch: {label}")


def preflight(root: Path) -> None:
    for name, pin in PINS.items():
        check(digest(root / name / "manifest.json") == pin, name)
        verify(name, root / name, reproduce=True)


def allocation(folder: Path) -> Row:
    """Compare equal-wait slots, then reassociate verdicts by order identity."""
    grouped: dict[str, list[tuple[int, int]]] = defaultdict(list)
    swaps = gains = losses = 0
    design = json.loads((folder / "data.json").read_bytes())
    with gzip.open(folder / "events.jsonl.gz", "rb") as source:
        for trace in design["traces"]:
            n = trace["submitted"]
            arms = {}
            for arm in trace["arms"]:
                lines = [source.readline() for _ in range(n)]
                if arm in ("wait", "swap"):
                    arms[arm] = list(map(json.loads, lines))
            delta = 0
            before, after = arms["wait"], arms["swap"]
            for i, (job, other) in enumerate(zip(before, after, strict=True)):
                check(
                    all(
                        job[k] == other[k]
                        for k in (
                            "seed",
                            "slot",
                            "target",
                            "flush",
                            "start",
                            "end",
                            "nusd",
                            "remaining",
                        )
                    ),
                    "paired allocation",
                )
                j = other["order"]
                check(job["order"] == i and after[j]["order"] == i, "swap cycle")
                swaps += j > i
                diff = int(after[j]["timely"]) - int(job["timely"])
                if diff:
                    check(
                        job["stratum"] == ("multi" if diff > 0 else "single"),
                        "gain or loss",
                    )
                    gains += diff > 0
                    losses += diff < 0
                delta += diff
            grouped[trace["profile"]].append((n, delta))
        check(not source.read(1), "extra allocation rows")

    def effect(groups: list[list[tuple[int, int]]]) -> float:
        return (
            100
            * sum(
                sum(d for _, d in group) / sum(n for n, _ in group) for group in groups
            )
            / len(groups)
        )

    rng = Random(5400000)
    groups = list(grouped.values())
    draws = sorted(
        effect([rng.choices(g, k=len(g)) for g in groups]) for _ in range(2000)
    )
    point, lo, hi = effect(groups), draws[49], draws[1949]
    export = json.loads((folder / "export.json").read_bytes())
    check(
        all(
            abs(export[k] - v) < 1e-10
            for k, v in zip(("effect", "lower", "upper"), (point, lo, hi), strict=True)
        ),
        "allocation interval",
    )
    return dict(
        swaps=swaps,
        multi_gains=gains,
        single_losses=losses,
        effect_pp=point,
        ci95_pp=[lo, hi],
        draws=len(draws),
    )


def breaches(jobs: list[Row]) -> list[Interval]:
    """Net all changes within one millisecond before testing nine outstanding."""
    delta: Counter[int] = Counter()
    for j in jobs:
        if j["target"] == "mac":
            delta[j["ms"]] += 1
            delta[j["ms"] + j["elapsed"]] -= 1
    active = start = 0
    spans = []
    for t, count in sorted(delta.items()):
        if active < 9 <= active + count:
            start = t
        elif active >= 9 > active + count:
            spans.append((start, t))
        active += count
        check(active >= 0, "negative outstanding")
    check(active == 0, "incomplete drain")
    return spans


def surge(jobs: list[Row], change: int) -> int | None:
    """First upward crossing after the change. Count every offered job once."""
    window: deque[int] = deque()
    for t, n in sorted(Counter(int(j["ms"]) for j in jobs).items()):
        while window and t - window[0] >= 5000:
            window.popleft()
        if t > change and len(window) < 12 <= len(window) + n:
            return t
        window.extend([t] * n)
    return None


def buckets(jobs: list[Row], epoch: int) -> list[Bucket]:
    """Build absolute 15-second buckets without consulting any saved features."""
    offers: dict[int, list[Row]] = defaultdict(list)
    finishes: Counter[int] = Counter()
    for job in jobs:
        offers[(job["ms"] + 14999) // 15000].append(job)
        if job["target"] == "mac":
            finishes[(job["ms"] + job["elapsed"] + 14999) // 15000] += 1
    result = []
    outstanding = 0
    for i in range(1, 81):
        rows = offers[i]
        counts = Counter(j["target"] for j in rows)
        outstanding += counts["mac"] - finishes[i]
        now = epoch + 15 * i
        signal = Signal(
            now,
            now,
            max(0, outstanding - 1),
            (12 - outstanding) * 2**29,
            counts["mac"],
            finishes[i],
            counts["mac"] * 1_000_000,
            550,
            CONTEXT,
        )
        result.append(
            Bucket(
                signal,
                len(rows),
                sum(j["remaining"] + j["nusd"] >= 1_000_000 for j in rows),
                sum(j["private"] for j in rows),
                counts[None],
                counts["gpu"] + counts["api"],
            )
        )
    return result


def replay(twin: Row, epoch: int) -> tuple[dict[int, int], list[int]]:
    history = buckets(twin["jobs"], epoch)
    check([asdict(b) for b in history] == twin["signals"], "bucket reconstruction")
    fine = telemetry(twin["jobs"], epoch, 5)
    coarse = telemetry(twin["jobs"], epoch, 15)
    queue = {i * 15: int(b.signal.queue or 0) for i, b in enumerate(history, 1)}
    # Four preceding clear samples. At least one issue in [60,600] with 30–300 s lead.
    onsets = [
        t
        for t in range(90, 901, 15)
        if queue[t] >= 8 and max(queue[s] for s in range(t - 60, t, 15)) < 8
    ]
    saved = {(r["origin"], r["model"]): r for r in twin["issued"]}
    check(len(saved) == len(twin["issued"]) == 56 * 4, "forecast roster")
    for t in range(60, 900, 15):
        reference = history[t // 15 - 4 : t // 15]
        for raw, step in ((fine, 5), (coarse, 15)):
            check(
                list(window(raw, epoch + t, step)) == reference, "observer aggregation"
            )
        for model in MODELS:
            f = forecast(reference, epoch + t, model)
            check(
                saved[t, model]
                == dict(
                    origin=t,
                    model=model,
                    id=f.forecast_id,
                    reason=f.reason,
                    feature_times=[[s.observed_at, s.available_at] for s in f.features],
                    peak=f.peak_queue,
                    memory=f.min_headroom_bytes,
                    nusd=f.spend_nusd,
                    delay=f.latency_ms,
                    cross=f.queue_breach_s,
                    low=f.memory_breach_s,
                ),
                "forecast replay",
            )
    return queue, onsets


def matches(
    twin: Row, queue: dict[int, int], onsets: list[int], model: str
) -> tuple[list[int], int]:
    first: dict[int, int | None] = {}
    last_unmatched = -999
    clusters = 0
    for r in twin["issued"]:
        t = r["origin"]
        if (
            r["model"] != model
            or t > 600
            or queue[t] >= 8
            or r["reason"]
            or r["peak"] < 8
        ):
            continue
        onset = next((x for x in onsets if t + 30 <= x <= t + 300), None)
        if onset is None:
            clusters += t - last_unmatched > 30
            last_unmatched = t
        elif onset not in first:
            first[onset] = t + r["cross"] if r["cross"] is not None else None
    return [t for t, p in first.items() if p is not None and abs(p - t) <= 30], clusters


def openings(rows: list[Row], step: int, anchor: str, target: str, minimum: int) -> Row:
    counts = []
    for row in rows:
        onset = row[target]
        start = row[anchor]
        if onset is None or start is None:
            counts.append(0)
            continue
        counts.append(
            sum(
                start <= t and row["change"] < t and minimum <= onset - t <= 300000
                for t in range(60000, 600001, 1000 * step)
            )
        )
    return dict(families=sum(n > 0 for n in counts), ticks=sum(counts))


def timeline(meta: Row, twins: Row, spans: list[Interval], onset: int) -> Row:
    change = 1000 * meta["change"]
    cutoff = change + 1000 * (meta["duration"] + 15)
    jobs = twins["shock"]["jobs"]
    check(not any(a <= change < b for a, b in spans), "busy at change")
    within = [(a, b) for a, b in spans if change < a <= cutoff]
    first, end = within[0]
    sampled = 1000 * onset
    check(
        first <= sampled and any(a <= sampled < b for a, b in within), "sampled onset"
    )
    before = {b for a, b in spans if b <= change}
    cleared = max(before, default=0)
    sustained = fresh = None
    for a, b in within:
        if b - a >= 1000:
            if sustained is None:
                sustained = a
            if fresh is None and a - cleared >= 30000:
                fresh = a
        cleared = b
    return dict(
        seed=meta["seed"],
        change=change,
        cutoff=cutoff,
        added=min(j["ms"] for j in jobs if "-x-" in j["case"]),
        observable=surge(jobs, change),
        placebo_observable=surge(twins["placebo"]["jobs"], change),
        first=first,
        end=end,
        sampled=sampled,
        sustained=sustained,
        sustained_after_clear=fresh,
        spans=within,
    )


def spikes(folder: Path) -> Row:
    design = json.loads((folder / "data.json").read_bytes())
    saved = json.loads((folder / "matches.json").read_bytes())
    results: dict[str, Row] = {}
    examples: list[Row] = []
    lengths: list[int] = []
    samples = issues = 0
    seen: set[int] = set()
    with gzip.open(folder / "events.jsonl.gz", "rb") as stream:
        for record, meta, labels in zip(
            map(json.loads, stream), design, saved, strict=True
        ):
            check(record["seed"] == meta["seed"] == labels["seed"], "family")
            check(meta["seed"] not in seen, "duplicate family")
            seen.add(meta["seed"])
            kind = meta["kind"]
            row = results.setdefault(
                kind, dict(pairs=0, onsets=0, accurate=Counter(), clusters=Counter())
            )
            row["pairs"] += 1
            twins = record["twins"]
            queues = {}
            onsets = {}
            intervals = {}
            for side, twin in twins.items():
                intervals[side] = breaches(twin["jobs"])
                lengths.extend(b - a for a, b in intervals[side])
                queues[side], onsets[side] = replay(twin, meta["traces"][side]["epoch"])
                samples += len(twin["signals"])
                issues += len(twin["issued"])
            change = meta["change"]
            first = next(
                (
                    x
                    for x in onsets["shock"]
                    if change < x <= change + meta["duration"] + 15
                ),
                None,
            )
            if first is not None and (
                any(abs(first - y) <= 30 for y in onsets["placebo"])
                or any(
                    queues["shock"][t] >= 8
                    for t in range(change // 15 * 15, change // 15 * 15 - 60, -15)
                )
            ):
                first = None
            check(labels["attributed"] == first, "episode attribution")
            row["onsets"] += first is not None
            if kind == "surprise" and first is not None:
                examples.append(timeline(meta, twins, intervals["shock"], first))
            for side, twin in twins.items():
                for model in MODELS:
                    timed, count = matches(twin, queues[side], onsets[side], model)
                    row["clusters"][model] += count
                    if side == "shock":
                        row["accurate"][model] += first in timed
    check(len(seen) == 120 and len(examples) == 56, "archived family count")
    summary = json.loads((folder / "summary.json").read_bytes())["classes"]
    for kind, row in results.items():
        row["exposure_s"] = row["pairs"] * 2 * 37 * 15
        row["false_h"] = {
            m: row["clusters"][m] * 3600 / row["exposure_s"] for m in MODELS
        }
        for m in MODELS:
            metric = summary[kind]["metrics"]
            check(
                row["onsets"] == metric["attributed"][m]["events"]
                and row["accurate"][m] == metric["attributed"][m]["accurate"]
                and row["clusters"][m]
                == sum(metric[s][m]["false_clusters"] for s in ("shock", "placebo")),
                "archived timing or clusters",
            )
    delays = [r["first"] - r["change"] for r in examples]
    durations = [r["end"] - r["first"] for r in examples]
    support = {
        key: sum(r[key] is not None for r in examples)
        for key in ("observable", "sustained", "sustained_after_clear")
    }
    windows = {
        anchor: {
            target: {
                str(step): {
                    "any": openings(examples, step, anchor, target, 1),
                    "30s": openings(examples, step, anchor, target, 30000),
                }
                for step in (15, 5, 1)
            }
            for target in ("first", "sampled", "sustained", "sustained_after_clear")
        }
        for anchor in ("change", "added", "observable")
    }
    return dict(
        samples=samples,
        issues=issues,
        classes=results,
        breaches=len(lengths),
        max_breach_ms=max(lengths),
        sustained_1s=sum(n >= 1000 for n in lengths),
        sustained_15s=sum(n >= 15000 for n in lengths),
        min_median_max_first_delay_ms=[min(delays), median(delays), max(delays)],
        min_median_max_first_duration_ms=[
            min(durations),
            median(durations),
            max(durations),
        ],
        sampled_in_first=sum(r["sampled"] < r["end"] for r in examples),
        sustained_first=sum(n >= 1000 for n in durations),
        support=support,
        openings=windows,
        timelines_ms=examples,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    preflight(args.archive)
    args.output.mkdir(parents=True, exist_ok=False)
    result = dict(
        manifests=PINS,
        allocation=allocation(args.archive / "allocation"),
        spikes=spikes(args.archive / "spikes"),
    )
    put(args.output / "history.json", encode(result))
    print(
        "R05 event and forecast replay matched", result["spikes"]["issues"], "forecasts"
    )


if __name__ == "__main__":
    main()
