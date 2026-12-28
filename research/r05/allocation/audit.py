"""Reconcile raw dispatches without importing the scheduler or its summary code."""

import gzip
import json
from collections import Counter, defaultdict, deque
from collections.abc import Iterable
from dataclasses import asdict
from hashlib import sha256
from itertools import groupby
from math import ceil, lcm
from pathlib import Path
from random import Random

from tensorshift.evaluation.predictive import CONTEXT, Calibration, Row, encode
from tensorshift.forecasting.estimator import Signal
from tensorshift.hardware import Reading
from tensorshift.research_v2.controller import State, selective
from tensorshift.research_v2.forecast import Bucket, predict
from tensorshift.research_v2.paired import PROFILES
from tensorshift.research_v2.workload import Trace
from tensorshift.routing.hybrid import Choice

from ..study import REPORTS, read
from .design import ARMS, DRAWS, SEED, held_out, prior

PRICES = {"mac": 1_000_000, "gpu": 2_000_000, "api": 4_000_000}
DURATION = {"mac": 550, "gpu": 290, "api": 140}
THRESHOLD = {"mac": (2, 5), "gpu": (1, 3), "api": (1, 2)}
BASES = ("reactive", "wait", "swap")


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def verify_run(
    trace: Trace, arm: str, events: list[Row], fit: Calibration, wait: int, gain: float
) -> None:
    """Rebuild each FIFO using the catalog's closed-form capacity and error rules."""
    jobs = trace.jobs
    require(len(jobs) == len(events), "Run size")
    ms = -1
    queues: dict[str, deque[int]] = {k: deque() for k in PRICES}
    funds = 8_000_000_000
    ticks: list[Bucket] = []
    state = State()
    f = None
    semantic = None
    previous = pos = 0
    history: deque[int] = deque()
    for tick in range(15000, 900001, 15000):
        first = pos
        mac = eligible = private = denied = 0
        while pos < len(jobs) and jobs[pos].at_ms <= tick:
            original = jobs[pos]
            row = events[pos]
            if original.at_ms > ms:
                ms = min(tick, original.at_ms + wait)
            require(
                (row["arm"], row["seed"], row["slot"]) == (arm, trace.seed, pos),
                "Arm or offer order",
            )
            index = row["order"]
            require(type(index) is int and 0 <= index < len(jobs), "Order identity")
            job = jobs[index]
            require(
                job.at_ms == row["arrival"] <= ms == row["flush"]
                and ms - job.at_ms <= wait,
                "Causal timer",
            )
            require(
                row["stratum"] == job.stratum
                and row["private"] is (job.privacy == "local_only"),
                "Group membership",
            )
            require(
                row["forecast"] == (f.forecast_id if f else None)
                and row["semantic"] == semantic,
                "Issued forecast",
            )
            viable = []
            exclusion = None
            for key, q in queues.items():
                while q and q[0] <= ms:
                    q.popleft()
                # Frozen calibration clears 90% throughout. Costs strictly separate ranks.
                n, w = fit[key, original.stratum]
                require(n >= 100 and 0.90 <= w / n <= 1, "Calibration")
                reason = None
                if original.privacy == "local_only" and key != "mac":
                    reason = "privacy"
                elif funds < PRICES[key]:
                    reason = "budget"
                elif len(q) >= 17:
                    reason = "capacity"
                elif key == "mac" and len(q) >= 12:
                    reason = "memory"
                elif q and q[-1] - ms + DURATION[key] > 5000:
                    reason = "deadline"
                elif (arm == "local" and key != "mac") or (
                    arm == "api_only" and key != "api"
                ):
                    reason = "policy"
                if key == "mac":
                    exclusion = reason
                if reason is None:
                    viable.append(key)
            require(row["mac_exclusion"] == exclusion, "Mac exclusion")
            target = viable[0] if viable else None
            expected_reason = (
                (arm if arm in ("local", "api_only") else "reactive")
                if target
                else "no_route"
            )
            q = queues["mac"]
            if arm.startswith("v2") or arm == "disabled":
                now = trace.epoch + ms // 1000
                while history and ms - history[0] >= 45_000:
                    history.popleft()
                reading = Reading(
                    "mac",
                    now,
                    now,
                    max(0, len(q) - 1),
                    int(bool(q)),
                    q[-1] - ms if q else 0,
                    550,
                )
                action = selective(
                    Choice(target, None, expected_reason, ranked=tuple(viable)),
                    reading,
                    state,
                    trace.epoch * 1000 + ms,
                    len(history) / 45,
                    original.stratum,
                    fit,
                    f,
                    disabled=arm == "disabled" and ms > 60000,
                )
                target, expected_reason, state = (
                    action.target,
                    action.reason,
                    action.state,
                )
                history.append(ms)
            require(
                row["target"] == target and row["reason"] == expected_reason,
                "Ineligible or non-FIFO route",
            )
            require(
                job.privacy == "allowed" or target in ("mac", None), "Private dispatch"
            )
            eligible += int(funds >= 1_000_000)
            private += int(job.privacy == "local_only")
            start = end = ms
            charge = 0
            verdict = None
            if target:
                require(target in viable, "Capacity")
                queue = queues[target]
                start = queue[-1] if queue else ms
                end = start + DURATION[target]
                queue.append(end)
                charge = PRICES[target]
                verdict = (
                    job.difficulty >= THRESHOLD[target][int(job.stratum == "multi")]
                )
                mac += int(target == "mac")
            else:
                denied += 1
            require(
                row["start"] == start
                and row["end"] == end
                and end - ms <= 5000
                and end - job.at_ms <= 10000,
                "Dispatch clock",
            )
            funds -= charge
            require(
                type(row["nusd"]) is int
                and row["nusd"] == charge <= 4_000_000
                and row["remaining"] == funds >= 0,
                "Receipt or budget",
            )
            require(
                row["verified"] is verdict and row["timely"] is (verdict is True),
                "Verifier mismatch",
            )
            pos += 1
        if arm.startswith("v2"):
            outstanding = sum(t > tick for t in queues["mac"])
            at = trace.epoch + tick // 1000
            signal = Signal(
                at,
                at,
                max(0, outstanding - 1),
                max(0, (12 - outstanding) * 2**29),
                mac,
                previous + mac - outstanding,
                mac * 1_000_000,
                550,
                CONTEXT,
            )
            ticks.append(
                Bucket(
                    signal,
                    pos - first,
                    eligible,
                    private,
                    denied,
                    pos - first - mac - denied,
                )
            )
            previous = outstanding
            if 60000 <= tick < 900000:
                f = predict(
                    ticks, at, "flow-smooth-v2", f"{trace.seed}-{arm}"
                ).prediction
                semantic = sha256(
                    encode(
                        [
                            asdict(f) | {"forecast_id": ""},
                            [asdict(b) for b in ticks[-3:]],
                        ]
                    )
                ).hexdigest()
    require(pos == len(jobs), "Unaccounted jobs")
    for _, grouped in groupby(events, key=lambda e: e["flush"]):
        batch = list(grouped)
        candidates: dict[str, list[int]] = {"single": [], "multi": []}
        for e in batch:
            k = e["slot"]
            old = jobs[k]
            if old.privacy == "allowed" and e["target"] == (
                "mac" if old.stratum == "multi" else "gpu"
            ):
                candidates[old.stratum].append(k)
        mates = {}
        if gain > 0:
            for a, b in zip(candidates["single"], candidates["multi"], strict=False):
                mates[a], mates[b] = b, a
        for e in batch:
            slot = e["slot"]
            require(e["opportunity"] is (slot in mates), "Feasible exchange")
            expected = mates.get(slot, slot) if arm in ("swap", "v2_swap") else slot
            require(e["order"] == expected, "Pair order or reuse")


def verify_pair(control: list[Row], swapped: list[Row], record: Row) -> None:
    require(
        all(
            record[k] == 0
            for k in (
                "slot_mismatches",
                "delta_nusd",
                "denial_changes",
                "private_changes",
            )
        ),
        "Unequal schedule",
    )
    for x, y in zip(control, swapped, strict=True):
        require(
            all(
                x[k] == y[k]
                for k in (
                    "flush",
                    "start",
                    "end",
                    "nusd",
                    "target",
                    "remaining",
                    "semantic",
                    "reason",
                )
            ),
            "Unequal slots",
        )
        if x["private"] or x["target"] is None:
            require(
                x["order"] == y["order"] and x["timely"] == y["timely"],
                "Private or denied placement",
            )
    after = sorted(swapped, key=lambda r: r["order"])
    changes = Counter(
        x["stratum"]
        for x, y in zip(control, after, strict=True)
        if x["timely"] != y["timely"]
    )
    require(
        changes.total() == record["changed"]
        and changes["multi"] == record["multi_gains"]
        and changes["single"] == record["single_losses"],
        "Discordant outcomes",
    )
    require(
        sum(e["order"] != e["slot"] for e in swapped)
        == 2 * record["swaps"]
        == 2 * record["feasible"],
        "Swap count",
    )


def aggregate(events: list[Row], unit: int, record: Row) -> None:
    """Check all raw totals and nearest ranks including empty strata."""
    raw = Counter(e["target"] for e in events)
    n = len(events)
    wins = sum(e["timely"] for e in events)
    cost = sum(e["nusd"] for e in events)
    require(
        (n, wins, cost, raw[None], n - wins - raw[None])
        == tuple(
            record[k] for k in ("offers", "timely", "nusd", "denied", "paid_failures")
        )
        and all(raw[k] == record[k] for k in PRICES),
        "Totals",
    )
    require(
        record["unknown_charges"]
        == record["unknown_verdicts"]
        == record["hard_violations"]
        == 0,
        "Incomplete evidence",
    )
    counts: Counter[int] = Counter()
    w = success = spend = denied = 0
    for e in events:
        mass = unit // e["denominator"]
        w += mass
        success += mass * e["timely"]
        spend += mass * e["nusd"]
        denied += mass * (e["target"] is None)
        counts[e["end"] - e["arrival"]] += mass
    rank = 19 * w
    p95 = None
    for t, count in sorted(counts.items()):
        rank -= 20 * count
        if rank <= 0:
            p95 = t
            break
    require(
        (
            p95,
            success / w if w else None,
            denied / w if w else None,
            spend / success if success else None,
        )
        == tuple(
            record[k] for k in ("p95_ms", "timely_rate", "denial_rate", "cost_nusd")
        ),
        "Weighted rates or latency",
    )


type Totals = dict[tuple[str, int, str], tuple[int, int, int]]


def check_bounds(summary: Row, raw: Totals, n: int, draws: int) -> None:
    rng = Random(SEED)
    values: dict[tuple[str, str], list[float]] = defaultdict(list)
    for _ in range(draws):
        denominators = []
        indexes = []
        for p in PROFILES:
            reps = rng.choices(range(n), k=n)
            indexes.append([(p, i) for i in reps])
            denominators.append(sum(raw[p, i, "swap"][0] for i in reps))
        unit = lcm(*denominators)
        metrics = {}
        for arm in BASES:
            wins = cost = 0
            for ids, count in zip(indexes, denominators, strict=True):
                for p, i in ids:
                    wins += raw[p, i, arm][1] * (unit // count)
                    cost += raw[p, i, arm][2] * (unit // count)
            metrics[arm] = (wins / (unit * 3), cost / wins if wins else None)
        for arm, metric, i in (
            ("wait", "timely_rate", 0),
            ("reactive", "timely_rate", 0),
            ("reactive", "cost_nusd", 1),
        ):
            a, b = metrics["swap"][i], metrics[arm][i]
            if a is not None and b is not None:
                values[arm, metric].append(a - b)
    for (arm, metric), samples in values.items():
        samples.sort()
        item = summary["effects"]["mix"]["swap-" + arm][metric]
        require(
            item["valid"] == len(samples)
            and item["missing"] == draws - len(samples)
            and item["ci95"]
            == [samples[ceil(q * len(samples)) - 1] for q in (0.025, 0.975)],
            "Bootstrap interval",
        )


def verify_decisions(summary: Row, traces: list[Row]) -> None:
    for profile in (*PROFILES, "mix"):
        for arm in ("swap", "v2_swap"):
            rows = [
                r["matches"][arm]
                for r in traces
                if profile == "mix" or r["profile"] == profile
            ]
            expected = {k: sum(r[k] for r in rows) for k in rows[0]}
            expected.update(
                informative=sum(bool(r["swaps"]) for r in rows),
                traces=len(rows),
                unequal=0,
            )
            require(expected == summary["pairs"][profile][arm], "Pair totals")
    totals = summary["totals"]
    mix = totals["mix"]
    pair = summary["pairs"]["mix"]["swap"]
    for name, base in (("fixed_spend", "wait"), ("savings", "reactive")):
        scores = summary["effects"]["mix"]["swap-" + base]
        quality = scores["timely_rate"]
        support = all(
            totals[p]["swap"][s]["offers"]
            for p in PROFILES
            for s in ("single", "multi")
        )
        for key in ("timely_rate",) if base == "wait" else ("timely_rate", "cost_nusd"):
            metric = scores[key]
            lo, hi = metric["ci95"]
            support = (
                support
                and metric["valid"] >= 2000
                and lo is not None
                and hi is not None
                and lo != hi
            )
        candidate = mix["swap"]["all"]
        passed = all(
            (totals[p]["swap"][s]["timely_rate"] or 0) >= 0.9
            for p in PROFILES
            for s in ("single", "multi")
        )
        passed = passed and candidate["p95_ms"] <= min(
            10_000, 1.2 * mix[base]["all"]["p95_ms"]
        )
        passed = passed and all(
            r["swap"]["all"]["denial_rate"] <= r[base]["all"]["denial_rate"]
            for r in totals.values()
        )
        if base == "wait":
            support = support and pair["informative"] >= 12 and pair["changed"] >= 20
            passed = (
                passed
                and quality["ci95"][0] > 0
                and all(
                    mix["swap"][s]["timely_rate"] - mix["wait"][s]["timely_rate"]
                    >= -0.001
                    for s in ("single", "multi")
                )
            )
        else:
            passed = (
                passed
                and support
                and quality["ci95"][0] >= -0.02
                and scores["cost_nusd"]["ci95"][1] < 0
            )
        expected_decision = (
            "INCONCLUSIVE"
            if not support
            else "SUPPORTED"
            if passed
            else "NOT_SUPPORTED"
        )
        require(
            summary["gates"][name]["decision"] == expected_decision, "Decision mismatch"
        )
        if base == "wait":
            require(
                summary["export"]["decision"] == expected_decision
                and summary["export"]["effect"]
                == 100 * (candidate["timely_rate"] - mix[base]["all"]["timely_rate"]),
                "Export mismatch",
            )


def inspect(
    output: Path, traces: Iterable[Trace], wait: int, gain: float, n: int, draws: int
) -> Row:
    design = read(output / "data.json")
    summary = read(output / "summary.json")
    require(
        design["wait_ms"] == summary["wait_ms"] == wait
        and design["gain"] == gain
        and design["repeats"] == summary["repeats"] == n
        and summary["draws"] == draws,
        "Selection mismatch",
    )
    fit = prior()
    all_events: dict[str, dict[str, list[Row]]] = {
        p: defaultdict(list) for p in PROFILES
    }
    totals: Totals = {}
    count = 0
    with gzip.open(output / "events.jsonl.gz", "rb") as stream:
        for t, meta in zip(traces, design["traces"], strict=True):
            offset = t.repeat % 9
            require(
                all(meta[k] == v for k, v in t.metadata().items())
                and tuple(meta["arms"]) == ARMS[offset:] + ARMS[:offset],
                "Manifest membership",
            )
            current = {}
            for arm in meta["arms"]:
                rows = [json.loads(stream.readline()) for _ in t.jobs]
                verify_run(
                    t,
                    arm,
                    rows,
                    fit,
                    wait if arm in ("swap", "wait", "v2_swap", "v2_wait") else 0,
                    gain,
                )
                totals[t.profile, t.repeat, arm] = (
                    len(rows),
                    sum(e["timely"] for e in rows),
                    sum(e["nusd"] for e in rows),
                )
                current[arm] = rows
                count += len(rows)
                all_events[t.profile][arm].extend(
                    {
                        k: e[k]
                        for k in (
                            "target",
                            "timely",
                            "nusd",
                            "arrival",
                            "end",
                            "stratum",
                            "private",
                        )
                    }
                    for e in rows
                )
            for a, b in (("wait", "swap"), ("v2_wait", "v2_swap")):
                verify_pair(current[a], current[b], meta["matches"][b])
        require(stream.read(1) == b"", "Extra arm records")
    for p in PROFILES:
        size = len(all_events[p]["reactive"])
        for arm in ARMS:
            for e in all_events[p][arm]:
                e["denominator"] = size
    for k in (*PROFILES, "mix"):
        profiles = PROFILES if k == "mix" else (k,)
        mass = lcm(*(len(all_events[p]["reactive"]) for p in profiles))
        for a in ARMS:
            events = [e for p in profiles for e in all_events[p][a]]
            groups = {
                "all": events,
                "single": [e for e in events if e["stratum"] == "single"],
                "multi": [e for e in events if e["stratum"] == "multi"],
                "public": [e for e in events if not e["private"]],
                "private": [e for e in events if e["private"]],
            }
            for s, group in groups.items():
                aggregate(group, mass, summary["totals"][k][a][s])
    check_bounds(summary, totals, n, draws)
    verify_decisions(summary, design["traces"])
    return dict(
        validated_jobs=count,
        arms=len(totals),
        matched_schedules=6 * n,
        cohorts=4 * 9 * 5,
        confirmed_simulated_nusd=sum(v[2] for v in totals.values()),
        primary_interval_draws=draws,
        external_sends=0,
    )


def audit(output: Path) -> Row:
    selection = read(REPORTS / "allocation" / "selection.json")
    n = selection["size"]["repeats_per_profile"]
    return inspect(
        output,
        held_out(n),
        selection["wait_ms"],
        selection["calibration"]["marginal_gain"],
        n,
        DRAWS,
    )
