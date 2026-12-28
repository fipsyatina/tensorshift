"""Reproduce the separate passive 300-second forecast study."""

import argparse
import json
from collections import Counter
from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import asdict, replace
from pathlib import Path
from random import Random

from .estimator import ESTIMATORS, HORIZON, Context, Forecast, Signal, issue
from .score import METRICS, Row, reconcile, summary

START = 1767268800
SEED = 9137
PERIOD = 3600
SPLITS = ("calibration", "validation", "test")
PROFILE = Context("synthetic-local", "shared")


def origins(start: int, stop: int) -> tuple[int, ...]:
    """Strictly exclude targets ending on the following split boundary."""
    return tuple(range(start + 60, stop - HORIZON, 60))


def _clock(start: int) -> Iterator[tuple[int, list[Signal]]]:
    rng = Random(SEED + start - START)
    queue = 0
    delayed: dict[int, Signal] = {}
    for i in range(1, PERIOD // PROFILE.cadence_s):
        now = start + i * PROFILE.cadence_s
        # A burst, catch-up period and steady flow alternate on this passive target.
        phase = i % 64
        arrivals = (
            21 if 25 <= phase <= 29 else 12 if 30 <= phase <= 38 else 16
        ) + rng.randint(-2, 2)
        completions = min(queue + arrivals, 17)
        queue += arrivals - completions
        available = (3900 - 140 * queue + rng.randint(-250, 250)) * (2**20)
        spend = arrivals * 100_000
        signal = Signal(
            now,
            now,
            queue,
            None if i == 128 else max(0, available),
            arrivals,
            completions,
            spend,
            850,
            PROFILE,
            deadline_misses=int((1 + queue) * 850 > PROFILE.deadline_ms),
        )
        if i % 87 == 0:
            delayed[now + 90] = replace(signal, available_at=now + 90)
            signal = replace(signal, spend_nusd=None)
        yield now, [signal] + ([delayed.pop(now)] if now in delayed else [])


def _report(rows: list[Row]) -> Row:
    grouped = {e: [r for r in rows if r["estimator"] == e] for e in ESTIMATORS}
    results = {e: summary(records) for e, records in grouped.items()}
    for key in METRICS:
        matched = [
            {r["issued_at"] for r in records if r["eligible"][key]}
            for records in grouped.values()
        ]
        if matched[0] != matched[1]:
            raise ValueError("Unmatched forecast windows")
        baseline, trend = (results[e][key]["mae"] for e in ESTIMATORS)
        results["trend-v1"][key]["mae_minus_persistence"] = (
            trend - baseline if baseline is not None and trend is not None else None
        )
    return {
        "models": results,
        "abstention_reasons_per_model": dict(
            Counter(r["abstention"] for r in grouped["trend-v1"] if r["abstention"])
        ),
        "delayed_windows_per_model": sum(
            r["pending_receipt"] for r in grouped["trend-v1"]
        ),
    }


def _markdown(report: Row) -> str:
    lines = [
        "# Five-minute passive forecast study",
        "",
        "Synthetic one-pool telemetry, no routing action. Each count refers to overlapping windows. A negative change in MAE favors trend. No estimate here measures policy savings.",
        "",
        "| Period | Target | Comparable / scheduled | Persistence MAE | Trend MAE | Change | Trend bias |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    names = {
        "queue": "Queue (jobs)",
        "memory": "Headroom (bytes)",
        "spend": "Spend (nUSD)",
        "latency": "Delay (ms)",
    }
    for split, data in report["periods"].items():
        for key in METRICS:
            base = data["models"]["persistence-v1"][key]
            trend = data["models"]["trend-v1"][key]
            values = (
                base["mae"],
                trend["mae"],
                trend["mae_minus_persistence"],
                trend["bias"],
            )
            fields = ["undefined" if v is None else f"{v:,.2f}" for v in values]
            lines.append(
                f"| {split} | {names[key]} | {trend['comparable']} / {trend['scheduled']} | "
                + " | ".join(fields)
                + " |"
            )
    lines.extend(
        [
            "",
            "## Trend alerts",
            "",
            "| Period | Event | TP | FP | FN | TN | Precision | Recall | Lead seconds | Crossing MAE seconds |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for split, data in report["periods"].items():
        for key in ("queue", "memory", "latency"):
            row = data["models"]["trend-v1"][key]
            event_values = [
                row[k]
                for k in (
                    "tp",
                    "fp",
                    "fn",
                    "tn",
                    "precision",
                    "recall",
                    "mean_lead_s",
                    "crossing_mae_s",
                )
            ]
            fields = [
                "undefined" if v is None else str(round(v, 3)) for v in event_values
            ]
            lines.append(f"| {split} | {key} | " + " | ".join(fields) + " |")
    lines.extend(
        [
            "",
            "Lead and crossing errors use matched queue and memory alerts only. Delay uses a separate deadline flag. See [full results](report.json) for both models, missing buckets, delayed receipts, abstentions, false-positive rates and comparison counts.",
            "",
            "Reproduce with `python -m tensorshift.forecasting.study --output runs/forecast-v1`. See [frozen protocol](protocol.md) for units, eligibility and limits.",
            "",
        ]
    )
    return "\n".join(lines)


def run(output: Path, *, validation: bool = False) -> Row:
    """Issue and append predictions before reading any future tick of the simulation."""
    output.mkdir(parents=True, exist_ok=True)
    report: Row = {
        "seed": SEED,
        "evidence": "simulated",
        "context": asdict(PROFILE),
        "periods": {},
    }
    with ExitStack() as stack:
        logs = {
            name: stack.enter_context((output / (name + ".jsonl")).open("w"))
            for name in ("signals", "issued", "outcomes")
        }

        def append(name: str, record: Row) -> None:
            logs[name].write(
                json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"
            )

        for i, split in enumerate(SPLITS[:2] if validation else SPLITS):
            start = START + i * PERIOD
            stop = start + PERIOD
            ticks = origins(start, stop)
            stream: list[Signal] = []
            pending: dict[int, list[Forecast]] = {}
            rows = []
            for now, arrived in _clock(start):
                for signal in arrived:
                    append("signals", asdict(signal))
                stream.extend(arrived)
                if now in ticks:
                    for estimator in ESTIMATORS:
                        f = issue(stream, now, PROFILE, estimator=estimator)
                        append("issued", asdict(f))
                        logs["issued"].flush()
                        pending.setdefault(f.horizon_end, []).append(f)
                for f in pending.pop(now, []):
                    outcome = reconcile(f, stream, now)
                    append("outcomes", outcome)
                    rows.append(outcome)
            if pending or len(rows) != len(ticks) * len(ESTIMATORS):
                raise ValueError("Incomplete simulation clock")
            report["periods"][split] = {
                "start": start,
                "end_exclusive": stop,
                "purged_per_model": len(range(start + 60, stop, 60)) - len(ticks),
                **_report(rows),
            }
    (output / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    (output / "report.md").write_text(_markdown(report))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("runs/forecast-v1"))
    parser.add_argument("--validation", action="store_true")
    args = parser.parse_args()
    run(args.output, validation=args.validation)
