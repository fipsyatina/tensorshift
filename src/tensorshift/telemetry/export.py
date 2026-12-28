"""One bounded, nonblocking producer. Never contact an external exporter."""

from http.client import HTTPConnection
from queue import Empty, Full, Queue
from threading import Event, Thread

from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceResponse,
)
from opentelemetry.sdk.trace import ReadableSpan, SpanProcessor
from prometheus_client import CollectorRegistry, Counter, Gauge


class LoopbackExporter(SpanProcessor):
    def __init__(self, port: int, registry: CollectorRegistry, capacity: int = 256):
        if not 0 < port <= 65535 or capacity <= 0:
            raise ValueError("Invalid local export configuration")
        self.port = port
        self.queue: Queue[ReadableSpan] = Queue(capacity)
        self.stop = Event()
        self.drops = Counter(
            "ts_trace_dropped", "Spans lost", ["cause"], registry=registry
        )
        self.sent = Counter("ts_trace_sent", "Spans sent", registry=registry)
        self.last = Gauge(
            "ts_trace_last_success_seconds",
            "Last OTLP acceptance in UTC",
            registry=registry,
        )
        Gauge("ts_trace_queued", "Pending spans", registry=registry).set_function(
            self.queue.qsize
        )
        self.thread = Thread(target=self._send, daemon=True)
        self.thread.start()

    def on_end(self, span: ReadableSpan) -> None:
        try:
            self.queue.put_nowait(span)
        except Full:
            self.drops.labels("full").inc()

    def _send(self) -> None:
        while not self.stop.is_set() or not self.queue.empty():
            try:
                batch = [self.queue.get(timeout=0.1)]
            except Empty:
                continue
            while len(batch) < 64:
                try:
                    batch.append(self.queue.get_nowait())
                except Empty:
                    break
            connection = HTTPConnection("127.0.0.1", self.port, timeout=0.5)
            try:
                connection.request(
                    "POST",
                    "/v1/traces",
                    encode_spans(batch).SerializeToString(),
                    {"Content-Type": "application/x-protobuf"},
                )
                response = connection.getresponse()
                body = response.read(65537)
                if response.status != 200 or len(body) > 65536:
                    self.drops.labels("rejected").inc(len(batch))
                    continue
                reply = ExportTraceServiceResponse()
                reply.ParseFromString(body)
                rejected = reply.partial_success.rejected_spans
                if rejected < 0 or rejected > len(batch):
                    raise ValueError("Invalid response count")
                if rejected:
                    self.drops.labels("rejected").inc(rejected)
                if rejected < len(batch):
                    self.sent.inc(len(batch) - rejected)
                    self.last.set_to_current_time()
            except Exception:
                self.drops.labels("transport").inc(len(batch))
            finally:
                connection.close()
                for _ in batch:
                    self.queue.task_done()

    def shutdown(self) -> None:
        self.stop.set()
        self.thread.join(timeout=3)
