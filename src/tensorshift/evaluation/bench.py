"""One disposable, mock-only accounting scope per invocation."""

import json
import random
from dataclasses import asdict, dataclass, field
from itertools import permutations
from pathlib import Path

from tensorshift.adapters.mock import Mock
from tensorshift.domain import Outcome, Request
from tensorshift.routing import adaptive
from tensorshift.routing.adaptive import Observation, Snapshot
from tensorshift.routing.filters import input_units
from tensorshift.services.dispatcher import dispatch

from .comparison import compare
from .dataset import SEED, VERSIONS, Case, generate, manifest, reference, validate
from .metrics import Row, cohorts, summarize
from .orders import verify

BACKENDS = ("mock-a", "mock-b")
BASELINES = ("fixed", "cheapest")
POLICIES = (*BASELINES, "adaptive")
FROZEN_SNAPSHOT = "34c13a0fdc5deb08bc5d6ed9953984459a4cb9fd3e07541c3102b9130ef25115"
INPUT_DIGEST = "f506b96ad84c152653a46a3a82c692944f1bafd3bbdd4ea4b93a278b8f9bf774"


@dataclass
class MockBudget:
    """Reserve the full per-request cap before serial synthetic dispatch."""

    remaining: int = 100_000_000_000
    admitted: set[str] = field(default_factory=set)
    receipts: dict[str, int] = field(default_factory=dict)

    def reserve(self, key: str, cap: int) -> None:
        if key in self.admitted or cap < 0 or self.remaining < cap:
            raise ValueError("Invalid mock reservation")
        self.admitted.add(key)
        self.remaining -= cap

    def settle(self, key: str, cap: int, result: Outcome) -> None:
        billed = 0
        for index, attempt in enumerate(result.attempts, 1):
            usage = attempt.reply.usage
            candidate = attempt.candidate
            aid = f"{key}/{index}"
            if (
                aid in self.receipts
                or usage.source != "synthetic"
                or candidate.external
                or usage.cost_nusd is None
                or usage.cost_nusd != candidate.price_nusd
            ):
                raise ValueError("Unreconciled mock attempt")
            self.receipts[aid] = usage.cost_nusd
            billed += usage.cost_nusd
        if billed != result.cost_nusd or not 0 <= billed <= cap:
            raise ValueError("Unreconciled mock job")
        self.remaining += cap - billed


def _fault(case: Case, backend: str) -> str:
    rate = (4 if case.stratum == "single" else 6) if backend == "mock-a" else 1
    if case.split == "calibration":
        if case.ordinal >= rate:
            return "valid"
        return "invalid" if case.ordinal % 2 == 0 else "wrong_total"
    else:
        draw = random.Random(f"{SEED}/{backend}/{case.case_id}").random() * 100
    if draw >= rate:
        return "valid"
    return "invalid" if int(draw * 2 / rate) % 2 == 0 else "wrong_total"


def _job(
    case: Case,
    policy: str,
    stage: str,
    budget: MockBudget,
    *,
    snapshot: Snapshot | None = None,
) -> Row:
    calibration = stage == "calibration"
    strategy = "fixed" if calibration else policy
    baseline = policy if calibration else "mock-b"
    key = f"mock-v1/{stage}/{policy}/{case.case_id}"
    request = Request(case.text, request_id=key, stratum=case.stratum)
    ranked: tuple[str, ...] = ()
    fallback = not calibration
    snapshot_id = None
    if strategy == "adaptive":
        if snapshot is None:
            raise ValueError("Missing adaptive calibration")
        ranking = adaptive.rank(snapshot, case.stratum)
        ranked, fallback = ranking.ranked, ranking.fallback
        snapshot_id = ranking.snapshot_id
    mocks = tuple(Mock(backend, _fault(case, backend), SEED) for backend in BACKENDS)
    before = {
        "task": request.task,
        "privacy": request.privacy,
        "max_tokens": request.max_tokens,
        "input_units": input_units(request),
        "budget": request.cap_nusd,
        "remaining_ms": 10000,
        "policy": strategy,
        "baseline": baseline,
        "ranked": ranked,
        "candidates": [asdict(mock.capabilities()) for mock in mocks],
        "fallback": fallback,
    }
    budget.reserve(key, request.cap_nusd)
    result = dispatch(
        request,
        mocks,
        policy=strategy,
        baseline=baseline,
        ranked=ranked,
        fallback=fallback,
    )
    budget.settle(key, request.cap_nusd, result)
    if sum(m.calls for m in mocks) != len(result.attempts):
        raise ValueError("Adapter call mismatch")
    if result.content is not None:
        verified = verify(result.content, reference(case, stage=stage))
    else:
        verified = False
    return {
        "version": "event-v1",
        "key": key,
        "case_id": case.case_id,
        "stage": stage,
        "stratum": case.stratum,
        "policy": policy,
        "versions": VERSIONS,
        "policy_version": f"{strategy}-v1",
        "snapshot_id": snapshot_id,
        "before": before,
        "decisions": [asdict(d) for d in result.decisions],
        "attempts": [
            {
                "id": f"{key}/{i}",
                "ordinal": i,
                "usage": asdict(a.reply.usage),
                "backend": a.candidate.backend,
                "revision": a.candidate.revision,
                "reason": a.reason,
                "schema_ok": a.schema_ok,
                "cost_nusd": a.reply.usage.cost_nusd,
                "source": a.reply.usage.source,
                "elapsed_ms": a.reply.elapsed_ms,
            }
            for i, a in enumerate(result.attempts, 1)
        ],
        "status": result.status,
        "elapsed_ms": result.elapsed_ms,
        "cost_nusd": result.cost_nusd,
        "verified": verified,
    }


def collect(
    cases: tuple[Case, ...],
    stage: str,
    policies: tuple[str, ...],
    budget: MockBudget,
    snapshot: Snapshot | None = None,
) -> list[Row]:
    orders = tuple(permutations(policies))
    rows = []
    for i, case in enumerate(c for c in cases if c.split == stage):
        for policy in orders[i % len(orders)]:
            rows.append(_job(case, policy, stage, budget, snapshot=snapshot))
    return rows


def observations(rows: list[Row]) -> tuple[Observation, ...]:
    result = []
    for row in rows:
        if row["stage"] != "calibration" or len(row["attempts"]) != 1:
            raise ValueError("Expected first-attempt calibration only")
        attempt = row["attempts"][0]
        if (
            row["versions"] != VERSIONS
            or row["before"]["fallback"] is not False
            or attempt["backend"] != row["policy"]
            or row["cost_nusd"] != attempt["cost_nusd"]
            or attempt["source"] != "synthetic"
        ):
            raise ValueError("Incompatible calibration")
        result.append(
            Observation(
                row["case_id"],
                row["stratum"],
                attempt["backend"],
                attempt["revision"],
                row["verified"],
                row["cost_nusd"],
                row["elapsed_ms"],
            )
        )
    return tuple(result)


def save(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")


def write_events(path: Path, rows: list[Row]) -> None:
    path.write_text(
        "".join(
            json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in rows
        )
    )


def markdown(report: Row) -> str:
    lines = [
        "# Synthetic policy evaluation",
        "",
        "All charges are simulated. Durations use the mock clock. Active policy remains fixed mock-b.",
        "",
    ]
    for stage, groups in report["results"].items():
        lines.extend(
            [
                f"## {stage.title()}",
                "",
                "| Policy | Stratum | Jobs | Attempts | Denied | Fallback | Verified | Coverage | All p95 ms | Success p95 ms | Known nUSD | Unresolved | nUSD per success |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for policy, strata in groups.items():
            for stratum, row in strata.items():
                values = [policy, stratum] + [
                    row[k]
                    for k in (
                        "submitted",
                        "attempts",
                        "rejections",
                        "fallbacks",
                        "verified",
                        "coverage",
                        "p95_ms",
                        "success_p95_ms",
                        "known_nusd",
                        "unknown_charges",
                        "cost_per_verified_nusd",
                    )
                ]
                lines.append(
                    "| "
                    + " | ".join(
                        "undefined"
                        if v is None
                        else str(round(v, 3))
                        if isinstance(v, float)
                        else str(v)
                        for v in values
                    )
                    + " |"
                )
        lines.extend(
            [
                "",
                f"Collection cost for {stage} is {report['collection_nusd'][stage]:,} synthetic nUSD.",
                "",
            ]
        )
    if "comparison" in report:
        comparison = report["comparison"]
        lines.extend(
            [
                "## Adaptive minus comparator",
                "",
                "Paired 95% intervals from 2,000 within-stratum resamples. Success is a fraction. Cost is synthetic nUSD per verified result.",
                "",
                "| Contrast | Observed | Lower | Upper | Undefined replicates |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for name, result in comparison["paired_differences"].items():
            values = [result["estimate"], *result["ci95"], result["undefined"]]
            lines.append(
                "| "
                + name
                + " | "
                + " | ".join(
                    str(round(x, 4)) if x is not None else "undefined" for x in values
                )
                + " |"
            )
        lines.extend(
            [
                "",
                "Eligible baselines include "
                + (", ".join(comparison["qualifying_baselines"]) or "none")
                + ".",
                "Recommendation is " + comparison["recommendation"] + ".",
                "Failed gates include "
                + (", ".join(comparison["failed_gates"]) or "none")
                + ".",
                "These results describe a seeded failure model and a simulated clock. They do not measure production reliability or savings.",
                "",
            ]
        )
    return "\n".join(lines) + "\n"


def run(output: Path, *, validation: bool = False) -> Row:
    return _experiment(output, baselines=validation, held_out=not validation)


def _experiment(output: Path, *, baselines: bool, held_out: bool = False) -> Row:
    cases = generate()
    validate(cases)
    spec = manifest(cases)
    if spec["sha256"] != INPUT_DIGEST:
        raise ValueError("Input manifest changed")
    budget = MockBudget()
    calibration = collect(cases, "calibration", BACKENDS, budget)
    if len(observations(calibration)) != 400:
        raise ValueError("Incomplete calibration")
    output.mkdir(exist_ok=True, parents=True)
    snapshot = None
    if not baselines:
        snapshot = adaptive.calibrate(observations(calibration))
        save(output / "snapshot.json", asdict(snapshot))
    stages = {
        "calibration": calibration,
        "validation": collect(
            cases, "validation", BASELINES if baselines else POLICIES, budget, snapshot
        ),
    }
    if held_out:
        if snapshot is None or snapshot.snapshot_id != FROZEN_SNAPSHOT:
            raise ValueError("Calibration changed, new protocol required")
        stages["test"] = collect(cases, "test", POLICIES, budget, snapshot)
    save(output / "manifest.json", spec)
    for name, rows in stages.items():
        write_events(output / f"{name}.jsonl", rows)
    report: Row = {
        "results": {name: cohorts(rows) for name, rows in stages.items()},
        "collection_nusd": {
            name: summarize(rows)["known_nusd"] for name, rows in stages.items()
        },
        "synthetic_receipts": len(budget.receipts),
        "spent_nusd": sum(budget.receipts.values()),
        "remaining_nusd": budget.remaining,
    }
    if report["spent_nusd"] != sum(report["collection_nusd"].values()):
        raise ValueError("Ledger mismatch")
    if held_out:
        report["comparison"] = compare(stages["test"])
    save(output / "report.json", report)
    (output / "report.md").write_text(markdown(report))
    return report
