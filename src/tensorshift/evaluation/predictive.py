"""R03. Deterministic open-loop arrivals, independent queue clocks and offline receipts."""

import gzip
import json
import random
from collections import deque
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any

from tensorshift.domain import Candidate, Reply, Request, Usage
from tensorshift.evaluation import verify
from tensorshift.evaluation.paired import POLICIES, PROFILES, compare
from tensorshift.forecasting.estimator import Context, Forecast, Signal, issue
from tensorshift.forecasting.score import METRICS, reconcile, summary
from tensorshift.hardware import Reading, Target, guard
from tensorshift.routing.hybrid import Choice, decide
from tensorshift.services.dispatcher import dispatch

type Row = dict[str, Any]
type Calibration = dict[tuple[str, str], tuple[int, int]]
type Streams = dict[str, gzip.GzipFile]
GIB = 1 << 30
BUDGET = 8_000_000_000
LIMIT = 4_000_000
SERVICE = {"mac": 550, "gpu": 290, "api": 140}
ERROR = {"mac": (2, 5), "gpu": (1, 3), "api": (1, 2)}
TARGETS = (
    Target(
        "mac",
        "apple_silicon",
        "host",
        "sim-mac-v1",
        1_000_000,
        quality=0.95,
        requirements=(("unified", GIB // 2),),
    ),
    Target(
        "gpu",
        "nvidia",
        "remote",
        "sim-gpu-v1",
        2_000_000,
        quality=0.97,
        requirements=(("vram", GIB),),
        allowlisted=True,
    ),
    Target(
        "api",
        "api",
        "provider",
        "sim-api-v1",
        4_000_000,
        quality=0.98,
        allowlisted=True,
    ),
)
CATALOG = {t.target_id: t for t in TARGETS}
CONTEXT = Context("mac", "unified")


def encode(data: object) -> bytes:
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


@dataclass(frozen=True)
class Arrival:
    case_id: str
    at_ms: int
    stratum: str
    privacy: str
    cents: int
    difficulty: int


def generate(profile: str, seed: int) -> list[Arrival]:
    if profile not in PROFILES:
        raise ValueError("Invalid trace")
    rng = random.Random(seed)
    trace: list[Arrival] = []
    for start, stop, rate in (
        [(0, 180, 1.0), (180, 240, 4.0), (240, 600, 1.0)]
        if profile == "burst"
        else [(0, 600, 2.4 if profile == "overload" else 1.0)]
    ):
        t = float(start)
        while (t := t + rng.expovariate(rate)) < stop:
            trace.append(
                Arrival(
                    f"R{seed}-{len(trace)}",
                    int(t * 1000) + 1,
                    rng.choice(("single", "multi")),
                    "local_only" if rng.randrange(5) == 0 else "allowed",
                    rng.randint(1, 100000),
                    rng.randrange(100),
                )
            )
    return trace


@dataclass(frozen=True)
class Emulated:
    target: Target
    latency: int
    difficulty: int

    def capabilities(self) -> Candidate:
        t = self.target
        return Candidate(
            t.target_id,
            t.model_revision,
            t.quote_nusd,
            context=t.context,
            external=t.external,
            min_ms=self.latency,
        )

    def quote(self, request: Request) -> int | None:
        return self.target.quote_nusd

    def complete(self, request: Request, timeout_ms: int) -> Reply:
        order, *amounts = request.text.split()
        noise = self.difficulty < ERROR[self.target.target_id][len(amounts) - 1]
        text = json.dumps(
            dict(
                order_id=order,
                total_cents=sum(map(int, amounts)) + int(noise),
                currency="USD",
            )
        )
        return Reply(text, Usage(self.target.quote_nusd, "synthetic"), self.latency)


def send(job: Arrival, t: Target, latency: int, run_id: str) -> tuple[int, bool]:
    amounts = (
        str(job.cents)
        if job.stratum == "single"
        else f"{job.cents // 2} {job.cents - job.cents // 2}"
    )
    request = Request(
        f"{job.case_id} {amounts}",
        privacy=job.privacy,
        stratum=job.stratum,
        cap_nusd=LIMIT,
        request_id=run_id + "-" + job.case_id,
    )
    result = dispatch(
        request,
        (Emulated(t, latency, job.difficulty),),
        baseline=t.target_id,
        allow_external=True,
        fallback=False,
    )
    if (
        len(result.attempts) != 1
        or result.cost_nusd != t.quote_nusd
        or result.content is None
        or result.cost_nusd is None
        or result.elapsed_ms != latency
    ):
        raise ValueError("Attempt reconciliation failed")
    return result.cost_nusd, verify(
        result.content,
        dict(order_id=job.case_id, total_cents=job.cents, currency="USD"),
    ) is True


def calibrate() -> Calibration:
    rng = random.Random(72101)
    fitted = {}
    for t in TARGETS:
        for s in ("single", "multi"):
            n = 0
            for i in range(1000):
                job = Arrival(
                    f"C-{s}-{i}",
                    i * 1000,
                    s,
                    "allowed",
                    rng.randint(1, 100000),
                    rng.randrange(100),
                )
                n += send(job, t, SERVICE[t.target_id], "fit-" + t.target_id)[1]
            fitted[t.target_id, s] = (1000, n)
    return fitted


def headroom(n: int) -> int:
    return max(0, 6 * GIB - n * (GIB // 2))


def observed(name: str, now: int, ms: int, q: deque[int]) -> Reading:
    while q and q[0] <= ms:
        q.popleft()
    memory: tuple[tuple[str, int | None], ...] = ()
    if name == "mac":
        memory = (("unified", headroom(len(q))),)
    elif name == "gpu":
        memory = (("vram", 8 * GIB),)
    return Reading(
        name,
        now,
        now,
        max(0, len(q) - 1),
        int(bool(q)),
        q[-1] - ms if q else 0,
        SERVICE[name],
        memory=memory,
    )


def cohort(events: list[Row], label: str) -> Row:
    rows = [r for r in events if label == "all" or r["stratum"] == label]
    sent = [r["target"] for r in rows if r["target"]]
    return dict(
        stratum=label,
        submitted=len(rows),
        attempts=len(sent),
        denied=len(rows) - len(sent),
        timely_verified=sum(r["timely"] for r in rows),
        late=sum(r["elapsed"] > 10000 for r in rows),
        known_nusd=sum(r["nusd"] for r in rows),
        unknown_charges=0,
        switches=sum(a != b for a, b in zip(sent, sent[1:], strict=False)),
        privacy_violations=sum(
            r["private"] and r["target"] not in (None, "mac") for r in rows
        ),
        cap_violations=sum(r["nusd"] > LIMIT or r["remaining"] < 0 for r in rows),
        verified_coverage=1.0,
        energy_j=None,
        energy_scope=None,
        p95_ms=sorted(r["elapsed"] for r in rows)[(19 * len(rows) - 1) // 20]
        if rows
        else None,
        elapsed_ms=[r["elapsed"] for r in rows],
        timely_elapsed_ms=[r["elapsed"] for r in rows if r["timely"]],
    )


def simulate(
    profile: str,
    repeat: int,
    policy: str,
    jobs: list[Arrival],
    fitted: Calibration,
    streams: Streams,
) -> tuple[list[Row], list[Row]]:
    day = PROFILES.index(profile) * 12 + repeat
    epoch = 1798761600 + day * 86400
    run_id = f"{profile}-{repeat}-{policy}"
    queues: dict[str, deque[int]] = {name: deque() for name in SERVICE}
    signals: list[Signal] = []
    predictions: list[Forecast] = []
    outcomes: list[Row] = []
    events: list[Row] = []
    changed: list[int] = []
    budget = BUDGET
    since = None
    start_mac = 0
    i = 0
    for end in range(15, 901, 15):
        admitted = 0
        while i < len(jobs) and (job := jobs[i]).at_ms <= 1000 * end:
            i += 1
            ms = job.at_ms
            now = epoch + ms // 1000
            readings = {k: observed(k, now, ms, q) for k, q in queues.items()}
            room = min(LIMIT, budget)
            fc = predictions[-1] if predictions else None

            def pick(arm: str) -> Choice:
                return decide(
                    arm,
                    TARGETS,
                    readings,
                    fc,
                    now=now,
                    privacy=job.privacy,
                    budget_nusd=room,
                    stratum=job.stratum,
                    calibration=fitted,
                    since=since,
                )

            action = pick(policy)
            dest = action.target_id
            other = None
            if policy == "predictive":
                other = pick("reactive").target_id
                if other != dest:
                    changed.append(ms)
            since = action.since
            elapsed = cost = 0
            success = False
            if dest is not None:
                t = CATALOG[dest]
                snapshot = readings[dest]
                if (
                    guard(
                        t,
                        snapshot,
                        now=now,
                        privacy=job.privacy,
                        budget_nusd=room,
                        remaining_ms=10000,
                        allow_external=True,
                    )
                    is not None
                ):
                    raise ValueError("Invalid hard admission")
                elapsed = int(snapshot.wait_ms or 0) + SERVICE[dest]
                # Atomic on this serial virtual clock. Publish capacity before the call.
                queues[dest].append(ms + elapsed)
                budget -= t.quote_nusd or 0
                cost, success = send(job, t, elapsed, run_id)
                admitted += int(dest == "mac")
            result = dict(
                case=job.case_id,
                ms=ms,
                stratum=job.stratum,
                private=job.privacy == "local_only",
                target=dest,
                reason=action.reason,
                forecast=fc.forecast_id if fc else None,
                reactive_at_decision=other,
                elapsed=elapsed,
                timely=success and elapsed <= 10000,
                nusd=cost,
                remaining=budget,
            )
            events.append(result)
            streams["jobs"].write(encode(dict(run=run_id, **result)))
        q = queues["mac"]
        now = epoch + end
        observed("mac", now, end * 1000, q)
        sample = Signal(
            now,
            now,
            max(0, len(q) - 1),
            headroom(len(q)),
            admitted,
            start_mac + admitted - len(q),
            admitted * 1_000_000,
            SERVICE["mac"],
            CONTEXT,
        )
        start_mac = len(q)
        signals.append(sample)
        streams["signals"].write(encode(dict(run=run_id, signal=asdict(sample))))
        if end < 600 and policy in ("reactive", "predictive"):
            predictions.append(issue(signals, now, CONTEXT))
            streams["issued"].write(
                encode(dict(run=run_id, forecast=asdict(predictions[-1])))
            )
    if i != len(jobs) or budget + sum(r["nusd"] for r in events) != BUDGET:
        raise ValueError("Budget or arrival mismatch")
    for fc in predictions:
        intervened = any(
            (fc.issued_at - epoch) * 1000 < ms <= (fc.horizon_end - epoch) * 1000
            for ms in changed
        )
        result = reconcile(
            fc, signals, fc.horizon_end, intervened=METRICS if intervened else ()
        )
        outcomes.append(result)
        streams["outcomes"].write(encode(dict(run=run_id, outcome=result)))
    key = dict(
        policy=policy, profile=profile, repeat=repeat, arrivals_digest=digest(jobs)
    )
    return [
        dict(**key, **cohort(events, s)) for s in ("all", "single", "multi")
    ], outcomes


def digest(jobs: list[Arrival]) -> str:
    return sha256(b"".join(encode(asdict(job)) for job in jobs)).hexdigest()


def run(output: Path) -> Row:
    from contextlib import ExitStack

    output.mkdir(exist_ok=True, parents=True)
    fitted = calibrate()
    manifest: Row = dict(
        mode="synthetic",
        version="predictive-v1",
        generator="tensorshift.evaluation.predictive.generate",
        seed=74000,
        fit_seed=72101,
        calibration={k + "-" + s: v for (k, s), v in fitted.items()},
        calibration_nusd=sum((t.quote_nusd or 0) * 2000 for t in TARGETS),
        targets=[asdict(t) for t in TARGETS],
        service_ms=SERVICE,
        errors_percent=ERROR,
        run_cap=BUDGET,
        job_cap=LIMIT,
        duration_s=600,
        drain_s=300,
        step_s=15,
        task="extract_order",
        traces=[],
        external_sends=0,
        estimator="trend-v1",
        invoice=None,
        measured_energy=None,
    )
    runs = []
    errors: dict[str, list[Row]] = {"reactive": [], "predictive": []}
    with ExitStack() as stack:
        streams: Streams = {}
        for name in ("arrivals", "jobs", "issued", "signals", "outcomes"):
            f = stack.enter_context((output / (name + ".jsonl.gz")).open("wb"))
            streams[name] = stack.enter_context(
                gzip.GzipFile(
                    filename="", mode="wb", fileobj=f, mtime=0, compresslevel=5
                )
            )
        for index, profile in enumerate(PROFILES):
            for rep in range(12):
                seed = 74000 + 100 * index + rep
                jobs = generate(profile, seed)
                arms = POLICIES[rep % 4 :] + POLICIES[: rep % 4]
                manifest["traces"].append(
                    dict(
                        seed=seed,
                        repeat=rep,
                        profile=profile,
                        arms=arms,
                        submitted=len(jobs),
                        arrivals_digest=digest(jobs),
                    )
                )
                for job in jobs:
                    streams["arrivals"].write(encode(asdict(job)))
                for policy in arms:
                    rows, observations = simulate(
                        profile, rep, policy, jobs, fitted, streams
                    )
                    runs.extend(rows)
                    if policy in errors:
                        errors[policy].extend(observations)
    comparison = compare(runs)
    report = dict(
        comparison=comparison,
        forecast_errors={k: summary(v) for k, v in errors.items()},
    )
    for name, obj in (("runs", runs), ("manifest", manifest), ("report", report)):
        (output / (name + ".json")).write_bytes(encode(obj))
    return dict(
        directory=str(output),
        arms=len(runs) // 3,
        jobs=sum(r["submitted"] for r in runs if r["stratum"] == "all"),
        failed_gates=comparison["failed_gates"],
        active="fixed mock-b",
    )
