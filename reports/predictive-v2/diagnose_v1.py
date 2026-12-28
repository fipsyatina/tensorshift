"""Audit R02/R03 archives read-only. Emit deterministic development evidence to stdout."""

import gzip
import json
from collections import Counter, defaultdict
from collections.abc import Iterator
from itertools import groupby
from pathlib import Path
from statistics import fmean
from typing import Any

from tensorshift.evaluation.paired import PROFILES, STRATA, compare
from tensorshift.evaluation.predictive import cohort
from tensorshift.forecasting.score import summary

type Row = dict[str, Any]
type Index = dict[tuple[str, str], Row]

ROOT = Path(__file__).resolve().parents[1]
R02, R03 = ROOT / "forecast-v1", ROOT / "predictive-v1"
ARMS = ("reactive", "predictive")
GIB, UNIT = 1 << 30, 1_000_000


def rows(name: str) -> Iterator[Row]:
    with gzip.open(R03 / (name + ".jsonl.gz")) as file:
        yield from map(json.loads, file)


def check(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def ratio(num: int | float, den: int | float) -> float | None:
    return num / den if den else None


def windows(pairs: list[tuple[Row, Row]]) -> Row:
    """Use only the last available feature to classify current breaches."""
    counts: Counter[str] = Counter()
    leads = []
    errors = []
    spend_errors = []
    for fc, obs in pairs:
        check(
            fc["issued_at"] == obs["issued_at"]
            and fc["horizon_end"] == obs["horizon_end"],
            "Time mismatch",
        )
        if not obs["eligible"]["queue"]:
            counts[
                "intervened"
                if obs["status"] == "mature" and obs["intervened"]
                else "other_excluded"
            ] += 1
            continue
        last = fc["features"][-1]
        check(
            last["observed_at"] == fc["issued_at"]
            and last["available_at"] <= fc["issued_at"],
            "Feature clock",
        )
        threshold = fc["context"]["queue_limit"]
        hit = fc["peak_queue"] >= threshold
        actual = obs["observed"]["queue"] >= threshold
        current = last["queue"] >= threshold
        label = ("current_" if current else "below_") + (
            ("tp" if actual else "fp") if hit else ("fn" if actual else "tn")
        )
        counts[label] += 1
        if hit and actual and not current:
            leads.append(obs["breach_s"]["queue"])
        errors.append(fc["peak_queue"] - obs["observed"]["queue"])
        if obs["eligible"]["spend"]:
            spend_errors.append(fc["spend_nusd"] - obs["observed"]["spend"])
    return dict(
        scheduled=len(pairs),
        comparable=len(errors),
        counts=counts,
        mean_lead_below_s=fmean(leads) if leads else None,
        queue_mae=fmean(map(abs, errors)) if errors else None,
        queue_bias=fmean(errors) if errors else None,
        spend_comparable=len(spend_errors),
        spend_mae_nusd=fmean(map(abs, spend_errors)) if spend_errors else None,
        spend_bias_nusd=fmean(spend_errors) if spend_errors else None,
    )


def passive() -> Row:
    report = json.loads((R02 / "report.json").read_text())
    issued = {
        r["forecast_id"]: r
        for r in map(json.loads, (R02 / "issued.jsonl").read_text().splitlines())
    }
    outcomes = list(map(json.loads, (R02 / "outcomes.jsonl").read_text().splitlines()))
    result: Row = {}
    for split, period in report["periods"].items():
        result[split] = {}
        for model, expected in period["models"].items():
            subset = [
                r
                for r in outcomes
                if period["start"] <= r["issued_at"]
                and r["horizon_end"] < period["end_exclusive"]
                and r["estimator"] == model
            ]
            metrics = summary(subset)
            for key, row in metrics.items():
                check(row.items() <= expected[key].items(), "R02 summary mismatch")
            result[split][model] = windows(
                [(issued[o["forecast_id"]], o) for o in subset]
            )
    return result


def forecast_archive() -> tuple[Index, dict[str, int], Row]:
    issued: Index = {}
    starts: dict[str, int] = {}
    for row in rows("issued"):
        run, fc = row["run"], row["forecast"]
        starts.setdefault(run, fc["issued_at"] - 15)
        key = run, fc["forecast_id"]
        check(key not in issued, "Duplicate forecast")
        issued[key] = fc
    results = {}
    for row in rows("outcomes"):
        run, obs = row["run"], row["outcome"]
        key = run, obs["forecast_id"]
        check(key not in results, "Duplicate outcome")
        results[key] = obs
    check(results.keys() == issued.keys(), "Missing forecast/outcome")
    archived = json.loads((R03 / "report.json").read_text())["forecast_errors"]
    groups: dict[str, list[tuple[Row, Row]]] = defaultdict(list)
    for (run, fid), fc in issued.items():
        profile, _, arm = run.split("-")
        phase = "drain" if fc["horizon_end"] > starts[run] + 600 else "full"
        for name in (arm, f"{arm}_{phase}", f"{arm}_{profile}_{phase}"):
            groups[name].append((fc, results[run, fid]))
    for arm in ARMS:
        check(
            summary([r for _, r in groups[arm]]) == archived[arm],
            "R03 forecast summary mismatch",
        )
    return issued, starts, {k: windows(v) for k, v in groups.items()}


def region(fc: Row | None, now: int) -> str:
    if fc is None or fc["reason"] or not fc["issued_at"] <= now <= fc["valid_until"]:
        return "absent"
    q, memory, cost = fc["peak_queue"], fc["min_headroom_bytes"], fc["spend_nusd"]
    flags = [
        name
        for name, flag in (
            ("queue", q >= 8),
            ("memory", memory < 2 * GIB),
            ("spend", cost >= 600 * UNIT),
        )
        if flag
    ]
    if flags:
        return "+".join(flags)
    return (
        "recovered"
        if q <= 5 and memory >= 3 * GIB and cost <= 500 * UNIT
        else "between"
    )


def controller(jobs: list[Row], issued: Index, start: int, stats: Row) -> None:
    """Reconstruct pressure on every arrival, including denials and private jobs."""
    entered = None
    state = stats["state"]
    for job in jobs:
        ms, run = job["ms"], job["run"]
        now = start + ms // 1000
        fc = issued[run, job["forecast"]] if job["forecast"] else None
        # Sampling follows all jobs at the right boundary of the bucket.
        offset = ((ms - 1) // 15000) * 15
        check(
            (fc["issued_at"] - start if fc else 0) == offset, "Archive issue alignment"
        )
        event = region(fc, now)
        if entered is None:
            if event not in {"absent", "between", "recovered"}:
                entered = ms
                stats["entries"][event] += 1
        elif event == "absent" or (
            event == "recovered" and ms // 1000 - entered // 1000 >= 30
        ):
            check(event == "recovered", "Unexpected expiry")
            duration = ms - entered
            state["pressure_ms"] += duration
            state["exits"] += 1
            state["exits_under_30000_ms"] += int(duration < 30000)
            if duration < state.get("min_exit_ms", duration + 1):
                state["min_exit_ms"] = duration
                stats["shortest_completed_dwell"] = dict(
                    run=run,
                    entry_ms=entered,
                    exit_ms=ms,
                    entry_clock_s=start + entered // 1000,
                    exit_clock_s=now,
                )
            entered = None
        redirected = job["reason"] == "forecast_pressure"
        alternative = job["reactive_at_decision"]
        check(
            redirected == (job["target"] != alternative),
            "Inconsistent local comparison",
        )
        # In these archives API capacity and available budget always cover a permitted alternate.
        check(
            redirected
            == (entered is not None and alternative == "mac" and not job["private"]),
            "Controller replay mismatch",
        )
        if entered is not None:
            state["pressure_jobs"] += 1
            if redirected:
                stats["diversions"][event] += 1
                if ms // 1000 - entered // 1000 >= 30:
                    state["diversions_after_minimum_dwell"] += 1
                check(job["target"] in ("gpu", "api"), "Unexpected target")
    if entered is not None:
        state["pressure_ms"] += 600000 - entered
        state["censored_at_600s"] += 1
    state["offering_ms"] += 600000


def capacity_bound(events: list[Row], service_ms: int) -> int:
    """Relax all constraints except serial FIFO service and the attempt deadline.

    Earliest feasible job first minimizes completion time for each accepted
    prefix length. Each job has identical service and relative deadline.
    """
    tail = accepted = 0
    for r in events:
        finish = max(tail, r["ms"]) + service_ms
        if finish <= r["ms"] + 5000:
            accepted += 1
            tail = finish
    return accepted


def trace_metrics(events: list[Row], config: Row, signals: list[Row]) -> Counter[str]:
    result: Counter[str] = Counter(api=0, api_timely=0, denied=0, private_denied=0)
    services = config["service_ms"]
    prices = {t["target_id"]: t["quote_nusd"] for t in config["targets"]}
    tail = dict.fromkeys(services, 0)
    budget = config["run_cap"]
    buckets = Counter()
    for r in events:
        dest, ms = r["target"], r["ms"]
        result["submitted"] += 1
        result["private"] += r["private"]
        result["private_timely"] += r["private"] and r["timely"]
        result["timely"] += r["timely"]
        result["spend_nusd"] += r["nusd"]
        budget -= r["nusd"]
        check(
            r["remaining"] == budget >= 0 and r["nusd"] <= config["job_cap"],
            "Budget mismatch",
        )
        if not dest:
            check(
                not r["nusd"] and not r["timely"] and not r["elapsed"],
                "Denial mismatch",
            )
            result["denied"] += 1
            result["private_denied"] += r["private"]
            continue
        check(dest == "mac" or not r["private"], "Private send")
        wait = max(0, tail[dest] - ms)
        elapsed = wait + services[dest]
        check(
            r["elapsed"] == elapsed <= 5000 and r["nusd"] == prices[dest],
            "Service or receipt mismatch",
        )
        tail[dest] = ms + elapsed
        result[dest] += 1
        result["service_ms"] += services[dest]
        result["wait_ms"] += wait
        result["attempts"] += 1
        result["paid_failures"] += not r["timely"]
        result[dest + "_timely"] += r["timely"]
        if dest == "mac":
            buckets[(ms - 1) // 15000] += 1
    check(
        len(signals) == 60
        and all(buckets[i] == s["arrivals"] for i, s in enumerate(signals)),
        "Mac admissions mismatch",
    )
    result["hidden"] = result["submitted"] - result["mac"]
    result["mac_capacity_bound"] = capacity_bound(events, services["mac"])
    check(result["mac"] <= result["mac_capacity_bound"], "Capacity mismatch")
    return result


def economics(r: Row, p: Row) -> Row:
    """Hold observed allocations and verdicts fixed for these feasibility diagnostics."""
    delta = {
        k: p[k] - r[k]
        for k in (
            "timely",
            "spend_nusd",
            "denied",
            "attempts",
            "mac",
            "gpu",
            "api",
            "private_timely",
            "paid_failures",
        )
    }
    total = delta["spend_nusd"]
    gains = delta["timely"]
    # Solve (constant_p + gpu_quote * gpu_p) / wins_p = cost_r / wins_r,
    # repricing both sides and leaving the Mac and API quotes at rc1.
    quote = ratio(
        UNIT
        * (
            (r["mac"] + 4 * r["api"]) * p["timely"]
            - (p["mac"] + 4 * p["api"]) * r["timely"]
        ),
        p["gpu"] * r["timely"] - r["gpu"] * p["timely"],
    )
    return dict(
        delta=delta,
        min_spend_at_reactive_attempts_nusd=UNIT
        * (r["attempts"] + max(0, r["attempts"] - r["mac_capacity_bound"])),
        extra_nusd_per_additional_timely=total / gains if gains > 0 else None,
        fixed_routes_break_even_gpu_nusd=quote,
        predictive_cost_per_success_if_all_attempts_correct=ratio(
            p["spend_nusd"], p["attempts"]
        ),
        reactive_cost_per_success=ratio(r["spend_nusd"], r["timely"]),
        predictive_cost_per_success=ratio(p["spend_nusd"], p["timely"]),
    )


def diagnose() -> Row:
    config = json.loads((R03 / "manifest.json").read_text())
    archive = json.loads((R03 / "report.json").read_text())["comparison"]
    issued, starts, forecasts = forecast_archive()
    signals: dict[str, list[Row]] = defaultdict(list)
    for record in rows("signals"):
        signals[record["run"]].append(record["signal"])
    pressure: Row = {
        p: dict(state=Counter(), entries=Counter(), diversions=Counter())
        for p in PROFILES
    }
    metrics: dict[str, dict[str, Counter[str]]] = {
        p: {a: Counter() for a in ARMS} for p in (*PROFILES, "pooled")
    }
    rebuilt = []
    archived_runs = json.loads((R03 / "runs.json").read_text())
    index = {
        (r["profile"], r["repeat"]): r["arrivals_digest"] for r in config["traces"]
    }
    paired = {}
    transitions = {p: Counter() for p in PROFILES}
    for run, group in groupby(rows("jobs"), key=lambda r: r["run"]):
        profile, rep, arm = run.split("-")
        events = list(group)
        key = profile, int(rep)
        for stratum in STRATA:
            rebuilt.append(
                dict(
                    policy=arm,
                    profile=profile,
                    repeat=int(rep),
                    arrivals_digest=index[key],
                    **cohort(events, stratum),
                )
            )
        if arm not in ARMS:
            continue
        if arm == "predictive":
            controller(events, issued, starts[run], pressure[profile])
        current = trace_metrics(events, config, signals[run])
        current["switches"] = rebuilt[-len(STRATA)]["switches"]
        for name in (profile, "pooled"):
            metrics[name][arm].update(current)
        if key in paired:
            other = paired.pop(key)
            r, p = (events, other) if arm == "reactive" else (other, events)
            for x, y in zip(r, p, strict=True):
                check(
                    all(x[k] == y[k] for k in ("case", "ms", "stratum", "private")),
                    "Mismatched pair",
                )
                transitions[profile][
                    f"{x['target'] or 'denied'}_to_{y['target'] or 'denied'}"
                ] += 1
        else:
            paired[key] = events
    check(
        not paired and rebuilt == archived_runs and compare(rebuilt) == archive,
        "R03 paired comparison mismatch",
    )
    effects = {k: economics(v["reactive"], v["predictive"]) for k, v in metrics.items()}
    weighted = {
        a: {
            k: fmean(metrics[p][a][k] / metrics[p][a]["submitted"] for p in PROFILES)
            for k in metrics["pooled"][a]
        }
        for a in ARMS
    }
    effects["equal_profile_per_submission"] = economics(
        weighted["reactive"], weighted["predictive"]
    )
    for arm in ARMS:
        reported = archive["totals"]["mix"][arm]["all"]
        check(
            abs(
                effects["equal_profile_per_submission"][arm + "_cost_per_success"]
                - reported["cost_per_timely_nusd"]
            )
            < 1e-6,
            "Mixture mismatch",
        )
    return dict(
        evidence="Historical simulated development only",
        r02=passive(),
        r03_forecasts=forecasts,
        pressure=pressure,
        counts=metrics,
        economics=effects,
        paired_transitions=transitions,
        mixture={a: archive["totals"]["mix"][a]["all"] for a in ARMS},
        paired_differences=archive["paired_differences"],
    )


if __name__ == "__main__":
    print(json.dumps(diagnose(), indent=2, sort_keys=True, allow_nan=False))
