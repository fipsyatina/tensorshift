"""Independent R07 reconstruction from the admitted work and settlement log.

Use neither the simulator nor any of its forecasting or scoring functions.
Replay exogenous case mix and latent quality draws at the raw arrival times.
"""

import gzip
import json
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
from math import ceil, isclose
from pathlib import Path
from random import Random
from typing import Any

type Row = dict[str, Any]
type Prediction = list[int | None]

CANDIDATE = "dual-2-4-4"
FLOW = "flow-smooth-v2"
PROFILES = ("steady", "burst", "overload")
TWINS = ("shock", "placebo")
GRIDS = ("5", "15")


def check(ok: bool, label: str) -> None:
    if not ok:
        raise ValueError(f"R07 audit mismatch: {label}")


@dataclass
class Clock:
    """FIFO admissions and departures, sorted in increasing millisecond time."""

    starts: list[int] = field(default_factory=list)
    ends: list[int] = field(default_factory=list)
    eligible: list[int] = field(default_factory=list)

    def outstanding(self, t: int) -> int:
        return bisect_right(self.starts, t) - bisect_right(self.ends, t)

    def waiting(self, t: int) -> int:
        return max(0, self.outstanding(t) - 1)

    def breaches(self) -> list[tuple[int, int]]:
        # Check the net state at each distinct time. A same-ms completion
        # and replacement cannot create a zero-duration drop in the queue.
        open_at = None
        spans = []
        for t in sorted(set(self.starts).union(self.ends)):
            if self.outstanding(t) >= 9:
                if open_at is None:
                    open_at = t
            elif open_at is not None:
                spans.append((open_at, t))
                open_at = None
        check(open_at is None, "unfinished service")
        return spans


def ledger(rows: list[Row]) -> Clock:
    """Check all routes, including refusals. Reactive's price order is strict."""
    targets = (
        ("mac", 550, 1_000_000, 12),
        ("gpu", 290, 2_000_000, 17),
        ("api", 140, 4_000_000, 17),
    )
    funds = 8_000_000_000
    mac = Clock()
    ends: dict[str, list[int]] = {"mac": mac.ends, "gpu": [], "api": []}
    keys = [(x["ms"], x["case"]) for x in rows]
    check(
        keys == sorted(keys)
        and len({case for _, case in keys}) == len(keys)
        and all(type(t) is int and 0 < t <= 900000 for t, _ in keys),
        "event order or duplicate case",
    )
    for logged in rows:
        t, private = logged["ms"], logged["private"]
        check(
            type(private) is bool
            and type(logged["timely"]) is bool
            and logged["stratum"] in ("multi", "single"),
            "offer metadata",
        )
        if funds >= 1_000_000:
            mac.eligible.append(t)
        destination = None
        elapsed = charge = 0
        for key, service, price, limit in targets:
            done = ends[key]
            if price > funds or (private and key != "mac"):
                continue
            finish = max(t, done[-1] if done else 0) + service
            if finish - t > 5000 or len(done) - bisect_right(done, t) >= limit:
                continue
            destination = key
            elapsed = finish - t
            done.append(finish)
            if key == "mac":
                mac.starts.append(t)
            charge = price
            funds -= price
            break
        check(
            (logged["target"], logged["elapsed"], logged["nusd"], logged["remaining"])
            == (destination, elapsed, charge, funds)
            and (destination is not None or not logged["timely"]),
            "route, time or charge",
        )
    return mac


def samples(mac: Clock, jobs: list[Row], epoch: int) -> list[list[Any]]:
    """Compare every five-second raw bucket with a direct right-closed count."""
    ctx = [
        "mac",
        "unified",
        "hardware-v1",
        "sim-v1",
        "reactive",
        "unchanged",
        8,
        2**31,
        10000,
        15,
    ]
    offered = [j["ms"] for j in jobs]
    private = [j["ms"] for j in jobs if j["private"]]
    refused = [j["ms"] for j in jobs if j["target"] is None]
    output = []
    for t in range(5000, 1200001, 5000):
        at = epoch + t // 1000
        admitted, completed, count, eligible, local, denied = (
            bisect_right(x, t) - bisect_right(x, t - 5000)
            for x in (mac.starts, mac.ends, offered, mac.eligible, private, refused)
        )
        signal = [
            at,
            at,
            mac.waiting(t),
            (12 - mac.outstanding(t)) * 2**29,
            admitted,
            completed,
            admitted * 1000000,
            550,
            ctx,
            0,
        ]
        output.append(
            [signal, count, eligible, local, denied, count - admitted - denied]
        )
    return output


def fingerprint(jobs: list[Row]) -> str:
    h = sha256()
    for j in jobs:
        h.update(
            json.dumps(
                j, sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode()
            + b"\n"
        )
    return h.hexdigest()


def offers(seed: int, rows: list[Row], background: int) -> str:
    """Check that the two named R05 streams contain no changed or skipped cases."""
    expected: Row = {}
    for stream, n in (("b", background), ("x", len(rows) - background)):
        prefix = f"S5-{seed}-{stream}"
        rng = Random(f"{prefix}-mix")
        for i in range(n):
            key = f"{prefix}-{i}"
            expected[key] = dict(
                case_id=key,
                stratum=rng.choice(("single", "multi")),
                privacy="allowed" if rng.randrange(5) else "local_only",
                cents=rng.randint(1, 100000),
                difficulty=rng.randrange(100),
            )
    check(expected.keys() == {j["case"] for j in rows}, "input membership")
    errors = {"mac": (2, 5), "gpu": (1, 3), "api": (1, 2), None: (100, 100)}
    source = []
    for job in rows:
        meta = expected[job["case"]]
        timely = meta["difficulty"] >= errors[job["target"]][meta["stratum"] == "multi"]
        check(
            meta["stratum"] == job["stratum"]
            and (meta["privacy"] == "local_only") == job["private"]
            and job["timely"] is timely,
            "input mix or verdict",
        )
        source.append(meta | dict(at_ms=job["ms"]))
    return fingerprint(source)


def path(values: list[int]) -> Prediction:
    cross = next((i * 15 for i, value in enumerate(values, 1) if value >= 8), None)
    return [max(values), cross]


def fluid(q: int, offers: list[float]) -> Prediction:
    # Preserve IEEE evaluation order at the integer queue boundaries.
    service = 15000 / 550
    waiting = float(q)
    trajectory = []
    for offered in offers:
        accepted = min(max(0.0, service + 9 - waiting), max(0.0, offered))
        waiting = max(waiting + accepted - service, 0.0)
        trajectory.append(min(9, ceil(waiting)))
    return path(trajectory)


def project(mac: Clock, t: int) -> Row:
    """Rebuild visible 15 s counts directly from raw timestamps at each issue."""
    limits = [bisect_right(mac.eligible, t - 15000 * i) for i in range(5)]
    a, b, c, d = [x - y for x, y in zip(limits, limits[1:])]
    short = (a + b) / 2
    long = (a + b + c + d) / 4
    rise = 3 if short - long >= 4 else 0
    dual = [(short + long) / 2 + rise * min(i, 4) for i in range(1, 21)]
    slope = min(4.0, max(-4.0, (a - c) / 2))
    flow = [(a + b + c) / 3 + slope * max(0, 1 - i / 4) for i in range(20)]
    q = mac.waiting(t)
    net = mac.outstanding(t) - mac.outstanding(t - 45000)
    trend = [max(0, q + ceil(net * min(i, 4) / 3)) for i in range(1, 21)]
    return dict(
        t=t // 1000,
        q=q,
        models={
            CANDIDATE: fluid(q, dual),
            FLOW: fluid(q, flow),
            "trend-v1": path(trend),
            "persistence-v1": path([q]),
            "current": [q, 0 if q >= 8 else None],
        },
    )


def alarm(positive: list[int], step: int, change: int) -> Row:
    """Detect reset from gaps in positive issue times, independently of a latch."""
    # A missing positive starts a clear run. Another negative at +15 s
    # confirms reset. Positive samples exactly on that tick prevent reset.
    expiry = step + 15000
    new_alarms = [
        t for i, t in enumerate(positive) if i == 0 or t - positive[i - 1] > expiry
    ]
    first = next((t for t in new_alarms if change < t <= change + 60000), None)
    return dict(
        active=any(t <= change < t + expiry for t in positive),
        miss=first is None,
        delay=60000 if first is None else first - change,
    )


def episodes(mac: Clock) -> list[int]:
    previous_end = 0
    eligible = []
    for start, end in mac.breaches():
        if 105000 <= start <= 900000 and start - previous_end >= 30000:
            eligible.append(start)
        previous_end = end
    return eligible


def warnings(
    available: dict[int, int], onsets: list[int]
) -> tuple[list[int], list[tuple[int, int | None, bool]]]:
    """Take all eligible alerts away from later episodes, then inspect the first."""
    unused = set(available)
    matching: list[tuple[int, int | None, bool]] = []
    for onset in onsets:
        credited = {t for t in unused if onset - 300000 <= t <= onset - 30000}
        unused.difference_update(credited)
        first = min(credited, default=None)
        accurate = first is not None and abs(available[first] - onset) <= 30000
        matching.append((onset, first, accurate))
    clusters = []
    previous = -30001
    for t in sorted(unused):
        if t - previous > 30000:
            clusters.append(t // 1000)
        previous = t
    return clusters, matching


def landmarks(mac: Clock, jobs: list[Row], change: int, stop: int) -> Row:
    within = [(a, b) for a, b in mac.breaches() if change < a <= stop]
    # A sampled onset prior to 90 s never has 30 s warning support in R05.
    sampled = next(
        (
            t
            for t in range(90000, 900001, 15000)
            if change < t <= stop
            and mac.waiting(t) >= 8
            and all(mac.waiting(t - 15000 * i) < 8 for i in range(1, 5))
        ),
        None,
    )
    times = [job["ms"] for job in jobs]
    visible = next(
        (
            t
            for i, t in enumerate(times)
            if t > change
            and (not i or t != times[i - 1])
            and i < bisect_right(times, t - 5000) + 12 <= bisect_right(times, t)
        ),
        None,
    )
    return dict(
        first=within[0][0] if within else None,
        sustained=next((a for a, b in within if b - a >= 1000), None),
        sampled=sampled,
        observable=visible,
    )


def openings(change: int, visible: int | None, onset: int | None, step: int) -> Row:
    if onset is None:
        return {}
    # Count multiples of step in each closed time interval directly.
    result = {}
    for key, lower in (("change", change + 1), ("observable", visible or 900001)):
        start = max(60001, lower, onset - 300000)
        for suffix, latency in (("", 0), ("_action", 2000)):
            result[key + suffix] = [
                max(
                    0, min(600000, onset - lead - latency) // step - (start - 1) // step
                )
                for lead in (1000, 5000, 10000, 30000)
            ]
    return result


def twin(
    raw: Row, scores: Row, epoch: int, change: int, stop: int, total: Counter[str]
) -> Row:
    jobs = raw["jobs"]
    mac = ledger(jobs)
    check(fingerprint(jobs) == raw["work"], "work fingerprint")
    check(samples(mac, jobs, epoch) == raw["telemetry"], "sample contents or clocks")
    total["telemetry_samples"] += len(raw["telemetry"])
    onsets = episodes(mac)
    total["jobs"] += len(jobs)
    total["attempts"] += sum(job["target"] is not None for job in jobs)
    total["nusd"] += sum(job["nusd"] for job in jobs)
    total["eligible_onsets"] += len(onsets)
    spans = mac.breaches()
    total["spans"] += len(spans)
    total["sustained_1s"] += sum(e - s >= 1000 for s, e in spans)
    total["sustained_15s"] += sum(e - s >= 15000 for s, e in spans)
    check(set(raw["issued"]) == set(scores) == set(GRIDS), "observer roster")
    # Everything is recomputed once on the finer grid prior to subsampling.
    predictions = {t: project(mac, t) for t in range(60000, 900001, 5000)}
    models = predictions[60000]["models"]
    result: Row = dict(
        onsets=onsets,
        busy=any(start <= change and end > change - 30000 for start, end in spans),
        counts=Counter(),
        clocks=landmarks(mac, jobs, change, stop),
    )
    for grid in GRIDS:
        step = int(grid) * 1000
        issues = raw["issued"][grid]
        ticks = range(60000, 900001, step)
        check(len(issues) == len(ticks), "schedule")
        for t, issue in zip(ticks, issues, strict=True):
            check(
                all(issue[k] == v for k, v in predictions[t].items()),
                "queue, visible offers, peak or crossing",
            )
        total["projections"] += len(ticks) * len(models)
        check(set(scores[grid]) == set(models), "estimator roster")
        for model in models:
            saved = scores[grid][model]
            positive = [t for t in ticks if predictions[t]["models"][model][0] >= 8]
            response = alarm(positive, step, change)
            check(
                all(
                    saved[k] == v and type(saved[k]) is type(v)
                    for k, v in response.items()
                ),
                "alarm reset, censoring or delay",
            )
            warning = {
                t: t + predictions[t]["models"][model][1] * 1000
                for t in positive
                if 60000 < t <= 600000 and predictions[t]["q"] < 8
            }
            clusters, matched = warnings(warning, onsets)
            check(clusters == saved["false"], "unmatched clusters")
            check(
                [(m["onset"], m["first"], m["accurate"]) for m in saved["matches"]]
                == matched,
                "episodes or first-credit rule",
            )
            result["counts"][grid, model] = len(clusters)
            if model == CANDIDATE:
                result[grid] = response["delay"]
    check(raw["issued"]["15"] == raw["issued"]["5"][::3], "common feature seals")
    return result


def family(raw: Row, record: Row, total: Counter[str]) -> Row:
    check(
        all(raw[k] == record[k] for k in ("kind", "seed", "profile")), "family identity"
    )
    check(set(raw["twins"]) == set(record["twins"]) == set(TWINS), "twin roster")
    check(raw["epoch"] == 1830297600 + raw["day"] * 86400, "calendar")
    change = raw["change"]
    check(285000 <= change <= 445000 and change + 60000 <= 600000, "follow-up")
    shock, placebo = (raw["twins"][key] for key in TWINS)
    ctl = {job["case"] for job in placebo["jobs"]}
    keys = ("case", "private", "stratum", "ms")
    common = [[job[k] for k in keys] for job in shock["jobs"] if job["case"] in ctl]
    check(common == [[job[k] for k in keys] for job in placebo["jobs"]], "background")
    check(
        all(
            change < j["ms"] <= change + raw["duration"]
            for j in shock["jobs"]
            if j["case"] not in ctl
        ),
        "injection timing",
    )
    check(
        [j for j in shock["jobs"] if j["ms"] <= change]
        == [j for j in placebo["jobs"] if j["ms"] <= change],
        "work prefix",
    )
    for grid in GRIDS:
        before = [r for r in shock["issued"][grid] if r["t"] * 1000 <= change]
        check(
            before == [r for r in placebo["issued"][grid] if r["t"] * 1000 <= change],
            "forecast prefix",
        )
        total["paired_prefix_issues"] += len(before)
    results = {
        side: twin(
            raw["twins"][side],
            record["twins"][side],
            raw["epoch"],
            change,
            change + raw["duration"] + 15000,
            total,
        )
        for side in TWINS
    }
    for raw_twin in (shock, placebo):
        check(
            raw_twin["input"] == offers(raw["seed"], raw_twin["jobs"], len(ctl)),
            "arrival fingerprint",
        )
    event = next(
        (
            t
            for t in results["shock"]["onsets"]
            if change < t <= change + raw["duration"] + 15000
        ),
        None,
    )
    if event is not None and (
        results["shock"]["busy"]
        or any(abs(t - event) <= 30000 for t in results["placebo"]["onsets"])
    ):
        event = None
    check(event == record["attributed"], "attribution")
    for side in TWINS:
        clocks = results[side]["clocks"]
        check(
            all(record["truth"][side][k] == v for k, v in clocks.items()),
            "event clocks",
        )
    ref = results["shock"]["clocks"]
    for grid in GRIDS:
        for key in ("first", "sustained", "sampled", "attributed"):
            onset = event if key == "attributed" else ref[key]
            expected = openings(change, ref["observable"], onset, int(grid) * 1000)
            check(record["opening"][grid][key] == expected, "feasible lead")
    total["attributed"] += event is not None
    effects: Row = dict(false=results["shock"]["counts"] + results["placebo"]["counts"])
    for side in TWINS:
        delay = results[side]
        effects[side] = delay["5"] - delay["15"]
    effects["false_h"] = 10 * (
        effects["false"]["5", CANDIDATE] - effects["false"]["15", CANDIDATE]
    )
    effects["specific"] = effects["shock"] - effects["placebo"]
    return dict(profile=raw["profile"], **effects)


def intervals(kind: str, rows: list[Row], reported: Row) -> Row:
    rng = Random({"gradual": 71006, "surprise": 71007}[kind])
    strata = [[r for r in rows if r["profile"] == p] for p in PROFILES]
    n = len(rows)
    check(n > 0 and all(3 * len(cell) == n for cell in strata), "profile weights")
    draws: dict[str, list[float]] = {k: [] for k in (*TWINS, "specific", "false_h")}
    for _ in range(2400):
        ids = [rng.choice(cell) for cell in strata for _ in cell]
        for k, values in draws.items():
            values.append(
                sum(r[k] for r in ids) / (n * (3 if k == "false_h" else 1000))
            )
    rebuilt: Row = {}
    for k, values in draws.items():
        values.sort()
        rebuilt[k] = dict(
            point=sum(r[k] for r in rows) / (n * (3 if k == "false_h" else 1000)),
            lower=values[29],
            upper=values[2369],
        )
        check(
            all(
                isclose(reported[k][field], expected, rel_tol=0, abs_tol=1e-12)
                for field, expected in rebuilt[k].items()
            ),
            "paired inference",
        )
        changed = sum(row[k] != 0 for row in rows)
        support = (
            min(map(len, strata)) >= 16 and changed >= 18 and values[29] != values[2369]
        )
        check(
            reported[k]["valid"] == 2400
            and reported[k]["invalid"] == 0
            and reported[k]["informative"] == changed
            and reported[k]["support"] is support,
            "bootstrap support",
        )
        rebuilt[k].update(informative=changed, support=support)
    return rebuilt


def burden(rows: list[Row], reported: Row) -> Row:
    count: Counter[tuple[str, str]] = Counter()
    for r in rows:
        count.update(r["false"])
    candidate = count["5", CANDIDATE]
    flow = count["5", FLOW]
    original = count["15", CANDIDATE]
    # Two 540 s exposures per family. Compare integer counts to avoid
    # rounding at the specified 4, +1 and +0.5 clusters/hour boundaries.
    n = len(rows)
    check(n > 0, "missing exposure")
    qualifies = (
        10 * candidate <= 12 * n
        and 10 * (candidate - flow) <= 3 * n
        and 20 * (candidate - original) <= 3 * n
    )
    check(qualifies is reported["alarm"], "alarm guard")
    return dict(
        candidate5=candidate,
        candidate15=original,
        flow5=flow,
        exposure_s=1080 * n,
        alarm=qualifies,
    )


def audit(folder: Path) -> Row:
    rows = json.loads((folder / "scores.json").read_bytes())
    summary = json.loads((folder / "summary.json").read_bytes())
    totals: Counter[str] = Counter()
    groups: dict[str, list[Row]] = {"gradual": [], "surprise": []}
    seen: set[int] = set()
    days: set[int] = set()
    with gzip.open(folder / "events.jsonl.gz", "rb") as stream:
        for record, line in zip(rows, stream, strict=True):
            raw = json.loads(line)
            check(
                raw["seed"] not in seen and raw["day"] not in days, "duplicate family"
            )
            seen.add(raw["seed"])
            days.add(raw["day"])
            groups[raw["kind"]].append(family(raw, record, totals))
    bounds = {
        kind: intervals(kind, cells, summary[kind]["intervals"])
        for kind, cells in groups.items()
    }
    alarms = {k: burden(v, summary[k]["guards"]) for k, v in groups.items()}
    for kind, estimates in bounds.items():
        required = summary[kind]["guards"]
        supported = all(estimates[k]["support"] for k in ("shock", "specific"))
        check(
            required["coverage"] is True
            and required["support"] is supported
            and required["useful"] is (estimates["shock"]["upper"] < -2)
            and required["specific"] is (estimates["specific"]["upper"] < 0),
            "coverage, support or delay guard",
        )
    primary = bounds["surprise"]
    evidence = "INCONCLUSIVE"
    if primary["shock"]["support"] and primary["specific"]["support"]:
        evidence = (
            "SUPPORTED"
            if max(primary["shock"]["upper"] + 2, primary["specific"]["upper"]) < 0
            else "NOT_SUPPORTED"
        )
    operation = all(r["alarm"] for r in alarms.values())
    decision = "CHECK_OVERHEAD" if operation and evidence == "SUPPORTED" else "NO_TRIAL"
    check(
        summary["evidence"] == evidence
        and summary["operational"] is operation
        and summary["decision"] == decision,
        "routing trial decision",
    )
    return dict(
        scope="Raw timestamps are inputs. Independent draw replay, Reactive FIFO, charges, event spans, telemetry, forecasts, responses, matches, clusters and paired resampling.",
        totals=dict(totals),
        families=len(seen),
        burden=alarms,
        intervals=bounds,
        evidence=evidence,
        decision=decision,
    )
