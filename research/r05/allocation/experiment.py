"""Validation consumes only development schedules. Evaluation uses the frozen decision."""

import gzip
from collections.abc import Iterable
from math import ceil
from pathlib import Path
from statistics import stdev

from tensorshift.evaluation.predictive import Row, encode
from tensorshift.research_v2.paired import PROFILES
from tensorshift.research_v2.workload import Trace

from .design import (
    ARMS,
    CEILING,
    DEV,
    FLOOR,
    MIN_CHANGED,
    MIN_EFFECT,
    MIN_SWAPPED,
    PAIRS,
    WAITS,
    calibrate,
    development,
    held_out,
    prior,
)
from .metrics import Index, evaluate, funnel, match, pooled, summarize
from .scheduler import simulate


def _size(rows: list[Row]) -> Row:
    sd = {p: stdev(r["delta"] for r in rows if r["profile"] == p) for p in PROFILES}
    per_repeat = sum(r["swaps"] for r in rows) / DEV
    informative = sum(r["swaps"] > 0 for r in rows) / DEV
    required = dict(
        variation=ceil((1.96 * max(sd.values()) / MIN_EFFECT) ** 2),
        informative=ceil(MIN_SWAPPED / informative) if informative else None,
        discordant=ceil(MIN_CHANGED / (0.03 * per_repeat)) if per_repeat else None,
    )
    n = min(
        CEILING,
        max(FLOOR, max(x if x is not None else CEILING for x in required.values())),
    )
    return dict(
        sd=sd,
        swaps_per_repeat=per_repeat,
        informative_per_repeat=informative,
        required=required,
        expected_changes=0.03 * per_repeat * n,
        repeats_per_profile=n,
    )


def validate(output: Path) -> Row:
    calibration = calibrate()
    gain = calibration["marginal_gain"]
    fit = prior()
    traces = list(development())
    index: Index = {}
    results: list[Row] = []
    draw = {p: list(range(DEV)) for p in PROFILES}
    immediate_p95 = 0
    for wait in WAITS:
        paired = []
        for t in traces:
            control = simulate(t, "wait", wait, fit, gain)
            swap = simulate(t, "swap", wait, fit, gain)
            diagnostics = match(control, swap)
            for a, events in (("wait", control), ("swap", swap)):
                index[t.profile, t.repeat, a, "all"] = summarize(events)["all"]
            delta = (
                index[t.profile, t.repeat, "swap", "all"]["timely"]
                - index[t.profile, t.repeat, "wait", "all"]["timely"]
            ) / len(control)
            paired.append(dict(**t.metadata(), **diagnostics, delta=delta))
        if not wait:
            immediate_p95 = pooled(index, draw, PROFILES, "wait")["p95_ms"]
        summary = pooled(index, draw, PROFILES, "swap", raw=True)
        results.append(
            dict(
                wait_ms=wait,
                overall=summary,
                swaps=sum(r["swaps"] for r in paired),
                pairs=paired,
            )
        )
    valid = [r for r in results if r["overall"]["p95_ms"] <= 1.2 * immediate_p95]
    selected = max(valid, key=lambda r: (r["swaps"], -r["wait_ms"]))
    transfer = [
        match(
            simulate(t, "v2_wait", selected["wait_ms"], fit, gain),
            simulate(t, "v2_swap", selected["wait_ms"], fit, gain),
        )
        for t in traces
    ]
    if any(
        row[key]
        for row in [*transfer, *(r for result in results for r in result["pairs"])]
        for key in (
            "slot_mismatches",
            "delta_nusd",
            "denial_changes",
            "private_changes",
        )
    ):
        raise ValueError("Mismatched validation slots")
    (output / "traces.json").write_bytes(
        encode(dict(reactive=results, v2_selected=transfer))
    )
    return dict(
        wait_ms=selected["wait_ms"],
        calibration=calibration,
        immediate_p95_ms=immediate_p95,
        size=_size(selected["pairs"]),
        choices=[{k: v for k, v in r.items() if k != "pairs"} for r in results],
    )


def run(
    output: Path, traces: Iterable[Trace], wait: int, gain: float, n: int, draws: int
) -> Row:
    """Shared evaluation engine also used with tiny development fixtures in tests."""
    fit = prior()
    index: Index = {}
    schedule = []
    with (
        (output / "events.jsonl.gz").open("xb") as file,
        gzip.GzipFile(
            filename="", mode="wb", fileobj=file, mtime=0, compresslevel=3
        ) as stream,
    ):
        for t in traces:
            offset = t.repeat % len(ARMS)
            order = ARMS[offset:] + ARMS[:offset]
            arms = {}
            for arm in order:
                delay = wait if arm in ("wait", "swap", "v2_wait", "v2_swap") else 0
                events = simulate(t, arm, delay, fit, gain)
                arms[arm] = events
                for event in events:
                    stream.write(encode(event))
                for s, row in summarize(events).items():
                    index[t.profile, t.repeat, arm, s] = row
            matches = {b: match(arms[a], arms[b]) for a, b in PAIRS}
            schedule.append(dict(**t.metadata(), arms=order, matches=matches))
    (output / "data.json").write_bytes(
        encode(dict(wait_ms=wait, repeats=n, gain=gain, traces=schedule))
    )
    pairs = funnel(schedule)
    result = evaluate(index, n, pairs, draws)
    quality = result["effects"]["mix"]["swap-wait"]["timely_rate"]
    lower, upper = quality["ci95"]
    decision = result["gates"]["fixed_spend"]["decision"]
    export = dict(
        baseline=f"Reactive at the same {wait} ms maximum wait without swaps",
        effect=quality["estimate"] * 100,
        lower=None if lower is None else lower * 100,
        upper=None if upper is None else upper * 100,
        unit="percentage_points",
        decision=decision,
        limitations=f"Simulated timely verified rate. {pairs['mix']['swap']['changed']} discordant jobs. "
        f"Complete policy savings vs immediate Reactive: {result['gates']['savings']['decision']}. No physical or energy claim.",
    )
    return dict(
        **result,
        pairs=pairs,
        wait_ms=wait,
        repeats=n,
        draws=draws,
        energy_j=None,
        external_sends=0,
        export=export,
    )


def final(output: Path, selection: Row) -> Row:
    from .design import DRAWS
    from .report import render

    n = selection["size"]["repeats_per_profile"]
    wait = selection["wait_ms"]
    gain = selection["calibration"]["marginal_gain"]
    summary = run(output, held_out(n), wait, gain, n, DRAWS)
    (output / "report.md").write_text(render(summary, selection))
    return summary
