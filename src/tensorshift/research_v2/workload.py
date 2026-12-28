"""Generate exogenous traces outside the forecast and selection interfaces."""

from dataclasses import asdict, dataclass
from random import Random

from tensorshift.evaluation.predictive import (
    BUDGET,
    ERROR,
    LIMIT,
    SERVICE,
    TARGETS,
    Arrival,
    Calibration,
    Row,
    digest,
    send,
)

from .forecast import END, FLOW, STEP, WARM
from .paired import ARMS, PROFILES, REPLICATES, SEED

BASE = 1830297600  # 2028-01-01 UTC
FIT = 810001
VALIDATION = 4
MAX_JOBS = 5000
SPLITS = {
    "calibration": (0, 30, 820000),
    "validation": (30, 100, 830000),
    "final": (100, 200, 840000),
}


@dataclass(frozen=True)
class Trace:
    profile: str
    repeat: int
    seed: int
    epoch: int
    jobs: tuple[Arrival, ...]
    fingerprint: str

    def metadata(self) -> Row:
        return dict(
            profile=self.profile,
            repeat=self.repeat,
            seed=self.seed,
            epoch=self.epoch,
            arrivals_digest=self.fingerprint,
            submitted=len(self.jobs),
        )


def design() -> Row:
    return dict(
        generator="open-loop-v2",
        generator_epoch=BASE,
        profiles=PROFILES,
        split_days_and_seed=SPLITS,
        workload=dict(
            duration_s=END,
            step_s=STEP,
            warmup_s=WARM,
            horizon_s=300,
            base_hz=1,
            burst_onset_s=[240, 450],
            burst_hz=[3.2, 4.8],
            burst_length_s=[45, 90],
            shoulder=[75, 1.65],
            spike=[720, 750, 5],
            sustained_onset_s=[180, 330],
            sustained_hz=2.4,
            private=0.2,
            single=0.5,
            max_jobs=MAX_JOBS,
        ),
        calibration_seed=FIT,
        validation_repeats=VALIDATION,
        final_repeats_range=[12, 16],
        bootstrap=dict(replicates=REPLICATES, policy=SEED, forecast=84042),
        targets=[asdict(t) for t in TARGETS],
        job_cap=LIMIT,
        run_cap=BUDGET,
        service_ms=SERVICE,
        errors_percent=ERROR,
        arms=ARMS,
        flow_candidates=FLOW,
        scope="simulation only",
        missing="exclude incomplete target, fail incomplete policy evidence",
        primary="v2 minus reactive, equal profile mass before ratios, R03 gates",
        selection="validation episode utility, smooth first on ties",
        invoice=None,
        energy_j=None,
    )


def calibrate() -> Calibration:
    rng = Random(FIT)
    fit: Calibration = {}
    for s in ("single", "multi"):
        cases = [
            Arrival(
                f"R04-C-{s}-{i}",
                i * 1000,
                s,
                "allowed",
                rng.randint(1, 100000),
                rng.randrange(100),
            )
            for i in range(1000)
        ]
        for t in TARGETS:
            name = t.target_id
            fit[name, s] = (
                len(cases),
                sum(send(c, t, SERVICE[name], "R04-fit-" + name)[1] for c in cases),
            )
    return fit


def _segments(profile: str, rng: Random) -> list[tuple[int, int, float]]:
    if profile == "burst":
        onset = rng.randint(240, 450)
        stop = onset + rng.randint(45, 90)
        return [
            (0, onset - 75, 1),
            (onset - 75, onset, 1.65),
            (onset, stop, rng.randint(32, 48) / 10),
            (stop, 720, 1),
            (720, 750, 5),
            (750, END, 1),
        ]
    if profile == "overload":
        onset = rng.randint(180, 330)
        return [(0, onset, 1), (onset, END, 2.4)]
    return [(0, END, 1)]


def _generate(phase: str, n: int) -> list[Trace]:
    start, stop, base = SPLITS[phase]
    traces = []
    for index, profile in enumerate(PROFILES):
        for repeat in range(n):
            seed = base + 100 * index + repeat
            day = 1 + index if phase == "calibration" else start + 25 * index + repeat
            if day >= stop:
                raise ValueError("Trace outside split")
            rng = Random(seed)
            jobs: list[Arrival] = []
            for begin, end, rate in _segments(profile, rng):
                t = float(begin)
                while (t := t + rng.expovariate(rate)) < end:
                    if len(jobs) >= MAX_JOBS:
                        raise ValueError("Compute budget exceeded")
                    jobs.append(
                        Arrival(
                            f"R04-{seed}-{len(jobs)}",
                            int(t * 1000) + 1,
                            rng.choice(("single", "multi")),
                            "local_only" if rng.randrange(5) == 0 else "allowed",
                            rng.randint(1, 100000),
                            rng.randrange(100),
                        )
                    )
            traces.append(
                Trace(
                    profile, repeat, seed, BASE + day * 86400, tuple(jobs), digest(jobs)
                )
            )
    return traces


def development() -> tuple[list[Trace], list[Trace]]:
    return _generate("calibration", 1), _generate("validation", VALIDATION)


def held_out(n: int) -> list[Trace]:
    if not 12 <= n <= 16:
        raise ValueError("Invalid frozen size")
    return _generate("final", n)
