"""Small English decision brief generated with the numerical evidence."""

from tensorshift.evaluation.predictive import Row
from tensorshift.research_v2.paired import PROFILES

from .design import ARMS, PAIRS
from .metrics import GROUPS, PROJECTIONS


def number(value: float | None, factor: int = 1, decimals: int = 2) -> str:
    return "—" if value is None else f"{value * factor:,.{decimals}f}"


def span(item: Row, scale: int, decimals: int) -> str:
    lo, hi = item["ci95"]
    return f"{number(item['estimate'], scale, decimals)} [{number(lo, scale, decimals)}, {number(hi, scale, decimals)}]"


def render(report: Row, selection: Row) -> str:
    mix = report["totals"]["mix"]
    waits = ", ".join(
        f"{r['wait_ms']} ms → {r['swaps']} {'swap' if r['swaps'] == 1 else 'swaps'}"
        for r in selection["choices"]
    )
    size = selection["size"]
    gates = report["gates"]
    effects = report["effects"]["mix"]
    primary = report["pairs"]["mix"]["swap"]
    rows = [
        "# R05 · Reassigning existing GPU slots",
        "",
        f"**Fixed spend — {gates['fixed_spend']['decision']}.** Relative to waiting alone, the change in timely correctness was {span(effects['swap-wait']['timely_rate'], 100, 4)} percentage points (paired 95% interval). Of {primary['swaps']:,} exchanges, {primary['changed']} job verdicts changed. Multi-item orders gained {primary['multi_gains']} correct answers and singles lost {primary['single_losses']}.",
        "",
        f"**Modeled savings — {gates['savings']['decision']}.** Relative to immediate Reactive, the complete policy changed simulated cost by {span(effects['swap-reactive']['cost_nusd'], 1, 2)} nUSD per timely verified success. Its all-job p95 changed by {span(effects['swap-reactive']['p95_ms'], 1, 0)} ms.",
        "",
        "All results use simulation. There were no real GPU, provider or local model calls. Joules and invoices remain unknown. Keep fixed mock-b.",
        "",
        "## TS-082 · Frozen choice",
        "",
        f"Validation compared {waits}. The [selection](selection.json) chose {report['wait_ms']} ms. Fresh matched calibration estimated {selection['calibration']['marginal_gain']:.5f} additional correct jobs per pair and cost {selection['calibration']['cost_nusd']:,} synthetic nUSD separately. The R04 route calibration remained unchanged.",
        "",
        f"The [protocol](protocol.md) yielded {report['repeats']} independent repeats per profile from the variance requirement ({size['required']['variation']}), informative-trace requirement ({size['required']['informative']}) and discordance requirement ({size['required']['discordant']}). Validation implied about {size['expected_changes']:.1f} changed job verdicts at this size.",
        "",
        "## TS-083 · Complete trajectories",
        "",
        "Counts and total charges are raw. Rates, all-job p95 and cost per success give equal mass to each workload before division. All paid failures and refusals count. A dash denotes undefined.",
        "",
        "| Arm | Offers | Mac | GPU | API | Denied | Paid errors | Timely | All nUSD | Timely % | p95 ms | nUSD/success |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        a = mix[arm]["all"]
        rows.append(
            f"| {arm} | {a['offers']:,} | {a['mac']:,} | {a['gpu']:,} | {a['api']:,} | {a['denied']:,} | {a['paid_failures']:,} | {a['timely']:,} | {a['nusd']:,} | {number(a['timely_rate'], 100, 4)} | {a['p95_ms']} | {number(a['cost_nusd'])} |"
        )
    rows.extend(
        [
            "",
            "### Opportunity and reconciliation",
            "",
            "A co-present slot has at least one public multi-item Mac order at the same flush. Feasible pairs also require unique partners, positive calibrated benefit and exact sequential replay. Discretionary swaps use v2 slots where Mac remained eligible. A mismatch includes changed private placements or outcomes, charges, targets, slot times, forecast inputs or denials.",
            "",
            "| Policy | Profile | GPU necessary / discretionary | Public singles | Co-present | Feasible | Swaps (discretionary) | Single losses / multi gains | Traces without swaps | Unequal traces | Δ nUSD |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _, arm in PAIRS:
        for p in PROJECTIONS:
            r = report["pairs"][p][arm]
            rows.append(
                f"| {arm} | {p} | {r['necessary']} / {r['discretionary']} | {r['gpu_single_public']} | {r['co_present']} | {r['feasible']} | {r['swaps']} ({r['discretionary_swaps']}) | {r['single_losses']} / {r['multi_gains']} | {r['traces'] - r['informative']} | {r['unequal']} | {r['delta_nusd']} |"
            )
    rows.extend(
        [
            "",
            "### Paired differences",
            "",
            f"Candidate minus reference with paired 95% percentile intervals over {report['draws']:,} resamples. Rate differences are percentage points. The last column gives the minimum valid and maximum missing draw counts across these four endpoints. Constant intervals are descriptive. The v2 transfer and controls do not select policy.",
            "",
            "| Contrast | Timely pp | Denied pp | nUSD/success | All-job p95 ms | Valid / missing |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for contrast, d in effects.items():
        rows.append(
            f"| {contrast} | {span(d['timely_rate'], 100, 4)} | {span(d['denial_rate'], 100, 4)} | {span(d['cost_nusd'], 1, 2)} | {span(d['p95_ms'], 1, 0)} | {min(v['valid'] for v in d.values())} / {max(v['missing'] for v in d.values())} |"
        )
    rows.extend(
        [
            "",
            "### Subgroups and denial guard",
            "",
            "Each item or privacy group overlaps the other grouping. Read each row separately.",
            "",
            "| Profile | Group | Timely % immediate / wait / swap | Denied % immediate / wait / swap | Timely count wait / swap |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for p in ("mix", *PROFILES):
        for s in GROUPS:
            cells = [report["totals"][p][a][s] for a in ("reactive", "wait", "swap")]
            wins = " / ".join(number(r["timely_rate"], 100, 4) for r in cells)
            denied = " / ".join(number(r["denial_rate"], 100, 4) for r in cells)
            rows.append(
                f"| {p} | {s} | {wins} | {denied} | {cells[1]['timely']} / {cells[2]['timely']} |"
            )
    rows.extend(
        [
            "",
            "## TS-085 · Decision criteria",
            "",
            "| Comparison | Support or guard | Result |",
            "|---|---|---|",
        ]
    )
    for name, v in gates.items():
        for group in ("support", "checks"):
            for key, passed in v[group].items():
                result = (
                    "PASS"
                    if passed
                    else "INCONCLUSIVE"
                    if group == "support"
                    else "FAIL"
                )
                rows.append(f"| {name} | {key} | {result} |")
    rows.extend(
        [
            "",
            f"Primary support was {primary['informative']} traces with swaps (minimum 12) and {primary['changed']} discordant job verdicts (minimum 20). Both decisions require complete evidence and at least 2,000 valid nonconstant resamples per decision interval. No history was excluded for having no opportunity.",
            "",
            "The [machine-readable results](summary.json) include per-profile and subgroup totals, uncertainty, missingness and guardrails. The [manifest](manifest.json) binds the raw slot ledger and per-trace reconciliation. The [independent calculation](audit.json) checks membership, scheduling, account balances, verification, weighted summaries and decision bounds.",
            "",
        ]
    )
    return "\n".join(rows)
