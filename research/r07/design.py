"""Generate each twin once. Observer API accepts samples only."""

from dataclasses import asdict
from hashlib import sha256

from research.r05.spikes.design import FIT, TWINS, Split, pair
from tensorshift.evaluation.predictive import Row, encode
from tensorshift.research_v2.simulation import simulate
from tensorshift.research_v2.workload import Trace

from .observer import GRIDS, MODELS, observe, packed, telemetry, window

CALIBRATION = Split(1000, 17100000, 1)
VALIDATION = Split(1050, 17200000, 6)
FLOOR = 16
CEILING = 24
DELTA = 2
DRAWS = 2400
SEEDS = {"surprise": 71007, "gradual": 71006}


def config() -> Row:
    return dict(
        generator="R05 paired-ramp-step-v1, fresh seed families",
        calibration=asdict(CALIBRATION),
        validation=asdict(VALIDATION),
        final_day=1200,
        final_seed=17300000,
        profiles=["steady", "burst", "overload"],
        classes=["gradual", "surprise"],
        floor=FLOOR,
        ceiling=CEILING,
        delta_s=DELTA,
        models=MODELS,
        grids_s=GRIDS,
        warm_s=60,
        primary_end_s=600,
        drain_end_s=900,
        horizon_s=300,
        step_s=15,
        threshold=8,
        clear_s=30,
        sustained_s=1,
        reset_s=15,
        action_s=2,
        cap_s=60,
        draws=DRAWS,
        seeds=SEEDS,
        minimum_valid=2000,
        alpha=0.05,
        comparisons=2,
        informative_minimum=18,
        coverage=1,
        alarm_limits_h=[4, 1, 0.5],
        overhead_limits=[4, 4, 4, 2],
        active="fixed mock-b",
        energy_j=None,
        invoice=None,
    )


def roster(split: Split) -> list[Row]:
    return [
        dict(
            seed=split.seed + 100 * cell + i,
            day=split.day + cell * split.repeats + i,
            profile=("steady", "burst", "overload")[cell % 3],
            kind=("gradual", "surprise")[cell // 3],
        )
        for cell in range(6)
        for i in range(split.repeats)
    ]


def replay(trace: Trace) -> Row:
    jobs: list[Row] = []
    signals: list[Row] = []

    def write(channel: str, row: Row) -> None:
        if channel == "jobs":
            jobs.append(
                {
                    k: row[k]
                    for k in (
                        "case",
                        "ms",
                        "stratum",
                        "private",
                        "target",
                        "elapsed",
                        "timely",
                        "nusd",
                        "remaining",
                    )
                }
            )
        elif channel == "signals":
            signals.append({k: v for k, v in row.items() if k != "run"})
        else:
            raise ValueError("Unexpected action")

    result = simulate(trace, "reactive", FIT, ("flow-smooth-v2",), write)
    work = sha256(b"".join(map(encode, jobs))).hexdigest()
    if (
        work != result.audit["trajectory"]
        or result.audit["discretionary"]
        or len(jobs) != len(trace.jobs)
    ):
        raise ValueError("Passive ledger mismatch")
    slow = telemetry(jobs, trace.epoch, 15)
    fast = telemetry(jobs, trace.epoch, 5)
    if [asdict(b) for b in slow] != signals:
        raise ValueError("Original bucket mismatch")
    for i, b in enumerate(slow, 1):
        if window(fast[3 * i - 3 : 3 * i], trace.epoch + 15 * i, 5) != [b]:
            raise ValueError("Common bucket mismatch")
    issued = {str(s): observe(b, trace.epoch, s) for s, b in ((15, slow), (5, fast))}
    if issued["15"] != issued["5"][::3]:
        raise ValueError("Unequal common projections")
    if work != sha256(b"".join(map(encode, jobs))).hexdigest():
        raise ValueError("Observer changed the ledger")
    return dict(
        jobs=jobs,
        work=work,
        issued=issued,
        telemetry=[packed(b) for b in fast],
        input=trace.fingerprint,
    )


def family(args: tuple[Split, int, int]) -> Row:
    meta, traces = pair(*args)
    epoch = traces["shock"].epoch
    twins = {key: replay(trace) for key, trace in traces.items()}
    at = meta["change"]

    def prefix(key: str) -> bytes:
        r = twins[key]
        return encode(
            [
                [j for j in r["jobs"] if j["ms"] <= 1000 * at],
                r["telemetry"][: at // 5],
                {
                    s: [v for v in rows if v["t"] <= at]
                    for s, rows in r["issued"].items()
                },
            ]
        )

    if prefix(TWINS[0]) != prefix(TWINS[1]):
        raise ValueError("Paired prefix mismatch")
    return {
        k: meta[k]
        for k in (
            "seed",
            "day",
            "profile",
            "kind",
            "order",
            "background",
            "extra_peak_hz",
        )
    } | dict(
        epoch=epoch, change=at * 1000, duration=meta["duration"] * 1000, twins=twins
    )
