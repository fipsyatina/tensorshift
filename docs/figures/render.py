"""Generate static GitHub figures from archived JSON without importing the studies."""

import argparse
import json
from html import escape
from math import isclose
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parents[1] / "reports"
INK = "#16263d"
MUTED = "#415772"
TEAL = "#006c60"
BLUE = "#3250a5"
WARN = "#9c390d"
PAPER = "#ffffff"
RULE = "#cbd5e1"


class Figure:
    """Fixed viewBox, opaque background and system fonts in both GitHub themes."""

    def __init__(self, height: float, title: str, description: str) -> None:
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="{height}" '
            f'viewBox="0 0 640 {height}" role="img" aria-labelledby="title description">',
            f'<title id="title">{escape(title)}</title>',
            f'<desc id="description">{escape(description)}</desc>',
            '<g font-family="Arial, Helvetica, sans-serif">',
        ]
        self.box(0.5, 0.5, 639, height - 1, PAPER, RULE)

    def label(
        self,
        x: float,
        y: float,
        text: str,
        size: float = 19,
        color: str = INK,
        bold: bool = False,
        anchor: str = "start",
    ) -> None:
        self.parts.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" '
            f'font-size="{size}" font-weight="{700 if bold else 400}">'
            f"{escape(text)}</text>"
        )

    def box(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        fill: str,
        border: str = "none",
    ) -> None:
        self.parts.append(
            f'<rect x="{x}" y="{y}" width="{width:.3f}" height="{height}" '
            f'fill="{fill}" stroke="{border}"/>'
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: str = RULE,
        width: float = 1,
        dash: str = "none",
    ) -> None:
        self.parts.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
            f'stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>'
        )

    def arrow(self, x: float, y: float, direction: str = "down") -> None:
        path = "M-6,-9 L0,0 L6,-9 Z" if direction == "down" else "M9,-6 L0,0 L9,6 Z"
        self.parts.append(
            f'<path transform="translate({x} {y})" d="{path}" fill="{MUTED}"/>'
        )

    def axis(
        self,
        start: float,
        end: float,
        top: float,
        baseline: float,
        ticks: list[int],
        unit: str = "",
    ) -> None:
        for t in ticks:
            x = start + (end - start) * t / ticks[-1]
            self.line(x, top, x, baseline, MUTED if not t else RULE)
            self.label(x, baseline + 21, f"{t}{unit}", 17, MUTED, anchor="middle")
        self.line(start, baseline, end, baseline, MUTED)

    def export(self) -> str:
        return "\n".join([*self.parts, "</g>", "</svg>", ""])


def architecture() -> str:
    f = Figure(
        478,
        "One dispatcher for local requests",
        "The CLI demo runs in memory. FastAPI claims jobs in PostgreSQL. "
        "Only the claimant dispatches. A separate verifier scores answers. "
        "Offline replay and passive forecasts cannot change a live route.",
    )
    f.label(20, 33, "LOCAL GATEWAY", 17, BLUE, True)
    f.label(
        620,
        33,
        "API default   ·   fixed mock-b   ·   local_only",
        18,
        INK,
        False,
        "end",
    )
    for x, width, title, sub in (
        (20, 176, "CLI demo", "In memory"),
        (225, 214, "FastAPI", "Claim in PostgreSQL"),
        (468, 152, "MCP bridge", "Optional"),
    ):
        f.box(x, 53, width, 65, "#f1f5fb", RULE)
        f.label(x + width / 2, 79, title, 21, INK, True, "middle")
        f.label(x + width / 2, 104, sub, 18, MUTED, False, "middle")
    f.line(468, 85, 445, 85, MUTED, 2)
    f.arrow(440, 85, "left")
    for x in (108, 332):
        f.line(x, 118, x, 146, MUTED, 2)
        f.arrow(x, 150)
    f.box(20, 151, 600, 67, INK)
    f.label(320, 178, "Shared dispatcher", 23, PAPER, True, "middle")
    f.label(
        320,
        204,
        "Policy checks privacy, task, deadline and budget",
        19,
        PAPER,
        False,
        "middle",
    )
    for x, title, detail, note in (
        (20, "Mock adapters", "Buffered replies", "Synthetic costs"),
        (224, "Ledger · API", "Reserve and mark", "Settle or hold"),
        (428, "Telemetry · API", "Traces and", "bounded metrics"),
    ):
        mid = x + 96
        f.line(mid, 218, mid, 242, MUTED, 2)
        f.arrow(mid, 248)
        f.box(x, 249, 192, 87, "#e5f4f0")
        f.label(mid, 275, title, 20, TEAL, True, "middle")
        f.label(mid, 300, detail, 18, INK, False, "middle")
        f.label(mid, 322, note, 18, INK, False, "middle")
    f.label(20, 366, "Verification", 19, INK, True)
    f.label(142, 366, "A separate evaluator checks delivered fields.", 19)
    f.line(20, 386, 620, 386, MUTED, 1, "5 4")
    f.label(20, 415, "OFFLINE RESEARCH", 17, BLUE, True)
    f.label(620, 415, "No live routing changes", 18, MUTED, False, "end")
    f.label(20, 442, "R04    Simulated hardware → matched policy runs", 19)
    f.label(20, 466, "R07    Reactive queue replay → passive observers", 19)
    return f.export()


def load(name: str) -> dict[str, Any]:
    data = json.loads((REPORTS / name).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected an object in {name}")
    return data


def costs() -> str:
    report = load("predictive-v2/report.json")
    comparison = report["comparison"]
    totals = comparison["totals"]["mix"]
    key = "cost_per_timely_nusd"
    base = totals["reactive"]["all"][key]
    n = len(report["traces"])
    jobs = totals["reactive"]["all"]["submitted"]
    assert (n, jobs, comparison["replicates"]) == (36, 47_242, 2000)
    f = Figure(
        357,
        "R04 simulated cost per timely verified answer",
        "Both versions cost more than Reactive. The intervals refer to "
        "differences in simulated nano-US dollars per timely verified answer.",
    )
    f.label(22, 32, "R04    /    SIMULATED ROUTING", 17, BLUE, True)
    f.label(618, 32, "Lower is better", 18, MUTED, False, "end")
    f.label(22, 68, "Cost premium per timely verified answer", 26, INK, True)
    f.label(
        22, 96, f"{n} matched traces  ·  {jobs:,} submissions per policy", 19, MUTED
    )
    f.axis(140, 484, 116, 225, [0, 4, 8, 12, 16], "%")
    f.label(22, 141, "Reactive", 20, INK, True)
    f.box(138, 121, 4, 23, INK)
    f.label(618, 141, "0% baseline", 19, INK, True, "end")
    f.line(22, 264, 618, 264)
    f.label(
        22,
        290,
        "Extra nUSD per timely verified answer  ·  paired 95% intervals",
        19,
        MUTED,
    )
    for i, (arm, value, color) in enumerate([("v1", 15.59, BLUE), ("v2", 0.44, TEAL)]):
        row = totals[arm]["all"]
        effect = comparison["effects"][f"{arm}-reactive"]["mix"][key]
        diff = row[key] - base
        premium = 100 * diff / base
        assert row["submitted"] == jobs and round(premium, 2) == value
        assert isclose(diff, effect["estimate"]) and effect["undefined"] == 0
        y = 172 + i * 36
        f.label(22, y + 7, arm, 21, color, True)
        f.box(140, y - 11, 344 * premium / 16, 22, color)
        f.label(618, y + 7, f"+{premium:.2f}%", 22, color, True, "end")
        low, high = effect["ci95"]
        f.label(
            22,
            316 + i * 26,
            f"{arm}   +{diff:,.0f}   ({low:,.0f} to {high:,.0f})",
            19,
            color,
            True,
        )
    return f.export()


def alarms() -> str:
    summary = load("r07/summary.json")
    config = load("r07/config.json")
    study = summary["surprise"]
    model = "dual-2-4-4"
    cap = config["alarm_limits_h"][0]
    margin = config["delta_s"]
    level = 100 * (1 - config["alpha"] / config["comparisons"])
    n = study["n"]
    assert (n, cap, margin, level) == (72, 4, 2, 97.5)
    assert summary["decision"] == "NO_TRIAL"
    f = Figure(
        546,
        "R07 surprise detection and false alarms",
        "Faster checks reduced average capped delay but failed the minimum "
        "improvement test. Both schedules exceeded the alarm limit.",
    )
    f.label(22, 32, "R07    /    PASSIVE SIMULATION", 17, BLUE, True)
    f.label(618, 32, "Lower is better", 18, MUTED, False, "end")
    f.label(22, 68, "Mean delay to a new alarm", 25, INK, True)
    f.label(
        22,
        96,
        f"{n} surprise injections  ·  misses count as {config['cap_s']} seconds",
        19,
        MUTED,
    )
    f.axis(145, 497, 115, 190, [0, 4, 8, 12, 16], " s")
    f.line(22, 294, 618, 294)
    f.label(22, 328, "Unmatched alarm clusters per hour", 25, INK, True)
    f.axis(145, 497, 376, 455, [0, 4, 8, 12])
    delays = []
    rates = []
    for i, (period, color) in enumerate([(15, BLUE), (5, TEAL)]):
        grid = study["grids"][str(period)]
        shock, twin = [grid["sides"][side][model] for side in ("shock", "placebo")]
        hours = (shock["exposure_s"] + twin["exposure_s"]) / 3600
        rate = grid["counts"][model] / hours
        delay = shock["capped"]["mean_s"]
        delays.append(delay)
        rates.append(rate)
        assert shock["capped"]["n"] == twin["n"] == n and hours == 21.6
        assert isclose(rate, grid["pooled_false_h"][model]) and rate > cap
        assert (round(delay, 2), round(rate, 2)) == [(15.24, 9.44), (11.24, 9.54)][i]
        for y, value, maximum, unit in [(134, delay, 16, " s"), (397, rate, 12, "/h")]:
            mid = y + 36 * i
            f.label(22, mid + 7, f"Every {period} s", 19, color, True)
            f.box(145, mid - 11, 352 * value / maximum, 22, color)
            f.label(618, mid + 7, f"{value:.2f}{unit}", 21, color, True, "end")
    interval = study["intervals"]["shock"]
    low, diff, high = [interval[k] for k in ("lower", "point", "upper")]
    assert isclose(delays[1] - delays[0], diff) and high > -margin
    assert [round(v, 2) for v in (low, diff, high)] == [-6.24, -4.00, -1.35]
    label = f"Change   {diff:.2f} s    ·    adjusted {level:g}% interval [{low:.2f}, {high:.2f}] s"
    f.label(22, 244, label.replace("-", "−"), 19, INK, True)
    f.label(22, 272, f"The upper bound must be below −{margin} s to qualify.", 19, WARN)
    f.label(
        22,
        356,
        f"Surprise and placebo twins  ·  {hours:.1f} hours per schedule",
        19,
        MUTED,
    )
    burden = study["intervals"]["false_h"]
    lo, delta, hi = [burden[k] for k in ("lower", "point", "upper")]
    assert isclose(rates[1] - rates[0], delta)
    delta_label = f"Change   {delta:+.3f}/h   ·   descriptive {level:g}% interval [{lo:+.2f}, {hi:+.2f}]/h"
    f.label(22, 504, delta_label.replace("-", "−"), 19, INK, True)
    x = 145 + 352 * cap / 12
    f.line(x, 377, x, 454, PAPER, 6)
    f.line(x, 377, x, 454, WARN, 3, "5 4")
    f.label(
        22,
        532,
        f"Both schedules exceeded the limit of {cap} clusters per hour.",
        19,
        WARN,
        True,
    )
    return f.export()


def main() -> None:
    if not __debug__:
        raise SystemExit("Run without -O so the numerical checks are active")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare without writing")
    args = parser.parse_args()
    for name, svg in [
        ("architecture", architecture()),
        ("r04", costs()),
        ("r07", alarms()),
    ]:
        path = HERE / f"{name}.svg"
        content = svg.encode("utf-8")
        if args.check:
            if path.read_bytes() != content:
                raise SystemExit(f"Figure drift in {path.name}")
            print(f"Verified {path.name}")
        else:
            path.write_bytes(content)


if __name__ == "__main__":
    main()
