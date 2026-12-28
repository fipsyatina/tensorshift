"""Log forecasts at simulation ticks, before the next request can arrive."""

from dataclasses import asdict

from tensorshift.evaluation.predictive import CONTEXT, Row
from tensorshift.forecasting.estimator import Forecast, Signal
from tensorshift.forecasting.score import reconcile
from tensorshift.research_v2.forecast import Bucket
from tensorshift.research_v2.simulation import simulate
from tensorshift.research_v2.workload import Trace

from .design import CONTROLS, FIT, ISSUES
from .forecast import forecast


def run(trace: Trace, models: tuple[str, ...]) -> Row:
    events: list[Row] = []
    history: list[Bucket] = []
    pending: dict[int, list[Forecast]] = {}
    issued: list[Row] = []
    outcomes: list[Row] = []
    signals: list[Row] = []

    def record(channel: str, row: Row) -> None:
        if channel == "jobs":
            events.append(
                {
                    k: row[k]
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
            return
        if channel != "signals":
            raise ValueError("Unexpected action under passive projection")
        signal = Signal(**(row["signal"] | dict(context=CONTEXT)))
        b = Bucket(
            signal,
            *(
                row[k]
                for k in ("offered", "eligible", "private", "denied", "offloaded")
            ),
        )
        history.append(b)
        signals.append(asdict(b))
        now = signal.observed_at
        t = now - trace.epoch
        if t in ISSUES:
            for model in models:
                f = forecast(history, now, model)
                issued.append(
                    dict(
                        origin=t,
                        model=model,
                        id=f.forecast_id,
                        reason=f.reason,
                        feature_times=[
                            [s.observed_at, s.available_at] for s in f.features
                        ],
                        peak=f.peak_queue,
                        memory=f.min_headroom_bytes,
                        nusd=f.spend_nusd,
                        delay=f.latency_ms,
                        cross=f.queue_breach_s,
                        low=f.memory_breach_s,
                    )
                )
                pending.setdefault(f.horizon_end, []).append(f)
        for f in pending.pop(now, []):
            outcomes.append(reconcile(f, [b.signal for b in history], now))

    simulate(trace, "reactive", FIT, (CONTROLS[-1],), record)
    if pending or len(outcomes) != len(issued):
        raise ValueError("Incomplete follow-through")
    return dict(jobs=events, signals=signals, issued=issued, outcomes=outcomes)


def prefixes(meta: Row, twins: Row) -> None:
    stop = meta["change"]
    epoch = meta["traces"]["shock"]["epoch"]
    histories = []
    for twin in ("shock", "placebo"):
        r = twins[twin]
        histories.append(
            (
                [e for e in r["jobs"] if e["ms"] <= stop * 1000],
                [s for s in r["signals"] if s["signal"]["observed_at"] <= epoch + stop],
                [p for p in r["issued"] if p["origin"] <= stop],
            )
        )
    if histories[0] != histories[1]:
        raise ValueError("Nonidentical paired prefixes")
