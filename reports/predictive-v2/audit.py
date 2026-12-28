"""Reconcile raw R04 logs independently of the simulator. No fitting or inference."""

import argparse
import gzip
import json
from collections import Counter, deque
from hashlib import sha256
from pathlib import Path

ARMS = [
    "local",
    "api_only",
    "reactive",
    "v1",
    "new_original",
    "trend_selective",
    "v2",
    "disabled",
]
PRICE = {"mac": 1_000_000, "gpu": 2_000_000, "api": 4_000_000}
SERVICE = {"mac": 550, "gpu": 290, "api": 140}
SELECTIVE = {"trend_selective", "v2", "disabled"}
UNIT = 1 << 29
LOGS = ("arrivals", "jobs", "issued", "outcomes", "signals")


def verify_manifest(path, manifest, lock, traces):
    files = {
        "report.json",
        "forecast.json",
        "freeze.json",
        "samples.json.gz",
        "runs.json.gz",
    }
    files.update(name + ".jsonl.gz" for name in LOGS)
    check(
        manifest["freeze"] == lock
        and manifest["traces"] == traces
        and set(manifest["hashes"]) == files
        and all(
            sha256((path / name).read_bytes()).hexdigest() == manifest["hashes"][name]
            for name in files
        ),
        "Manifest mismatch",
    )


def check(ok, message):
    if not ok:
        raise ValueError(message)


def encode(row):
    return (
        json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def records(path):
    with gzip.open(path) as file:
        yield from map(json.loads, file)


def outcomes(run, epoch, models, history, streams, changes, counts):
    ids = {}
    for t in range(60, 900, 15):
        i = t // 15
        features = history[i - 3 : i]
        window = [b["signal"] for b in history[i : i + 20]]
        changed = any(t * 1000 < ms <= (t + 300) * 1000 for ms in changes)
        peak = max(s["queue"] for s in window)
        actual = dict(
            queue=peak,
            memory=min(s["headroom_bytes"] for s in window),
            latency=(peak + 1) * 550,
            spend=sum(s["spend_nusd"] for s in window),
        )
        for m in models:
            snapshot = next(streams["issued"])
            o = next(streams["outcomes"])
            f = snapshot["prediction"]
            fid = sha256(encode([run, f | {"forecast_id": ""}, features])).hexdigest()
            check(
                snapshot["run"] == run == o["run"]
                and f["forecast_id"] == fid == o["forecast_id"]
                and f["estimator"] == m == o["estimator"]
                and snapshot["buckets"] == features
                and f["features"] == [b["signal"] for b in features]
                and f["reason"] is None,
                "Forecast or feature join",
            )
            check(
                f["issued_at"] == o["issued_at"] == epoch + t
                and f["valid_until"] == epoch + t + 30
                and f["horizon_end"]
                == o["horizon_end"]
                == o["as_of"]
                == epoch + t + 300
                and o["origin"] == t
                and o["period"] == ("primary" if t <= 600 else "drain")
                and o["current"] == features[-1]["signal"]["queue"],
                "Forecast clock",
            )
            predicted = dict(
                queue=f["peak_queue"],
                memory=f["min_headroom_bytes"],
                latency=f["latency_ms"],
                spend=f["spend_nusd"],
            )
            check(
                o["observed"] == actual
                and o["predicted"] == predicted
                and o["status"] == "mature"
                and not o["pending_receipt"]
                and set(o["intervened"]) == (set(actual) if changed else set())
                and o["eligible"] == dict.fromkeys(actual, not changed)
                and o["signed_errors"]
                == {
                    k: None if changed else predicted[k] - v for k, v in actual.items()
                },
                "Mature values or intervention mismatch",
            )
            ids[t, m] = fid
            counts["forecast_joins"] += 1
            counts["intervened"] += changed
    return ids


def verify_cohorts(events, rows, trace, arm):
    for label in ("all", "single", "multi", "private"):
        r = next(rows)
        group = [
            j
            for j in events
            if label == "all"
            or j["stratum"] == label
            or label == "private"
            and j["private"]
        ]
        sent = [j["target"] for j in group if j["target"]]
        elapsed = [j["elapsed"] for j in group]
        timely = [j["elapsed"] for j in group if j["timely"]]
        expected = dict(
            profile=trace["profile"],
            repeat=trace["repeat"],
            policy=arm,
            stratum=label,
            arrivals_digest=trace["arrivals_digest"],
            submitted=len(group),
            attempts=len(sent),
            denied=len(group) - len(sent),
            timely_verified=len(timely),
            known_nusd=sum(j["nusd"] for j in group),
            switches=sum(x != y for x, y in zip(sent, sent[1:])),
            elapsed_ms=elapsed,
            timely_elapsed_ms=timely,
            unknown_charges=0,
            privacy_violations=0,
            cap_violations=0,
            late=0,
            verified_coverage=1.0,
            p95_ms=sorted(elapsed)[(19 * len(elapsed) - 1) // 20],
            **{k: sent.count(k) for k in PRICE},
        )
        check(all(r[k] == v for k, v in expected.items()), "Cohort mismatch")


def audit_run(trace, arm, arrivals, streams, models, stats, metadata):
    run = metadata["run"]
    check(run == f"{trace['seed']}-{arm}", "Run order")
    events = [next(streams["jobs"]) for _ in arrivals]
    changes = [j["ms"] for j in events if j["target"] != j["baseline"]]
    history = []
    for end in range(15, 1201, 15):
        bucket = next(streams["signals"])
        s = bucket["signal"]
        check(
            bucket.pop("run") == run
            and s["observed_at"] == s["available_at"] == trace["epoch"] + end
            and s["context"]["target"] == "mac"
            and s["context"]["pool"] == "unified"
            and s["service_ms"] == 550,
            "Signal clock",
        )
        history.append(bucket)
    ids = outcomes(run, trace["epoch"], models, history, streams, changes, stats)
    queues = {k: deque() for k in SERVICE}
    budget = 8_000_000_000
    i = prev = 0
    last = {}
    trajectory = sha256()
    for b, bucket in enumerate(history, 1):
        end = b * 15000
        start = i
        mac = queues["mac"]
        while i < len(events) and events[i]["ms"] <= end:
            j = events[i]
            a = arrivals[i]
            i += 1
            target, ms = j["target"], j["ms"]
            check(
                j["run"] == run
                and all(j[k] == a[k] for k in ("case", "ms", "private", "stratum")),
                "Unpaired arrival",
            )
            for q in queues.values():
                while q and q[0] <= ms:
                    q.popleft()
            wait = {k: q[-1] - ms if q else 0 for k, q in queues.items()}
            eligible = [
                k
                for k in PRICE
                if (arm != "local" or k == "mac")
                and (arm != "api_only" or k == "api")
                and (not j["private"] or k == "mac")
                and wait[k] + SERVICE[k] <= 5000
                and len(queues[k]) < 17
                and PRICE[k] <= budget
                and (k != "mac" or len(mac) < 12)
            ]
            base = eligible[0] if eligible else None
            check(
                j["baseline"] == base
                and j["mac_wait_ms"] == wait["mac"]
                and target in (eligible or [None]),
                "Eligibility or deadline",
            )
            cost = PRICE.get(target, 0)
            budget -= cost
            elapsed = wait[target] + SERVICE[target] if target else 0
            check(
                type(j["timely"]) is bool
                and (target or not j["timely"])
                and j["elapsed"] == elapsed
                and j["nusd"] == cost <= 4_000_000
                and j["remaining"] == budget >= 0,
                "Attempt or charge mismatch",
            )
            if target:
                queues[target].append(ms + elapsed)
            origin = ((ms - 1) // 15000) * 15
            expected = (
                ids.get((origin, models[0])) if models and arm != "shadow" else None
            )
            check(j["forecast"] == expected, "Decision forecast join")
            if arm == "shadow":
                check(
                    target == base and set(j["detail"]) == set(models),
                    "Shadow changed serving",
                )
                for m, d in j["detail"].items():
                    check(
                        d["forecast"] == ids.get((origin, m))
                        and d["target"] in (eligible or [None]),
                        "Shadow proposal",
                    )
                    if d["target"] != base:
                        check(
                            ms > 60000
                            and ms - last.get(m, 0) >= 2000
                            and base == "mac",
                            "Shadow rate limit",
                        )
                        last[m] = ms
            if target != base:
                check(
                    base == "mac"
                    and ms > 60000
                    and target == eligible[1]
                    and (expected or arm == "disabled"),
                    "Unauthorized diversion",
                )
                if arm in SELECTIVE:
                    detail = j["detail"]
                    check(
                        ms - last.get(arm, 0) >= 2000
                        and detail["benefit_nusd"]
                        > detail["incremental_nusd"]
                        == cost - PRICE["mac"]
                        and wait["mac"] >= 3450
                        and (arm != "disabled" or wait["mac"] >= 4000),
                        "Diversion limit or premium",
                    )
                    last[arm] = ms
            trajectory.update(
                encode(
                    {
                        k: j[k]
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
            )
            stats["attempts"] += int(bool(target))
            stats["timely"] += j["timely"]
            stats["private"] += j["private"]
            stats["known_nusd"] += cost
        while mac and mac[0] <= end:
            mac.popleft()
        group = events[start:i]
        targets = Counter(j["target"] for j in group)
        s = bucket["signal"]
        check(
            bucket["offered"] == bucket["eligible"] == len(group)
            and bucket["private"] == sum(j["private"] for j in group)
            and bucket["offloaded"] == targets["gpu"] + targets["api"]
            and bucket["denied"] == targets[None]
            and s["arrivals"] == targets["mac"]
            and s["spend_nusd"] == PRICE["mac"] * targets["mac"]
            and s["queue"] == max(0, len(mac) - 1)
            and s["headroom_bytes"] == (12 - len(mac)) * UNIT
            and s["completions"] == prev + targets["mac"] - len(mac),
            "Mac bucket reconciliation",
        )
        prev = len(mac)
    check(
        i == len(events)
        and trajectory.hexdigest() == metadata["trajectory"]
        and metadata["discretionary"] == len(changes),
        "Trajectory",
    )
    stats["submitted"] += i
    stats["diversions"] += len(changes)
    stats["runs"] += 1
    if arm != "shadow":
        verify_cohorts(events, streams["runs"], trace, arm)
    return trajectory.hexdigest()


def audit(path):
    final = (path / "manifest.json").is_file()
    report = json.loads(
        (path / ("report.json" if final else "validation.json")).read_bytes()
    )
    lock = json.loads((path / "freeze.json").read_bytes())
    check(
        sha256(encode(lock["design"])).hexdigest() == lock["config_sha256"]
        and lock["design"]["arms"] == ARMS
        and lock["design"]["service_ms"] == SERVICE
        and {t["target_id"]: t["quote_nusd"] for t in lock["design"]["targets"]}
        == PRICE
        and lock["design"]["run_cap"] == 8_000_000_000
        and lock["design"]["job_cap"] == 4_000_000,
        "Config mismatch",
    )
    # This independent admission check uses static price order. Prove that
    # the frozen quality screen and price-per-success order agree first.
    for label in ("single", "multi"):
        ranking = {}
        for target, price in PRICE.items():
            cases, wins = lock["calibration"][target + "-" + label]
            check(cases == 1000 and 900 <= wins <= cases, "Calibration floor")
            ranking[target] = price * cases / wins
        check(
            sorted(ranking, key=ranking.get) == list(PRICE), "Quality-adjusted ranking"
        )
    if final:
        manifest = json.loads((path / "manifest.json").read_bytes())
        verify_manifest(path, manifest, lock, report["traces"])
    else:
        for name, key in (
            ("source.zip", "source"),
            ("validation.json", "validation"),
            ("forecast-validation.json", "forecast_validation"),
        ):
            check(
                sha256((path / name).read_bytes()).hexdigest() == lock[key + "_sha256"],
                "Validation mismatch",
            )
    streams = {n: records(path / (n + ".jsonl.gz")) for n in LOGS}
    with gzip.open(path / "runs.json.gz") as f:
        streams["runs"] = iter(json.load(f))
    models = ["persistence-v1", "trend-v1"] + (
        [lock["model"]] if final else lock["design"]["flow_candidates"]
    )
    traces = report.get("calibration_traces", []) + report["traces"]
    passive = report.get("calibration_shadow", []) + report["shadow"]
    repeats = lock["size"]["repeats"] if final else 4
    check(
        len(report["traces"]) == 3 * repeats
        and len(traces) == 3 * repeats + (0 if final else 3),
        "Trace count",
    )
    stats = {arm: Counter() for arm in [*ARMS, "shadow"]}
    arrivals = {}
    shadows = {}
    for idx, (t, meta) in enumerate(zip(traces, passive, strict=True)):
        seed = t["seed"]
        calibration = not final and idx < 3
        profile = ("steady", "burst", "overload").index(t["profile"])
        repeat = t["repeat"]
        base = 820000 if calibration else 840000 if final else 830000
        day = (
            1 + profile
            if calibration
            else (100 if final else 30) + 25 * profile + repeat
        )
        check(
            seed == base + 100 * profile + repeat
            and 0 <= repeat < (1 if calibration else repeats)
            and t["epoch"] == 1830297600 + 86400 * day
            and 0 < t["submitted"] <= 5000,
            "Split or seed mismatch",
        )
        group = [next(streams["arrivals"]) for _ in range(t["submitted"])]
        check(
            seed not in arrivals
            and all(
                a["seed"] == seed
                and a["case"] == f"R04-{seed}-{i}"
                and 0 < a["ms"] <= 900000
                and (not i or group[i - 1]["ms"] <= a["ms"])
                for i, a in enumerate(group)
            ),
            "Arrival order or reuse",
        )
        arrivals[seed] = group
        shadows[seed] = audit_run(
            t, "shadow", group, streams, models, stats["shadow"], meta
        )
    for t, meta in zip(report["traces"], report["shadow"], strict=True):
        offset = t["repeat"] % len(ARMS)
        check(t["arms"] == ARMS[offset:] + ARMS[:offset], "Arm rotation")
        for arm, run in zip(t["arms"], meta["independent"], strict=True):
            forecasts = {
                "v1": ["trend-v1"],
                "new_original": [lock["model"]],
                "trend_selective": ["trend-v1"],
                "v2": [lock["model"]],
            }
            trajectory = audit_run(
                t,
                arm,
                arrivals[t["seed"]],
                streams,
                forecasts.get(arm, []),
                stats[arm],
                run,
            )
            check(
                arm != "reactive" or trajectory == shadows[t["seed"]], "Shadow mismatch"
            )
    check(all(next(it, None) is None for it in streams.values()), "Trailing records")
    totals = Counter()
    for arm in ARMS:
        totals.update(stats[arm])
    return dict(
        phase="final" if final else "validation",
        source_sha256=lock["source_sha256"],
        independent=totals,
        by_arm=stats,
        shadow_reactive_matches=len(report["traces"]),
        calibration_shadow_only=len(traces) - len(report["traces"]),
        status="reconciled",
        scope="Synthetic logs. Verdict flags reconciled to cohorts. No hidden answers or physical bills audited.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(audit(parser.parse_args().directory), indent=2, sort_keys=True))
