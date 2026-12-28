"""Local spans and counters. No global exporters, baggage or exception recording."""

from __future__ import annotations

import logging
import os
import re
import time
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock
from typing import TYPE_CHECKING

from opentelemetry.context import Context
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import Link, Span, SpanContext, set_span_in_context
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

from .export import LoopbackExporter
from .journal import history

if TYPE_CHECKING:
    from tensorshift.storage import Ledger

SCHEMA = "https://opentelemetry.io/schemas/1.46.0"
LOG = logging.getLogger(__name__)
STATUS = {
    "succeeded",
    "schema",
    "no_route",
    "deadline",
    "outcome_unknown",
    "budget",
    "cancelled",
    "pre_dispatch",
    "partial_output",
}


def bounded(value: str | None, allowed: set[str]) -> str:
    return value if value and value in allowed else "other"


def identity(value: str) -> str:
    return (
        value
        if re.fullmatch(r"req_[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", value)
        else "unknown"
    )


class Trace:
    def __init__(self, telemetry: Telemetry, root: Span):
        self.telemetry = telemetry
        self.root = root

    @contextmanager
    def stage(self, stage: str, backend: str | None = None) -> Iterator[None]:
        name = bounded(stage, {"selection", "reservation", "call", "validation"})
        target = bounded(backend, {"mock-a", "mock-b", "ollama", "compatible"})
        span = self.telemetry.tracer.start_span(
            "tensorshift." + name,
            context=set_span_in_context(self.root, Context()),
            attributes={"tensorshift.backend": target} if backend else None,
        )
        start = time.monotonic()
        try:
            yield
        finally:
            if name == "call":
                self.telemetry.attempts.labels(target).observe(time.monotonic() - start)
            span.end()

    def finish(self, status: str, elapsed_ms: int) -> None:
        reason = bounded(status, STATUS)
        self.root.set_attribute("tensorshift.status", reason)
        self.root.set_attribute("tensorshift.elapsed_ms", elapsed_ms)
        self.telemetry.jobs.labels(reason).observe(elapsed_ms / 1000)
        LOG.info("TensorShift job ended (%s)", reason)


class Telemetry:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.provider = TracerProvider(
            resource=Resource({"service.name": "tensorshift"}, schema_url=SCHEMA),
            sampler=ALWAYS_ON,
            shutdown_on_exit=False,
        )
        self.tracer = self.provider.get_tracer("tensorshift", "1", schema_url=SCHEMA)
        self.recent: OrderedDict[str, SpanContext] = OrderedDict()
        self.lock = Lock()
        self.jobs = Histogram(
            "ts_job_seconds",
            "Terminal job time including simulated work",
            ["status"],
            registry=self.registry,
        )
        self.attempts = Histogram(
            "ts_call_seconds",
            "Adapter call wall time",
            ["backend"],
            registry=self.registry,
        )
        self.responses = Counter(
            "ts_http", "Protected responses", ["class"], registry=self.registry
        )
        self.exporter: LoopbackExporter | None = None
        if port := os.getenv("TS_OTLP_PORT"):
            try:
                self.exporter = LoopbackExporter(int(port), self.registry)
            except (ValueError, RuntimeError):
                Counter(
                    "ts_export_configuration_errors",
                    "Local trace export unavailable",
                    registry=self.registry,
                ).inc()
            else:
                self.provider.add_span_processor(self.exporter)

    def http(self, status_code: int) -> None:
        self.responses.labels(
            bounded(f"{status_code // 100}xx", {"2xx", "3xx", "4xx", "5xx"})
        ).inc()

    @contextmanager
    def job(self, request_id: str, task: str, policy: str) -> Iterator[Trace]:
        rid = identity(request_id)
        root = self.tracer.start_span(
            "tensorshift.job",
            context=Context(),
            attributes={
                "tensorshift.request_id": rid,
                "tensorshift.task": bounded(task, {"chat", "extract_order"}),
                "tensorshift.policy": bounded(
                    policy, {"fixed", "cheapest", "adaptive", "predictive", "reactive"}
                ),
            },
        )
        try:
            yield Trace(self, root)
        finally:
            with self.lock:
                self.recent[rid] = root.get_span_context()
                if len(self.recent) > 1024:
                    self.recent.popitem(last=False)
            root.end()

    def verdict(self, request_id: str, verdict: str) -> None:
        rid = identity(request_id)
        with self.lock:
            parent = self.recent.pop(rid, None)
        self.tracer.start_span(
            "tensorshift.verdict",
            context=Context(),
            attributes={
                "tensorshift.request_id": rid,
                "tensorshift.verdict": bounded(verdict, {"pass", "fail"}),
            },
            links=[Link(parent)] if parent else [],
        ).end()

    def render(self, ledger: Ledger) -> str:
        return (generate_latest(self.registry) + history(ledger)).decode("utf-8")

    def close(self) -> None:
        self.provider.shutdown()
