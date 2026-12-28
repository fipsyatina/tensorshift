"""Rebuild passive service, matches and primary intervals without scoring imports."""

import gzip
import json
from collections import Counter
from dataclasses import asdict
from math import ceil
from pathlib import Path
from random import Random

from tensorshift.evaluation.predictive import CONTEXT, Row, encode
from tensorshift.forecasting.estimator import Signal
from tensorshift.research_v2.forecast import Bucket
from tensorshift.research_v2.workload import Trace

from .design import CONTROLS, PRIMARY, PROFILES, TWINS, VARIANTS, Split, pair
from .forecast import forecast


def check(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(f"Spike audit failed: {reason}")


def ledger(trace: Trace, raw: Row) -> Counter[str]:
    """The calibrated price ordering Mac, GPU, API is strict in both strata."""
    budget = 8_000_000_000
    catalog = {
        "mac": (550, 1_000_000, (2, 5)),
        "gpu": (290, 2_000_000, (1, 3)),
        "api": (140, 4_000_000, (1, 2)),
    }
    busy: dict[str, list[int]] = {k: [] for k in catalog}
    stats: Counter[str] = Counter(
        dict(submitted=0, attempts=0, nusd=0, denied=0, timely=0)
    )
    check(len(raw["jobs"]) == len(trace.jobs), "job roster")
    check(len(raw["signals"]) == 80, "signal roster")
    pos = 0
    for j, b in enumerate(raw["signals"], 1):
        start = pos
        old = len(busy["mac"])
        private = admitted = denied = eligible = 0
        while pos < len(trace.jobs) and trace.jobs[pos].at_ms <= 15000 * j:
            job = trace.jobs[pos]
            row = raw["jobs"][pos]
            pos += 1
            ms = job.at_ms
            local = job.privacy == "local_only"
            private += local
            eligible += budget >= 1_000_000
            dest = None
            elapsed = cost = 0
            verdict = False
            for k, (service, price, errors) in catalog.items():
                queue = busy[k] = [x for x in busy[k] if x > ms]
                delay = (queue[-1] - ms if queue else 0) + service
                if (
                    (local and k != "mac")
                    or budget < price
                    or delay > 5000
                    or len(queue) >= 17
                    or (k == "mac" and len(queue) >= 12)
                ):
                    continue
                dest = k
                elapsed = delay
                admitted += k == "mac"
                budget -= price
                cost = price
                queue.append(ms + delay)
                verdict = job.difficulty >= errors[int(job.stratum == "multi")]
                break
            denied += dest is None
            expected = dict(
                case=job.case_id,
                ms=ms,
                stratum=job.stratum,
                private=local,
                target=dest,
                elapsed=elapsed,
                nusd=cost,
                timely=verdict,
                remaining=budget,
            )
            check(row == expected, "dispatch, timing, charge or verdict")
            stats.update(
                dict(
                    submitted=1,
                    attempts=int(dest is not None),
                    denied=int(dest is None),
                    timely=int(verdict),
                    nusd=cost,
                )
            )
        busy["mac"] = [x for x in busy["mac"] if x > 15000 * j]
        count = len(busy["mac"])
        clock = trace.epoch + j * 15
        expected_bucket = Bucket(
            Signal(
                clock,
                clock,
                max(0, count - 1),
                (12 - count) * (2**29),
                admitted,
                old + admitted - count,
                admitted * 1_000_000,
                550,
                CONTEXT,
            ),
            pos - start,
            eligible,
            private,
            denied,
            pos - start - admitted - denied,
        )
        check(asdict(expected_bucket) == b, "sensor, eligibility or clock")
    check(pos == len(trace.jobs), "late jobs")
    return stats


def replay(raw: Row, epoch: int, models: tuple[str, ...]) -> dict[int, int]:
    q = {}
    history = []
    records = iter(raw["issued"])
    outcomes = iter(raw["outcomes"])
    check(
        len(raw["issued"]) == len(raw["outcomes"]) == 56 * len(models), "issue roster"
    )
    for j, b in enumerate(raw["signals"], 1):
        t = 15 * j
        sig = Signal(**(b["signal"] | dict(context=CONTEXT)))
        q[t] = int(b["signal"]["queue"])
        history.append(
            Bucket(
                sig,
                b["offered"],
                b["eligible"],
                b["private"],
                b["denied"],
                b["offloaded"],
            )
        )
        if t < 60 or t >= 900:
            continue
        future = [s["signal"] for s in raw["signals"][j : j + 20]]
        observed = dict(
            queue=max(s["queue"] for s in future),
            memory=min(s["headroom_bytes"] for s in future),
            spend=sum(s["spend_nusd"] for s in future),
            latency=550 * (1 + max(s["queue"] for s in future)),
        )
        for model in models:
            r = next(records)
            y = next(outcomes)
            f = forecast(history, epoch + t, model)
            check(
                r["model"] == model
                and r["origin"] == t
                and r["id"] == f.forecast_id
                and r["feature_times"]
                == [[s.observed_at, s.available_at] for s in f.features]
                and all(max(clocks) <= epoch + t for clocks in r["feature_times"])
                and (
                    r["peak"],
                    r["cross"],
                    r["low"],
                    r["nusd"],
                    r["memory"],
                    r["delay"],
                    r["reason"],
                )
                == (
                    f.peak_queue,
                    f.queue_breach_s,
                    f.memory_breach_s,
                    f.spend_nusd,
                    f.min_headroom_bytes,
                    f.latency_ms,
                    f.reason,
                ),
                "causal issue replay",
            )
            projected = dict(
                queue=r["peak"], memory=r["memory"], spend=r["nusd"], latency=r["delay"]
            )
            check(
                y["estimator"] == model
                and y["forecast_id"] == r["id"]
                and y["issued_at"] == epoch + t
                and y["horizon_end"] == y["as_of"] == epoch + t + 300
                and y["observed"] == observed
                and y["predicted"] == projected
                and y["eligible"] == dict.fromkeys(observed, True)
                and not y["intervened"]
                and y["signed_errors"]
                == {k: projected[k] - v for k, v in observed.items()}
                and y["predicted_breach_s"] == dict(queue=r["cross"], memory=r["low"]),
                "mature window",
            )
    return q


def episodes(queue: dict[int, int]) -> list[int]:
    clear = 0
    result = []
    for t in range(15, 901, 15):
        if queue[t] < 8:
            clear += 1
        else:
            if clear >= 4 and t >= 90:
                result.append(t)
            clear = 0
    return result


def matches(
    raw: Row, q: dict[int, int], onsets: list[int], m: str, start: int, stop: int
) -> Row:
    samples = {r["origin"]: r for r in raw["issued"] if r["model"] == m}
    positive = sorted(
        t for t, x in samples.items() if not x["reason"] and x["peak"] >= 8
    )
    alerts = [t for t in positive if t <= 600 and q[t] < 8]
    pre = [t for t in alerts if t < start]
    pending = set(alerts)
    result = []
    for t in onsets:
        credited = {o for o in pending if t - 300 <= o <= t - 30}
        pending -= credited
        first = min(credited, default=None)
        predicted = samples[first]["cross"] if first else None
        err = (
            first + predicted - t
            if predicted is not None and first is not None
            else None
        )
        reaction = min((x - t for x in positive if t <= x <= t + 60), default=None)
        result.append(
            dict(
                onset=t,
                first=first,
                lead=t - first if first else None,
                error=err,
                accurate=err is not None and -30 <= err <= 30,
                reaction=reaction,
            )
        )
    return dict(
        matches=result,
        alerts=alerts,
        pre=pre,
        pre_cross={str(t): samples[t]["cross"] for t in pre},
        unmatched=sorted(pending),
        false=sorted(t for t in pending if not {t - 15, t - 30} & pending),
        missing=sum(bool(x["reason"]) for t, x in samples.items() if t <= 600),
        busy=sum(q[t] >= 8 for t in range(60, 601, 15)),
        busy_positive=sum(q[t] >= 8 and t <= 600 for t in positive),
        response=min((t - start for t in positive if start < t <= stop), default=None),
    )


def reconstruct(
    meta: Row,
    raw: Row,
    traces: dict[str, Trace],
    models: tuple[str, ...],
    accounts: dict[str, Counter[str]],
) -> Row:
    check(
        raw["seed"] == meta["seed"] and set(raw["twins"]) == set(TWINS), "twin identity"
    )
    start = meta["change"]
    stop = start + meta["duration"]
    windows: Row = {}
    prefixes = []
    onsets: dict[str, list[int]] = {}
    clear = True
    for t in TWINS:
        data = raw["twins"][t]
        stats = ledger(traces[t], data)
        accounts.setdefault(meta["kind"] + "_" + t, Counter()).update(stats)
        q = replay(data, traces[t].epoch, models)
        clear = clear and all(v < 8 for ts, v in q.items() if start - 60 < ts <= start)
        onsets[t] = episodes(q)
        prefixes.append([r for r in data["issued"] if r["origin"] <= start])
        windows[t] = {m: matches(data, q, onsets[t], m, start, stop) for m in models}
    check(prefixes[0] == prefixes[1], "paired causal prefix")
    event = min((x for x in onsets["shock"] if start < x <= stop + 15), default=None)
    if event and (
        not clear or any(event - 30 <= t <= event + 30 for t in onsets["placebo"])
    ):
        event = None
    return dict(
        seed=meta["seed"],
        kind=meta["kind"],
        profile=meta["profile"],
        change=start,
        attributed=event,
        twins=windows,
    )


def verify_class(pairs: list[Row], table: Row, chosen: str, seed: int) -> Row:
    metrics = table["metrics"]
    paired = table["paired"]
    attributed = [p for p in pairs if p["attributed"]]
    n = len(attributed)
    alarms = {}
    successes = {}
    fast = sum(
        not any(
            p["change"] < o and p["attributed"] - 300 <= o <= p["attributed"] - 30
            for o in range(60, 601, 15)
        )
        for p in attributed
    )
    check(
        metrics["opportunity"]["too_fast"] == fast and paired["events"] == n,
        "event denominators",
    )
    for m in (*CONTROLS, chosen):
        successes[m] = {
            p["seed"]
            for p in attributed
            if any(
                e["accurate"] and e["onset"] == p["attributed"]
                for e in p["twins"]["shock"][m]["matches"]
            )
        }
        check(
            metrics["attributed"][m]["accurate"] == len(successes[m]),
            "timing numerator",
        )
        alarms[m] = 0
        for t in TWINS:
            entries = [p["twins"][t][m] for p in pairs]
            false = sum(len(a["false"]) for a in entries)
            alarms[m] += false
            actual = metrics[t][m]
            check(
                actual["false_clusters"] == false
                and actual["exposure_s"] == 555 * len(pairs)
                and actual["hits"]
                == sum(e["first"] is not None for a in entries for e in a["matches"])
                and actual["pre_change_alerts"] == sum(len(a["pre"]) for a in entries),
                "episode summary or exposure",
            )
            hits = timely = 0
            for p in attributed:
                view = p["twins"][t][m]
                eligible = [
                    o
                    for o in view["pre"]
                    if p["attributed"] - 300 <= o <= p["attributed"] - 30
                ]
                if eligible:
                    hits += 1
                    o = min(eligible)
                    d = view["pre_cross"][str(o)]
                    timely += d is not None and abs(p["attributed"] - o - d) <= 30
            check(
                metrics["placebo_check"][m][t] == dict(hits=hits, accurate=timely),
                "paired coincidence",
            )
    hours = len(pairs) * 1110 / 3600
    guard = (
        alarms[chosen] / hours <= 4
        and (alarms[chosen] - alarms[PRIMARY[0]]) / hours <= 1
    )
    check(guard == paired["alarm_guard"], "false-alarm rule")
    rng = Random(seed)
    cells = [
        [p["seed"] for p in pairs if p["profile"] == profile] for profile in PROFILES
    ]
    event_ids = {p["seed"] for p in attributed}
    draws: dict[str, list[float]] = {m: [] for m in PRIMARY}
    for _ in range(2400):
        indices = [cell[int(rng.random() * len(cell))] for cell in cells for _ in cell]
        denominator = sum(i in event_ids for i in indices)
        if denominator:
            positive = sum(i in successes[chosen] for i in indices)
            for c in PRIMARY:
                draws[c].append(
                    100
                    * (positive - sum(i in successes[c] for i in indices))
                    / denominator
                )
    support = all(len(cell) >= 12 for cell in cells) and n >= 18
    clears = guard
    for c, values in draws.items():
        comp = paired["comparisons"][c]
        ci = comp["interval_pp"]
        k = len(values)
        values.sort()
        discordant = len(successes[c] ^ successes[chosen])
        point = 100 * (len(successes[chosen]) - len(successes[c])) / n if n else None
        check(
            comp["gain_pp"] == point
            and comp["discordant"] == discordant
            and ci["valid"] == k
            and ci["missing"] == 2400 - k,
            "contrast",
        )
        for key, d in (("ci95", 40), ("adjusted", 160)):
            bounds = (
                [values[ceil(k / d) - 1], values[ceil(k * (1 - 1 / d)) - 1]]
                if k
                else [None, None]
            )
            check(ci[key] == bounds, "paired intervals")
        lo, hi = ci["adjusted"]
        support = support and discordant >= 4 and k >= 2000 and lo != hi
        clears = (
            clears and point is not None and point >= 5 and lo is not None and lo > 0
        )
    expected = (
        "INCONCLUSIVE" if not support else "SUPPORTED" if clears else "NOT_SUPPORTED"
    )
    check(paired["decision"] == expected, "decision")
    return dict(
        pairs=len(pairs),
        events=n,
        primary_intervals=4,
        decision=expected,
        pre_change_mismatches=0,
    )


def inspect(output: Path, split: Split, report: Row, models: tuple[str, ...]) -> Row:
    roster = json.loads((output / "data.json").read_bytes())
    records = json.loads((output / "matches.json").read_bytes())
    check(
        len(records) == len(roster) == 6 * split.repeats == report["pairs"],
        "pair roster",
    )
    rebuilt = []
    accounts: dict[str, Counter[str]] = {}
    with gzip.open(output / "events.jsonl.gz", "rb") as stream:
        for index, (row, stored, line) in enumerate(
            zip(roster, records, stream, strict=True)
        ):
            meta, traces = pair(split, *divmod(index, split.repeats))
            check(encode(meta) == encode(row), "design manifest")
            item = reconstruct(meta, json.loads(line), traces, models, accounts)
            check(item == stored, "warning or attribution ledger")
            rebuilt.append(item)
    check(
        {k: dict(v) for k, v in accounts.items()} == report["accounting"],
        "whole-job ledger",
    )
    return dict(
        classes={
            kind: verify_class(
                [r for r in rebuilt if r["kind"] == kind],
                report["classes"][kind],
                report["model"],
                9800001 + i,
            )
            for i, kind in enumerate(("gradual", "surprise"))
        },
        accounting=accounts,
        signals=len(roster) * 160,
        forecast_joins=len(roster) * 112 * len(models),
        basis="Independent FIFO, clock, charge, verdict, episode matching, attribution, placebo and paired interval calculations. Reuses the frozen generator and issue estimators for input and forecast replay.",
    )


def audit(output: Path) -> Row:
    report = json.loads((output / "summary.json").read_bytes())
    selection = json.loads(Path("reports/r05/spikes/selection.json").read_bytes())
    check(
        report["model"] == selection["model"] and report["model"] in VARIANTS,
        "frozen model",
    )
    return inspect(
        output,
        Split(600, 9700000, selection["repeats"]),
        report,
        (*CONTROLS, report["model"]),
    )
