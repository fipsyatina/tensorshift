"""Pre-register, execute and independently replay the R04 simulations."""

import gzip
import io
import json
from collections import defaultdict
from contextlib import ExitStack
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import stdev
from zipfile import ZipFile, ZipInfo

from tensorshift.evaluation.predictive import TARGETS, Calibration, Row, encode
from tensorshift.forecasting.estimator import ESTIMATORS
from tensorshift.forecasting.score import summary

from .forecast import MODELS
from .paired import ARMS, PROFILES, compare
from .scoring import passive_report, select
from .simulation import Writer, simulate
from .workload import VALIDATION, Trace, calibrate, design, development, held_out

POLICY = Path("reports/predictive-v2")
FORECAST = Path("reports/forecast-v2")
LOGS = ("jobs", "signals", "issued", "outcomes", "arrivals")


def snapshot() -> bytes:
    """Canonical source snapshot including the unchanged rc1 simulation dependencies."""
    inputs = [
        Path("pyproject.toml"),
        Path("uv.lock"),
        POLICY / "protocol.md",
        FORECAST / "protocol.md",
        *sorted(Path("src/tensorshift").rglob("*.py")),
    ]
    buf = io.BytesIO()
    with ZipFile(buf, "w") as archive:
        for path in inputs:
            # No wall time, host paths or host-specific permissions.
            info = ZipInfo(path.as_posix())
            info.create_system = 3
            archive.writestr(info, path.read_bytes())
    return buf.getvalue()


def _hash(content: bytes) -> str:
    return sha256(content).hexdigest()


def _write(output: Path, name: str, data: object) -> None:
    (output / name).write_bytes(encode(data))


def _zip(output: Path, name: str, data: object) -> None:
    with (
        (output / name).open("xb") as file,
        gzip.GzipFile(
            filename="", mode="wb", fileobj=file, mtime=0, compresslevel=5
        ) as stream,
    ):
        stream.write(encode(data))


def _log(stack: ExitStack, output: Path) -> Writer:
    streams = {}
    for name in LOGS:
        file = stack.enter_context((output / (name + ".jsonl.gz")).open("xb"))
        streams[name] = stack.enter_context(
            gzip.GzipFile(
                filename="", mode="wb", fileobj=file, mtime=0, compresslevel=3
            )
        )

    def append(key: str, row: Row) -> None:
        streams[key].write(encode(row))
        if key == "issued":
            streams[key].flush()

    return append


def _passive(
    traces: list[Trace],
    fit: Calibration,
    models: tuple[str, ...],
    write: Writer,
    out: Path,
    prefix: str,
) -> tuple[Row, list[Row]]:
    samples = []
    for trace in traces:
        for job in trace.jobs:
            # Keep hidden case draws out of the public record.
            write(
                "arrivals",
                dict(
                    seed=trace.seed,
                    case=job.case_id,
                    ms=job.at_ms,
                    private=job.privacy == "local_only",
                    stratum=job.stratum,
                ),
            )
        samples.append((trace, simulate(trace, "shadow", fit, models, write)))
    report = passive_report(samples, models)
    _zip(
        out,
        prefix + "samples.json.gz",
        [
            dict(trace=t.metadata(), queue=r.queue, outcomes=r.outcomes)
            for t, r in samples
        ],
    )
    return report, [
        r.audit
        | dict(attempts=r.cohorts[0]["attempts"], known_nusd=r.cohorts[0]["known_nusd"])
        for _, r in samples
    ]


def roster(traces: list[Row], runs: list[Row], n: int) -> None:
    by_key = {(t["profile"], t["repeat"]): t for t in traces}
    if (
        set(by_key) != {(p, i) for p in PROFILES for i in range(n)}
        or len(traces) != 3 * n
    ):
        raise ValueError("Mismatch with frozen roster")
    if len(runs) != 3 * n * len(ARMS) * 4:
        raise ValueError("Incomplete frozen study")
    for row in runs:
        t = by_key[row["profile"], row["repeat"]]
        if (
            row["arrivals_digest"] != t["arrivals_digest"]
            or row["stratum"] == "all"
            and row["submitted"] != t["submitted"]
        ):
            raise ValueError("Trace mismatches manifest")


def _policies(
    traces: list[Trace],
    fit: Calibration,
    model: str,
    write: Writer,
    audits: list[Row],
    n: int,
) -> tuple[Row, list[Row]]:
    rows: list[Row] = []
    schedule = []
    observed: dict[str, list[Row]] = defaultdict(list)
    for trace, audit in zip(traces, audits, strict=True):
        offset = trace.repeat % len(ARMS)
        arms = ARMS[offset:] + ARMS[:offset]
        schedule.append(dict(**trace.metadata(), arms=arms))
        for arm in arms:
            result = simulate(trace, arm, fit, (model,), write)
            rows.extend(result.cohorts)
            if arm == "reactive" and result.audit["trajectory"] != audit["trajectory"]:
                raise ValueError("Shadow changed serving trajectory")
            if result.outcomes:
                observed[arm].extend(result.outcomes)
            audit.setdefault("independent", []).append(result.audit)
    roster(schedule, rows, n)
    return dict(
        traces=schedule,
        comparison=compare(rows),
        shadow=audits,
        extra_shadow_calls=0,
        extra_shadow_reservations=0,
        external_sends=0,
        acted_windows={
            arm: {
                period: summary([r for r in outcomes if r["period"] == period])
                for period in ("primary", "drain")
            }
            for arm, outcomes in observed.items()
        },
    ), rows


def size(rows: list[Row]) -> Row:
    values = {
        (r["profile"], r["repeat"], r["policy"]): r["known_nusd"] / r["timely_verified"]
        for r in rows
        if r["stratum"] == "all" and r["policy"] in ("v2", "reactive")
    }
    sd = {
        p: stdev(
            values[p, i, "v2"] - values[p, i, "reactive"] for i in range(VALIDATION)
        )
        for p in PROFILES
    }
    target = ceil((1.96 * max(sd.values()) / 10000) ** 2)
    return dict(
        sd_nusd=sd,
        half_width_nusd=10000,
        unclipped=target,
        repeats=max(12, min(16, target)),
    )


def _freeze(code: bytes, forecast: Row, validation: Row) -> Row:
    return dict(
        source_sha256=_hash(code),
        design=design(),
        config_sha256=_hash(encode(design())),
        validation_sha256=_hash(encode(validation)),
        forecast_validation_sha256=_hash(encode(forecast)),
        model=select(forecast),
        size=validation["size"],
        calibration=validation["calibration"],
        calibration_nusd=validation["calibration_nusd"],
        reference="5c520760a77a1346c322e4c112d8ace80cfcfefd",
    )


def frozen() -> Row:
    """Require the exact archived development results before materializing any final case."""
    code = snapshot()
    if code != (POLICY / "source.zip").read_bytes():
        raise ValueError("Source or protocol drift")
    forecast = json.loads((FORECAST / "validation.json").read_bytes())
    policy = json.loads((POLICY / "validation.json").read_bytes())
    expected = _freeze(code, forecast, policy)
    if encode(expected) != (POLICY / "freeze.json").read_bytes():
        raise ValueError("Frozen configuration or validation drift")
    return expected


def validate(output: Path) -> Row:
    output.mkdir(parents=True, exist_ok=False)
    code = snapshot()
    (output / "source.zip").write_bytes(code)
    fit = calibrate()
    calibration, traces = development()
    with ExitStack() as stack:
        write = _log(stack, output)
        cal, cal_audits = _passive(
            calibration, fit, MODELS, write, output, "calibration-"
        )
        forecast, audits = _passive(traces, fit, MODELS, write, output, "")
        model = select(forecast)
        report, rows = _policies(traces, fit, model, write, audits, VALIDATION)
    report.update(
        size=size(rows),
        calibration={k + "-" + s: v for (k, s), v in fit.items()},
        calibration_nusd=sum((t.quote_nusd or 0) * 2000 for t in TARGETS),
        calibration_traces=[t.metadata() for t in calibration],
        calibration_shadow=cal_audits,
    )
    forecast.update(calibration=cal)
    _write(output, "validation.json", report)
    _write(output, "forecast-validation.json", forecast)
    _zip(output, "runs.json.gz", rows)
    lock = _freeze(code, forecast, report)
    _write(output, "freeze.json", lock)
    return dict(model=model, **report["size"], source=lock["source_sha256"])


def final(output: Path) -> Row:
    lock = frozen()
    output.mkdir(parents=True, exist_ok=False)
    _write(output, "freeze.json", lock)
    n = lock["size"]["repeats"]
    model = lock["model"]
    fit = {
        (key, s): tuple(lock["calibration"][key + "-" + s])
        for key, s in ((t.target_id, s) for t in TARGETS for s in ("single", "multi"))
    }
    traces = held_out(n)
    with ExitStack() as stack:
        write = _log(stack, output)
        forecast, audits = _passive(
            traces, fit, (*ESTIMATORS, model), write, output, ""
        )
        report, rows = _policies(traces, fit, model, write, audits, n)
    _write(output, "report.json", report)
    _write(output, "forecast.json", forecast)
    _zip(output, "runs.json.gz", rows)
    manifest = dict(
        freeze=lock,
        traces=report["traces"],
        hashes={p.name: _hash(p.read_bytes()) for p in sorted(output.iterdir())},
    )
    _write(output, "manifest.json", manifest)
    return dict(
        arms=len(rows) // 4,
        submitted=sum(r["submitted"] for r in rows if r["stratum"] == "all"),
        failed_gates=report["comparison"]["failed_gates"],
        active="fixed mock-b",
    )
