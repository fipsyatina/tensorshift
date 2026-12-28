"""Fresh virtual days, independent streams, immutable R04 economics."""

from collections.abc import Iterator
from dataclasses import dataclass
from random import Random

from tensorshift.evaluation.predictive import (
    BUDGET,
    CATALOG,
    LIMIT,
    SERVICE,
    Arrival,
    Calibration,
    Row,
    digest,
    send,
)
from tensorshift.orders import PARSER_VERSION, classify
from tensorshift.research_v2.paired import PROFILES
from tensorshift.research_v2.study import POLICY
from tensorshift.research_v2.workload import BASE, MAX_JOBS, Trace, _segments, design

from ..study import check_r04, read

WAITS = (0, 50, 100, 250)
ARMS = (
    "reactive",
    "wait",
    "swap",
    "v2",
    "v2_wait",
    "v2_swap",
    "disabled",
    "local",
    "api_only",
)
PAIRS = (("wait", "swap"), ("v2_wait", "v2_swap"))
ITEMS = ("single", "multi")
DEV = 4
FLOOR, CEILING = 12, 20
DRAWS, SEED = 2_000, 5_400_000
MIN_SWAPPED, MIN_CHANGED = 12, 20
MIN_EFFECT = 0.0002
N_CAL = 4_000
FLOW_MODEL = "flow-smooth-v2"


def prior() -> Calibration:
    check_r04()
    lock = read(POLICY / "freeze.json")
    if lock["model"] != FLOW_MODEL:
        raise ValueError("Unexpected R04 flow")
    return {
        (k, s): tuple(lock["calibration"][k + "-" + s]) for k in CATALOG for s in ITEMS
    }


def config() -> Row:
    old = design()
    return dict(
        name="allocation",
        generator="allocation-v1",
        epoch=BASE,
        calibration=[220, 5100000, N_CAL],
        validation=[230, 5200000, DEV],
        final=[310, 5300000, FLOOR, CEILING],
        profiles=PROFILES,
        waits_ms=WAITS,
        workload=old["workload"],
        targets=old["targets"],
        errors_percent=old["errors_percent"],
        arms=ARMS,
        paired=PAIRS,
        service_ms=SERVICE,
        job_nusd=LIMIT,
        run_nusd=BUDGET,
        grammar=PARSER_VERSION,
        energy_j=None,
        invoice=None,
        controller=FLOW_MODEL,
        prior={k + "-" + s: v for (k, s), v in prior().items()},
        minimum_effect=MIN_EFFECT,
        minimum_informative=MIN_SWAPPED,
        minimum_discordant=MIN_CHANGED,
        bootstrap=dict(seed=SEED, replicates=DRAWS, minimum_valid=DRAWS),
    )


def stream(seed: int, role: str) -> Random:
    return Random(f"allocation-v1/{seed}/{role}")


def calibrate() -> Row:
    amounts, errors = stream(5100000, "amount"), stream(5100000, "error")
    wins: dict[str, int] = {}
    cases: list[Arrival] = []
    cost = 0
    for s in ITEMS:
        for i in range(N_CAL):
            job = Arrival(
                f"A-C-{s}-{i}",
                len(cases) * 1000,
                s,
                "allowed",
                amounts.randint(1, 100000),
                errors.randrange(100),
            )
            cases.append(job)
            for k, target in CATALOG.items():
                charge, correct = send(job, target, SERVICE[k], "cal-" + k)
                cost += charge
                key = k + "-" + s
                wins[key] = wins.get(key, 0) + correct
    gain = (
        wins["gpu-multi"] - wins["mac-multi"] - wins["gpu-single"] + wins["mac-single"]
    ) / N_CAL
    return dict(
        wins=wins,
        per_class=N_CAL,
        marginal_gain=gain,
        cost_nusd=cost,
        digest=digest(cases),
    )


def _traces(day: int, base: int, n: int) -> Iterator[Trace]:
    for ix, profile in enumerate(PROFILES):
        for r in range(n):
            seed = base + 100 * ix + r
            clock, items, privacy, amounts, errors = (
                stream(seed, role)
                for role in ("clock", "items", "privacy", "amount", "error")
            )
            jobs: list[Arrival] = []
            for begin, end, rate in _segments(profile, stream(seed, "regime")):
                t = float(begin)
                while (t := t + clock.expovariate(rate)) < end:
                    if len(jobs) >= MAX_JOBS:
                        raise ValueError("Trace resource ceiling")
                    jobs.append(
                        Arrival(
                            f"A-{seed}-{len(jobs)}",
                            int(t * 1000) + 1,
                            items.choice(ITEMS),
                            "allowed" if privacy.randrange(5) else "local_only",
                            amounts.randint(1, 100000),
                            errors.randrange(100),
                        )
                    )
            yield Trace(
                profile,
                r,
                seed,
                BASE + 86400 * (day + 24 * ix + r),
                tuple(jobs),
                digest(jobs),
            )


def development() -> Iterator[Trace]:
    return _traces(230, 5200000, DEV)


def held_out(n: int) -> Iterator[Trace]:
    if type(n) is not int or not FLOOR <= n <= CEILING:
        raise ValueError("Invalid locked sample size")
    return _traces(310, 5300000, n)


@dataclass(frozen=True)
class Offer:
    """The entire per-order information available to the planning code."""

    index: int
    arrival: int
    stratum: str
    privacy: str


def visible(i: int, job: Arrival) -> Offer:
    def usd(cents: int) -> str:
        return f"USD {cents // 100}.{cents % 100:02d}"

    amounts = (
        (job.cents,)
        if job.stratum == "single"
        else (job.cents // 2, job.cents - job.cents // 2)
    )
    lines = [
        f"Order TS-{i:06d}",
        *(f"ITEM 1 book {usd(c)}" for c in amounts),
        f"Total {usd(job.cents)}.",
    ]
    label = classify("\n".join(lines))
    if label is None or label != job.stratum:
        raise ValueError("Unknown order grammar")
    return Offer(i, job.at_ms, label, job.privacy)
