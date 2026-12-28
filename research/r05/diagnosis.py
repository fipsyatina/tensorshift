"""Rebuild the development baseline from R04 events, without its analysis functions."""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from collections.abc import Iterator
from fractions import Fraction
from itertools import groupby
from math import sqrt
from pathlib import Path
from statistics import mean

from .study import Record, check_r04, digest, encode, read

POLICY = Path("reports/predictive-v2")
FORECAST = Path("reports/forecast-v2")
PRIMARY = range(60, 601, 15)
MODELS = ("persistence-v1", "trend-v1", "flow-smooth-v2")
PROFILES = ("steady", "burst", "overload")
PRICES = {"mac": 1_000_000, "gpu": 2_000_000, "api": 4_000_000, None: 0}


def check(condition: bool, label: str) -> None:
    if not condition:
        raise ValueError(f"R04 audit mismatch: {label}")


def inputs(folder: Path) -> Record:
    check_r04()
    anchors = {
        POLICY
        / "manifest.json": "267875d358da337c826c4caa40f8f0a1f4e2f60cd50f03c4c35ef5ba6ca6824a",
        FORECAST
        / "manifest.json": "f2baceb6812c6422e015014fca0f34a6235e55113cadb8ed23f38858cacac1d8",
        FORECAST
        / "local/trace.json": "d10c409f1f6c616acd55aedf5b3bfc8ec9d97c7ae8cd16b7e84357990158e36c",
        FORECAST
        / "local/summary.json": "661a1a04db37be1de3577c6e86353fbf2fd8ee0aa9ef500485465e82afbdf0aa",
    }
    for path, expected in anchors.items():
        check(digest(path) == expected, str(path))
    check(
        digest(folder / "manifest.json") == anchors[POLICY / "manifest.json"],
        "manifest",
    )
    manifest = read(folder / "manifest.json")
    passive = read(FORECAST / "manifest.json")
    check(
        manifest["traces"] == passive["traces"] and len(manifest["traces"]) == 36,
        "trace roster",
    )
    for root, pin in ((folder, manifest), (FORECAST, passive)):
        for name, value in pin["hashes"].items():
            check(digest(root / name) == value, name)
    return manifest


def lines(folder: Path, key: str) -> Iterator[Record]:
    with gzip.open(folder / f"{key}.jsonl.gz") as stream:
        for line in stream:
            yield json.loads(line)


def funnel(group: list[Record]) -> Counter[str]:
    """A same-ms identity exchange preserves physical positions, costs and deadlines."""
    gpu = [r for r in group if r["target"] == "gpu"]
    single = [r for r in gpu if r["stratum"] == "single" and not r["private"]]
    partners = [
        r
        for r in group
        if r["target"] == "mac" and not r["private"] and r["stratum"] == "multi"
    ]
    # All four target/stratum calibration rates pass. Both public jobs have
    # identical deadline, execution cost by position, memory and context bounds.
    pairs = min(len(single), len(partners))
    return Counter(
        gpu=len(gpu),
        necessary=sum(r["baseline"] == "gpu" for r in gpu),
        public_single=len(single),
        other_gpu=len(gpu) - len(single),
        co_present_multi=len(partners) if single else 0,
        no_partner=len(single) - pairs,
        feasible=pairs,
        executed=0,
        changed=0,
    )


def weighted(counts: dict[str, Counter[str]], hist: dict[str, Counter[int]]) -> Record:
    total: Counter[str] = Counter()
    for profile in PROFILES:
        counts[profile].update(
            {"gpu": 0, "mac": 0, "api": 0, "denied": 0, "private_wins": 0}
        )
        total.update(counts[profile])
    mass: dict[int, Fraction] = defaultdict(Fraction)
    rate = cost = Fraction(0)
    for p in PROFILES:
        n = counts[p]["offers"]
        check(n == sum(hist[p].values()) > 0, "latency denominator")
        rate += Fraction(counts[p]["wins"], n)
        cost += Fraction(counts[p]["nusd"], n)
        for t, k in hist[p].items():
            mass[t] += Fraction(k, n)
    cumulative = Fraction(0)
    for t in sorted(mass):
        cumulative += mass[t]
        if cumulative * 20 >= 57:
            return dict(
                counts=total,
                by_profile=counts,
                timely=float(rate / 3),
                spend_per_offer=float(cost / 3),
                cost_per_success=float(cost / rate) if rate else None,
                p95_ms=t,
            )
    raise ValueError("Missing percentile")


def routing(folder: Path, manifest: Record) -> Record:
    arms = manifest["freeze"]["design"]["arms"]
    stats = {arm: {p: Counter[str]() for p in PROFILES} for arm in arms}
    hist = {arm: {p: Counter[int]() for p in PROFILES} for arm in arms}
    events = lines(folder, "jobs")
    arrivals = lines(folder, "arrivals")
    # The archive writes the entire passive block before rotating any arms.
    for trace in manifest["traces"]:
        for _ in range(trace["submitted"]):
            check(
                next(events)["run"] == str(trace["seed"]) + "-shadow", "passive block"
            )
    for t in manifest["traces"]:
        seed, profile = t["seed"], t["profile"]
        offers = [next(arrivals) for _ in range(t["submitted"])]
        check(all(r["seed"] == seed for r in offers), "schedule")
        for arm in t["arms"]:
            rows = [next(events) for _ in offers]
            c = stats[arm][profile]
            balance = 8_000_000_000
            for offer, r in zip(offers, rows, strict=True):
                target = r["target"]
                check(
                    r["run"] == f"{seed}-{arm}"
                    and all(
                        offer[k] == r[k] for k in ("ms", "stratum", "private", "case")
                    ),
                    "matched job",
                )
                balance -= PRICES[target]
                check(
                    balance >= 0
                    and balance == r["remaining"]
                    and r["nusd"] == PRICES[target],
                    "receipt",
                )
                check(not r["private"] or target in ("mac", None), "privacy")
                check(
                    0 <= r["elapsed"] <= 5000
                    and (target is None) == (r["elapsed"] == 0)
                    and (target is not None or not r["timely"]),
                    "terminal time",
                )
                c["offers"] += 1
                c["wins"] += r["timely"]
                c["private_wins"] += r["private"] and r["timely"]
                c["diverted"] += r["baseline"] != target
                c["nusd"] += r["nusd"]
                c[target or "denied"] += 1
                hist[arm][profile][r["elapsed"]] += 1
            if arm in ("reactive", "v2"):
                # Slots already counted as targets above.
                for _, batch in groupby(rows, key=lambda x: x["ms"]):
                    f = funnel(list(batch))
                    del f["gpu"]
                    c.update(f)
    check(next(arrivals, None) is None and next(events, None) is None, "trailing jobs")
    results = {a: weighted(stats[a], hist[a]) for a in arms}
    old = read(folder / "report.json")["comparison"]["totals"]["mix"]
    for a, r in results.items():
        actual = old[a]["all"]
        check(
            actual["submitted"] == r["counts"]["offers"] == 47242
            and actual["timely_verified"] == r["counts"]["wins"]
            and actual["known_nusd"] == r["counts"]["nusd"]
            and abs(actual["timely_rate"] - r["timely"]) < 1e-12
            and abs(actual["cost_per_timely_nusd"] - r["cost_per_success"]) < 1e-6
            and actual["p95_ms"] == r["p95_ms"],
            a,
        )
    return results


def match(queue: dict[int, int], issues: dict[int, int | None]) -> Record:
    """Assign the first useful alert once. Detection at onset is separate."""
    check(set(issues) == set(PRIMARY), "primary origins")
    onsets = [
        s
        for s in range(90, 901, 15)
        if queue[s] >= 8 and max(queue[i] for i in range(s - 60, s, 15)) < 8
    ]
    earliest: dict[int, int] = {}
    false = []
    for t in PRIMARY:
        if queue[t] >= 8 or issues[t] is None:
            continue
        future = [s for s in onsets if t + 30 <= s <= t + 300]
        if future:
            earliest.setdefault(future[0], t)
        else:
            false.append(t)
    episodes = []
    for s in onsets:
        first = earliest.get(s)
        offset = issues[first] if first is not None else None
        error = first + offset - s if first is not None and offset is not None else None
        reaction = next(
            (x - s for x in PRIMARY if s <= x <= s + 60 and issues[x] is not None), None
        )
        episodes.append(
            dict(
                onset_s=s,
                first_s=first,
                signed_error_s=error,
                reaction_s=reaction,
                observable=s <= 600,
            )
        )
    return dict(
        episodes=episodes,
        clusters=sum(i == 0 or x - false[i - 1] > 30 for i, x in enumerate(false)),
    )


def warnings(folder: Path, manifest: Record) -> Record:
    epochs = {str(t["seed"]) + "-shadow": t["epoch"] for t in manifest["traces"]}
    histories: dict[str, dict[int, int]] = defaultdict(dict)
    forecasts: dict[tuple[str, str], dict[int, int | None]] = defaultdict(dict)
    for r in lines(folder, "signals"):
        run = r["run"]
        if run in epochs:
            s = r["signal"]
            histories[run][s["observed_at"] - epochs[run]] = s["queue"]
    for r in lines(folder, "issued"):
        run = r["run"]
        if run in epochs:
            f = r["prediction"]
            t = f["issued_at"] - epochs[run]
            if t in PRIMARY:
                forecasts[run, f["estimator"]][t] = f["queue_breach_s"]
    reports: Record = {}
    comparison = read(folder / "forecast.json")["episodes"]["all"]
    for model in MODELS:
        counts: Counter[str] = Counter()
        table = []
        for trace in manifest["traces"]:
            run = str(trace["seed"]) + "-shadow"
            r = match(histories[run], forecasts[run, model])
            counts["clusters"] += r["clusters"]
            for episode in r["episodes"]:
                stress = trace["profile"] == "burst" and 720 < episode["onset_s"] <= 750
                hit = episode["first_s"] is not None
                close = hit and abs(episode["signed_error_s"]) <= 30
                counts["events"] += 1
                counts["hits"] += hit
                counts["timed"] += close
                counts["stress_events"] += stress
                counts["stress_hits"] += stress and hit
                counts["stress_timed"] += stress and close
                counts["observable"] += episode["observable"]
                counts["reacted"] += episode["reaction_s"] is not None
                counts["at_onset"] += episode["reaction_s"] == 0
                table.append(
                    dict(
                        **episode,
                        profile=trace["profile"],
                        seed=trace["seed"],
                        stress=stress,
                    )
                )
        check(
            (counts["events"], counts["hits"], counts["clusters"])
            == tuple(comparison[model][k] for k in ("events", "hits", "false_alarms")),
            model,
        )
        reports[model] = dict(counts=counts, table=table)
    return reports


def diagnose(folder: Path) -> Record:
    manifest = inputs(folder)
    results = routing(folder, manifest)
    v2, base = results["v2"], results["reactive"]
    opportunity = {}
    for name in ("reactive", "v2"):
        groups = list(results[name]["by_profile"].values())
        # Fixed slot counts. Disjoint independent uniform draws, unchanged timeliness.
        opportunity[name] = dict(
            optimistic_pp=mean(g["public_single"] / g["offers"] for g in groups),
            conditional_sd_pp=100
            / 3
            * sqrt(
                sum(
                    g["public_single"] * (0.02 * 0.98 + 0.01 * 0.99) / g["offers"] ** 2
                    for g in groups
                )
            ),
            all_gpu_relaxation_pp=mean(g["gpu"] / g["offers"] for g in groups),
        )
    local = read(FORECAST / "local/trace.json")
    premium = v2["cost_per_success"] - base["cost_per_success"]
    return dict(
        routing=results,
        v2_minus_reactive=dict(
            simulated_nusd_per_timely=premium,
            premium_pct=100 * premium / base["cost_per_success"],
            raw={
                k: v2["counts"][k] - base["counts"][k]
                for k in ("nusd", "gpu", "mac", "wins", "private_wins", "denied")
            },
        ),
        warnings=warnings(folder, manifest),
        opportunity=opportunity,
        breakeven_pp=100
        * (v2["spend_per_offer"] / base["cost_per_success"] - v2["timely"]),
        local=dict(
            offers=len(local["jobs"]),
            timely=sum(j["timely_verified"] for j in local["jobs"]),
            total_samples=len(local["samples"]),
        ),
        roster=dict(
            traces=len(manifest["traces"]),
            arms=len(results),
            offers=sum(r["counts"]["offers"] for r in results.values()),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, default=Path("runs/r04/final"))
    print(encode(diagnose(parser.parse_args().logs)).decode(), end="")
