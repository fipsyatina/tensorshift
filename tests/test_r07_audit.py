"""Only synthetic fixtures and hand-computable timings, no final partition."""

import gzip
import json
from collections import Counter
from pathlib import Path

import pytest

from research.r07.audit import (
    CANDIDATE,
    FLOW,
    Clock,
    Row,
    alarm,
    audit,
    burden,
    episodes,
    fingerprint,
    ledger,
    openings,
    project,
    samples,
    warnings,
)


def test_closed_endpoints_and_elapsed_clear() -> None:
    mac = Clock(
        starts=[105000] * 9 + [105550] + [136100] * 9 + [166649] * 9,
        ends=[105550, 106100] + [107000] * 8 + [136650] * 9 + [167000] * 9,
    )
    assert mac.waiting(105550) == 8
    assert mac.waiting(106100) == 7
    assert mac.breaches() == [(105000, 106100), (136100, 136650), (166649, 167000)]
    assert episodes(mac) == [105000, 136100]


def test_elapsed_reset_is_not_an_immediate_hit() -> None:
    # A positive on the required reset tick keeps the old alarm alive.
    assert alarm([60000, 80000, 105000], 5000, 75000) == dict(
        active=True, delay=30000, miss=False
    )
    assert alarm([60000, 90000], 15000, 60000) == dict(
        active=True, delay=60000, miss=True
    )
    # A real response on the final tick is distinct from a capped miss.
    assert alarm([60000, 150000], 15000, 90000) == dict(
        active=False, delay=60000, miss=False
    )


def test_irrevocable_first_warning_and_cluster_edges() -> None:
    clusters, records = warnings(
        {
            65000: 80000,
            75000: 120000,
            120000: 120000,
            180000: 225000,
            210000: 225000,
            245000: 260000,
        },
        [120000, 150000],
    )
    assert records == [(120000, 65000, False), (150000, 120000, True)]
    assert clusters == [180, 245]


def test_predecessor_forecast_excludes_future() -> None:
    mac = Clock(eligible=[15000, 30000, 45000, 60000] * 30)
    mac.eligible.sort()
    earlier = project(mac, 60000)
    assert earlier["models"][CANDIDATE] == [9, 45]
    mac.eligible += [60001] * 50
    assert project(mac, 60000) == earlier
    assert project(mac, 65000)["models"][CANDIDATE] == [9, 15]


def test_fifo_rejects_misreported_holds_and_work() -> None:
    job = dict(
        case="A",
        ms=1,
        stratum="single",
        private=True,
        target="mac",
        elapsed=550,
        nusd=1000000,
        timely=False,
        remaining=7999000000,
    )
    assert ledger([job]).ends == [551]
    with pytest.raises(ValueError, match="charge"):
        ledger([job | dict(remaining=8000000000)])
    with pytest.raises(ValueError, match="duplicate"):
        ledger([job, job])


def test_integer_alarm_boundaries_and_violation() -> None:
    counts = Counter({("5", CANDIDATE): 24, ("15", CANDIDATE): 21, ("5", FLOW): 18})
    rows = [dict(false=counts)] + [dict(false=Counter()) for _ in range(19)]
    assert burden(rows, dict(alarm=True))["alarm"]
    counts["15", CANDIDATE] -= 1
    with pytest.raises(ValueError, match="alarm guard"):
        burden(rows, dict(alarm=True))


def test_audit_rejects_altered_raw_prediction(tmp_path: Path) -> None:
    models = [CANDIDATE, FLOW, "trend-v1", "persistence-v1", "current"]
    issued: Row = {
        str(step): [
            dict(t=t, q=0, models={key: [0, None] for key in models})
            for t in range(60, 901, step)
        ]
        for step in (15, 5)
    }
    raw: list[Row] = []
    scores: list[Row] = []
    miss = dict(active=False, delay=60000, miss=True, false=[], matches=[])
    for i in range(6):
        common = dict(
            seed=i,
            kind="gradual" if i < 3 else "surprise",
            profile=("steady", "burst", "overload")[i % 3],
        )
        raw.append(
            dict(
                **common,
                day=i,
                epoch=1830297600 + i * 86400,
                change=320000,
                duration=60000,
                twins={
                    k: dict(
                        jobs=[],
                        issued=issued,
                        work=fingerprint([]),
                        input=fingerprint([]),
                        telemetry=samples(Clock(), [], 1830297600 + i * 86400),
                    )
                    for k in ("shock", "placebo")
                },
            )
        )
        scores.append(
            dict(
                **common,
                attributed=None,
                truth=dict.fromkeys(
                    ("shock", "placebo"),
                    dict(first=None, sustained=None, sampled=None, observable=None),
                ),
                opening=dict.fromkeys(
                    ("5", "15"), dict(first={}, sustained={}, sampled={}, attributed={})
                ),
                twins={
                    k: {g: dict.fromkeys(models, miss) for g in issued}
                    for k in ("shock", "placebo")
                },
            )
        )
    summary: Row = dict.fromkeys(
        ("gradual", "surprise"),
        dict(
            guards=dict(
                alarm=True, coverage=True, support=False, useful=False, specific=False
            ),
            intervals=dict.fromkeys(
                ("shock", "placebo", "specific", "false_h"),
                dict(
                    point=0,
                    lower=0,
                    upper=0,
                    valid=2400,
                    invalid=0,
                    informative=0,
                    support=False,
                ),
            ),
        ),
    )

    summary.update(evidence="INCONCLUSIVE", operational=True, decision="NO_TRIAL")

    def emit() -> None:
        with gzip.open(tmp_path / "events.jsonl.gz", "wt") as stream:
            for row in raw:
                print(json.dumps(row), file=stream)
        (tmp_path / "scores.json").write_text(json.dumps(scores))
        (tmp_path / "summary.json").write_text(json.dumps(summary))

    emit()
    result = audit(tmp_path)
    assert result["totals"]["projections"] == 12 * (169 + 57) * 5
    summary["decision"] = "CHECK_OVERHEAD"
    emit()
    with pytest.raises(ValueError, match="routing trial decision"):
        audit(tmp_path)
    summary["decision"] = "NO_TRIAL"
    summary["gradual"]["intervals"]["shock"]["upper"] = 1
    emit()
    with pytest.raises(ValueError, match="paired inference"):
        audit(tmp_path)
    issued["5"][1]["models"][FLOW] = [8, 30]
    emit()
    with pytest.raises(ValueError, match="peak or crossing"):
        audit(tmp_path)


def test_openings_count_exact_lead_and_latency() -> None:
    assert openings(300000, 305000, 335000, 5000) == dict(
        change=[6, 6, 5, 1],
        change_action=[6, 5, 4, 0],
        observable=[6, 6, 5, 1],
        observable_action=[6, 5, 4, 0],
    )
    assert openings(300000, None, 335000, 15000)["observable"] == [0] * 4
