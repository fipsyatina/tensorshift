"""Paired open-loop trajectories. Generation tags stay outside the forecasters."""

from dataclasses import dataclass
from random import Random

from tensorshift.evaluation.predictive import Arrival, Row, digest
from tensorshift.forecasting.estimator import ESTIMATORS
from tensorshift.research_v2.forecast import END, FLOW, LAST, STEP, WARM
from tensorshift.research_v2.workload import BASE, Trace

CLASSES = ("gradual", "surprise")
PROFILES = ("steady", "burst", "overload")
TWINS = ("shock", "placebo")
CONTROLS = (*ESTIMATORS, FLOW[0])
PRIMARY = (FLOW[0], ESTIMATORS[1])
GRID = tuple(range(WARM, LAST + 1, STEP))
ISSUES = tuple(range(WARM, END, STEP))
BOOTSTRAP = 2400
DRAWS_MIN = 2000
SEEDS = dict(gradual=9800001, surprise=9800002)
# R04 freeze.json calibration, 1,000 observations per target and stratum.
WINS = dict(mac=(983, 959), gpu=(995, 980), api=(995, 986))
FIT = {
    (device, side): (1000, counts[i])
    for device, counts in WINS.items()
    for i, side in enumerate(("single", "multi"))
}
VARIANTS = {
    f"dual-{short}-{long}-{threshold}": (short, long, threshold)
    for short, long in ((1, 3), (2, 4))
    for threshold in (2, 4)
}


@dataclass(frozen=True)
class Split:
    day: int
    seed: int
    repeats: int


CALIBRATION = Split(500, 9500000, 1)
VALIDATION = Split(510, 9600000, 4)


def config() -> Row:
    return dict(
        generator="paired-ramp-step-v1",
        epoch=BASE,
        split_days=[500, 510, 600],
        split_seeds=[9500000, 9600000, 9700000],
        classes=CLASSES,
        profiles=PROFILES,
        twins=TWINS,
        reactive_wins=WINS,
        model_versions=CONTROLS,
        candidates=VARIANTS,
        change_s=[285, 445],
        gradual_duration_s=[105, 150],
        surprise_duration_s=[45, 90],
        added_peak_tenths_hz=[24, 36],
        horizon_s=300,
        grid_s=STEP,
        warmup_s=WARM,
        primary_last_s=LAST,
        offered_through_s=END,
        max_offers=5000,
        validation_repeats=4,
        final_repeats=[12, 20],
        boot_seeds=SEEDS,
        draws=BOOTSTRAP,
        min_valid_draws=DRAWS_MIN,
        min_events=18,
        min_discordant=4,
        family_alpha=0.05,
        comparisons=4,
        minimum_gain_pp=5,
        max_false_h=4,
        max_excess_h=1,
        active="fixed mock-b",
        energy_j=None,
        invoice=None,
    )


def _arrivals(
    seed: int, stream: str, segments: list[tuple[int, int, float]], ramp: bool = False
) -> list[Arrival]:
    times = Random(f"S5-{seed}-{stream}-times")
    mix = Random(f"S5-{seed}-{stream}-mix")
    thinning = Random(f"S5-{seed}-{stream}-thin")
    samples: list[Arrival] = []
    for start, stop, rate in segments:
        t = float(start)
        while (t := t + times.expovariate(rate)) < stop:
            if ramp and thinning.random() > (t - start) / (0.8 * (stop - start)):
                continue
            samples.append(
                Arrival(
                    f"S5-{seed}-{stream}-{len(samples)}",
                    int(t * 1000) + 1,
                    mix.choice(("single", "multi")),
                    "local_only" if mix.randrange(5) == 0 else "allowed",
                    mix.randint(1, 100000),
                    mix.randrange(100),
                )
            )
    return samples


def pair(split: Split, cell: int, repeat: int) -> tuple[Row, dict[str, Trace]]:
    if not (0 <= repeat < split.repeats and 0 <= cell < 6):
        raise ValueError("Invalid pair")
    profile = PROFILES[cell % 3]
    kind = CLASSES[cell // 3]
    seed = split.seed + 100 * cell + repeat
    day = split.day + cell * split.repeats + repeat
    when = Random(f"S5-{seed}-change").randint(285, 445)
    duration = Random(f"S5-{seed}-duration").randint(
        *((105, 150) if kind == "gradual" else (45, 90))
    )
    amplitude = Random(f"S5-{seed}-peak").randint(24, 36) / 10
    schedule = Random(f"S5-{seed}-schedule")
    segments = [(0, END, 1.0)]
    if profile == "burst":
        begin = schedule.randint(90, 140)
        segments = [(0, begin, 1.0), (begin, begin + 60, 4.0), (begin + 60, END, 1.0)]
    if profile == "overload":
        begin = schedule.randint(360, 540)
        segments = [(0, begin, 1.0), (begin, END, 2.4)]
    background = _arrivals(seed, "b", segments)
    added = _arrivals(
        seed, "x", [(when, when + duration, amplitude)], kind == "gradual"
    )
    if len(background) + len(added) > 5000:
        raise ValueError("Trace ceiling exceeded")
    traces = {}
    for twin in TWINS[:: (-1 if repeat % 2 else 1)]:
        offers = background + added if twin == "shock" else background
        jobs = tuple(sorted(offers, key=lambda j: (j.at_ms, j.case_id)))
        traces[twin] = Trace(
            profile, repeat, seed, BASE + day * 86400, jobs, digest(list(jobs))
        )
    return dict(
        day=day,
        seed=seed,
        kind=kind,
        profile=profile,
        repeat=repeat,
        change=when,
        duration=duration,
        extra_peak_hz=amplitude,
        background=segments,
        order=list(traces),
        traces={t: x.metadata() for t, x in traces.items()},
    ), traces
