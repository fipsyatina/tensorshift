"""Orchestrate passive evaluations. Selection accepts only development records."""

import gzip
from pathlib import Path

from tensorshift.evaluation.predictive import Row, encode
from tensorshift.forecasting.score import summary
from tensorshift.research_v2.forecast import LAST

from .design import (
    CALIBRATION,
    CLASSES,
    CONTROLS,
    PRIMARY,
    PROFILES,
    TWINS,
    VALIDATION,
    VARIANTS,
    Split,
    pair,
)
from .inference import choose, compare
from .score import describe, score
from .trajectory import prefixes, run


def execute(
    output: Path, split: Split, models: tuple[str, ...]
) -> tuple[list[Row], Row]:
    roster = []
    scores = []
    costs: Row = {}
    windows: Row = {period: {m: [] for m in models} for period in ("primary", "drain")}
    with (
        (output / "events.jsonl.gz").open("xb") as file,
        gzip.GzipFile(
            filename="", mode="wb", fileobj=file, mtime=0, compresslevel=3
        ) as raw,
    ):
        for cell in range(6):
            for i in range(split.repeats):
                meta, traces = pair(split, cell, i)
                roster.append(meta)
                twins = {t: run(tr, models) for t, tr in traces.items()}
                prefixes(meta, twins)
                raw.write(encode(dict(seed=meta["seed"], twins=twins)))
                scores.append(score(meta, twins, models))
                for twin, v in twins.items():
                    key = meta["kind"] + "_" + twin
                    ledger = costs.setdefault(
                        key, dict(submitted=0, attempts=0, nusd=0, denied=0, timely=0)
                    )
                    ledger["submitted"] += len(v["jobs"])
                    ledger["attempts"] += sum(
                        j["target"] is not None for j in v["jobs"]
                    )
                    ledger["denied"] += sum(j["target"] is None for j in v["jobs"])
                    ledger["nusd"] += sum(j["nusd"] for j in v["jobs"])
                    ledger["timely"] += sum(j["timely"] for j in v["jobs"])
                    for outcome in v["outcomes"]:
                        period = (
                            "primary"
                            if outcome["issued_at"] <= traces[twin].epoch + LAST
                            else "drain"
                        )
                        record = outcome | dict(
                            forecast_id=f"{twin}-{meta['seed']}-{outcome['forecast_id']}"
                        )
                        windows[period][record["estimator"]].append(record)
    (output / "data.json").write_bytes(encode(roster))
    (output / "matches.json").write_bytes(encode(scores))
    return scores, dict(
        pairs=len(scores),
        accounting=costs,
        windows={
            period: {m: summary(values) for m, values in rows.items()}
            for period, rows in windows.items()
        },
    )


def validate(output: Path) -> Row:
    models = (*CONTROLS, *VARIANTS)
    for folder in ("calibration", "validation"):
        (output / folder).mkdir()
    _, cal = execute(output / "calibration", CALIBRATION, models)
    pairs, valid = execute(output / "validation", VALIDATION, models)
    return dict(calibration=cal, validation=valid, **choose(pairs))


def result(pairs: list[Row], evidence: Row, candidate: str) -> Row:
    table: Row = {}
    for kind in CLASSES:
        subset = [p for p in pairs if p["kind"] == kind]
        table[kind] = dict(
            metrics=describe(subset, candidate),
            paired=compare(subset, kind, candidate),
            profiles={
                k: describe([p for p in subset if p["profile"] == k], candidate)
                for k in PROFILES
            },
        )
    gradual = table["gradual"]["paired"]
    contrast = gradual["comparisons"][PRIMARY[0]]
    lower, upper = contrast["interval_pp"]["ci95"]
    payload = dict(
        baseline="Gradual first-warning accuracy vs R04 smooth flow, +/-30 s",
        effect=contrast["gain_pp"],
        lower=lower,
        upper=upper,
        unit="percentage_points",
        decision=gradual["decision"],
        limitations=f"Passive simulation. Nominal 95% interval. Decisions require adjusted bounds against flow and trend. Surprise decision is {table['surprise']['paired']['decision']}. No economic claim.",
    )
    return dict(**evidence, model=candidate, classes=table, export=payload)


def final(output: Path, selection: Row) -> Row:
    candidate = selection["model"]
    n = selection["repeats"]
    if candidate not in VARIANTS or not 12 <= n <= 20:
        raise ValueError("Invalid locked model or size")
    pairs, evidence = execute(output, Split(600, 9700000, n), (*CONTROLS, candidate))
    report = result(pairs, evidence, candidate)
    (output / "report.md").write_text(render(report))
    return report


def render(report: Row) -> str:
    candidate = report["model"]
    lines = [
        "# TS-084 · First-warning timing on passive Reactive histories",
        "",
        f"Validation chose **{candidate}**. Across {report['pairs']} independent pairs, every twin generated one passive trajectory with no extra sends. The [protocol](protocol.md) fixes attribution, support, timing and multiplicity. Values are synthetic. No measured energy, invoice or savings result.",
        "",
        "An advance hit is the first below-threshold warning 30–300 s before a new episode. A timed success must also project onset within ±30 s. All eligible episodes count. Signed error is predicted minus actual onset. A dash denotes no observation.",
        "",
    ]

    def fmt(x: float | None) -> str:
        return "—" if x is None else f"{x:.2f}"

    def bounds(values: list[float | None]) -> str:
        return " to ".join(map(fmt, values))

    for kind in CLASSES:
        data = report["classes"][kind]
        decision = data["paired"]
        metrics = data["metrics"]
        opportunity = metrics["opportunity"]
        lines.extend(
            [
                f"## {kind.title()} · {decision['decision']}",
                "",
                f"{decision['repeats']} pairs per background, {decision['events']} attributed onsets. Of these, {opportunity['too_fast']} left no scheduled issue strictly after the demand change with at least 30 s of lead. Every forecast through the change matched the paired control.",
                "",
                "| Estimator | Accurate / onsets | Advance hits | Misses | Hit source before / at / after change | Mean lead s | Mean signed error s |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for m in (*CONTROLS, candidate):
            v = metrics["attributed"][m]
            lines.append(
                f"| {m} | {v['accurate']}/{v['events']} | {v['hits']} | {v['misses']} | {v['pre']} / {v['at_change']} / {v['post']} | {fmt(v['mean_lead_s'])} | {fmt(v['onset_errors']['signed_mean_s'])} |"
            )
        lines.extend(
            [
                "",
                "| Candidate minus control | pp | 95% pp | Adjusted 98.75% pp | Valid / missing | Discordant pairs | Support | ≥5 pp | Lower >0 |",
                "|---|---:|---:|---:|---:|---:|---|---|---|",
            ]
        )
        for m in CONTROLS:
            comp = decision["comparisons"][m]
            ci = comp["interval_pp"]
            lines.append(
                f"| {m} | {fmt(comp['gain_pp'])} | {bounds(ci['ci95'])} | {bounds(ci['adjusted'])} | {ci['valid']} / {ci['missing']} | {comp['discordant']} | {comp['support']} | {comp['worthwhile']} | {comp['clears_zero']} |"
            )
        lines.extend(
            [
                "",
                f"Candidate false clusters per hour over both twins {fmt(decision['false_h'])} (limit 4), excess over flow {fmt(decision['excess_false_h'])} (limit 1). Guard passed = {decision['alarm_guard']}. Persistence is descriptive. Sparse or constant primary contrasts are inconclusive even with valid resamples.",
                "",
                "| Full trajectory | Estimator | Hits / events | Accurate | Precision | Recall | False clusters/h | Mean reaction s from onset (observed / censored / absent) | Mean reaction s from change (n) | Pre-change coincidences / accurate vs same shock onset |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for twin in TWINS:
            for m in (*CONTROLS, candidate):
                v = metrics[twin][m]
                check = metrics["placebo_check"][m][twin]
                lines.append(
                    f"| {twin} | {m} | {v['hits']}/{v['events']} | {v['accurate']} | {fmt(v['precision'])} | {fmt(v['recall'])} | {fmt(v['false_h'])} | {fmt(v['mean_reaction_s'])} ({v['reaction_observed']} / {v['reaction_censored']} / {v['reaction_absent']}) | {fmt(v['mean_from_change_s'])} ({v['change_reactions']}) | {check['hits']} / {check['accurate']} |"
                )
        lines.extend(
            [
                "",
                "| Shared timed hits on attributed episodes | n | Median absolute s candidate / control | p90 absolute s candidate / control |",
                "|---|---:|---:|---:|",
            ]
        )
        for m in CONTROLS:
            errors = metrics["attributed"][m]["common_with_candidate"]
            x, y = errors["candidate"], errors["control"]
            lines.append(
                f"| {m} | {x['n']} | {fmt(x['median_abs_s'])} / {fmt(y['median_abs_s'])} | {fmt(x['p90_abs_s'])} / {fmt(y['p90_abs_s'])} |"
            )
        lines.extend(
            [
                "",
                f"Other shock-twin background episodes {metrics['background'][candidate]['events']}, including {metrics['background'][candidate]['hits']} candidate warnings and {metrics['background'][candidate]['accurate']} accurate first warnings. See [summary](summary.json) for each profile, full counts, paired intervals, signed errors, current overload and censoring support.",
                "",
            ]
        )
    lines.extend(
        [
            "## Unchanged conditions and realized work",
            "",
            "| Period | Estimator | Queue comparable / scheduled | Queue MAE jobs | Memory MAE bytes | Local spend MAE nUSD |",
            "|---|---|---:|---:|---:|---:|",
        ]
    )
    for period, models in report["windows"].items():
        for m, s in models.items():
            lines.append(
                f"| {period} | {m} | {s['queue']['comparable']}/{s['queue']['scheduled']} | {fmt(s['queue']['mae'])} | {fmt(s['memory']['mae'])} | {fmt(s['spend']['mae'])} |"
            )
    lines.extend(
        [
            "",
            "| Cohort | Offered | Attempts | Refused | Timely verified | All simulated nUSD |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for cohort, ledger in report["accounting"].items():
        lines.append(
            f"| {cohort} | {ledger['submitted']} | {ledger['attempts']} | {ledger['denied']} | {ledger['timely']} | {ledger['nusd']} |"
        )
    lines.extend(
        [
            "",
            "Pre-change guesses on identical prefixes may coincide with later events in either twin. Forecasts at or after queue onset receive no advance credit for that episode. A delay of zero means detection on the onset grid. Reaction coverage includes 615–885 s drain-overlap issues. Censoring means the full 60 s reaction window was unavailable with no reaction observed. Drain-overlap errors and already-breached states cannot improve the primary decision. Keep fixed mock-b.",
            "",
        ]
    )
    return "\n".join(lines)
