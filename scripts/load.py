"""Nine closed-loop series against the installed loopback server and a disposable journal."""

import hashlib
import json
import math
import os
import platform
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from http.client import HTTPConnection, HTTPException
from importlib.metadata import version
from pathlib import Path
from threading import Barrier, Event
from uuid import UUID

import psutil
import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from tensorshift.evaluation import verify

JOBS = 300
PRICE = 10_000_000
ORDER = ((1, 10, 30), (10, 30, 1), (30, 1, 10))
OUTPUT = Path("reports/release/load.json")


@dataclass(frozen=True)
class Sample:
    status: str
    elapsed_ms: float
    rid: UUID | None
    exact: bool


def local_order(connection, case_id):
    order = f"TS-{case_id:05}"
    cents = 1250 + case_id % 499
    text = f"Order {order} contains one notebook. Total USD {cents // 100}.{cents % 100:02d}."
    body = json.dumps(
        {
            "model": "tensorshift/auto",
            "messages": [{"role": "user", "content": text}],
            "max_completion_tokens": 128,
        }
    )
    headers = {
        "Authorization": "Bearer " + os.environ["TS_CLIENT_TOKEN"],
        "Idempotency-Key": f"load-v1-{case_id}",
        "Content-Type": "application/json",
        "X-TS-Task": "extract_order",
        "X-TS-Privacy": "local_only",
    }
    before = time.perf_counter()
    try:
        connection.request("POST", "/v1/chat/completions", body, headers)
        reply = connection.getresponse()
        data = reply.read()
    except (HTTPException, OSError):
        connection.close()
        return Sample(
            "transport_error", (time.perf_counter() - before) * 1000, None, False
        )
    elapsed = (time.perf_counter() - before) * 1000
    if reply.status != 200:
        return Sample(str(reply.status), elapsed, None, False)
    try:
        payload = json.loads(data)
        rid = UUID(payload["id"].removeprefix("req_"))
        content = payload["choices"][0]["message"]["content"]
        correct = (
            payload["id"] == reply.getheader("X-Request-ID")
            and verify(
                content, {"order_id": order, "currency": "USD", "total_cents": cents}
            )
            is True
        )
        return Sample("200", elapsed, rid, correct)
    except (KeyError, IndexError, ValueError, TypeError, AttributeError):
        return Sample("invalid_response", elapsed, None, False)


@contextmanager
def serve():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("TS_")
        or k
        in {"TS_CLIENT_TOKEN", "TS_VERIFIER_TOKEN", "TS_DATABASE_URL", "TS_HMAC_SECRET"}
    }
    env.update(TS_PORT=str(port), TS_DAILY_CAP_NUSD="100000000000")
    with tempfile.TemporaryFile() as logs:
        child = subprocess.Popen(
            [str(Path(sys.executable).parent / "tensorshift"), "serve"],
            env=env,
            stdout=logs,
            stderr=logs,
        )
        try:
            for _ in range(200):
                if child.poll() is not None:
                    raise RuntimeError("Service stopped before readiness")
                probe = HTTPConnection("127.0.0.1", port, timeout=2)
                try:
                    probe.request("GET", "/readyz")
                    reply = probe.getresponse()
                    reply.read()
                    if reply.status == 200:
                        break
                except (OSError, HTTPException):
                    pass
                finally:
                    probe.close()
                time.sleep(0.05)
            else:
                raise RuntimeError("Service readiness timeout")
            yield port, psutil.Process(child.pid)
        finally:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise RuntimeError("Server shutdown exceeded ten seconds") from None


def p95(data):
    ordered = sorted(data)
    return round(ordered[math.ceil(0.95 * len(ordered)) - 1], 3) if ordered else None


def check_db(db, measured, expected):
    ids = [sample.rid for sample in measured if sample.rid is not None]
    row = db.execute(
        """
        SELECT count(*) jobs,
        count(*) FILTER(WHERE status='succeeded') AS delivered,
        percentile_disc(0.95) WITHIN GROUP (ORDER BY extract(epoch FROM finished_at-created_at)*1000)::float8 AS wall_ms,
        percentile_disc(0.95) WITHIN GROUP (ORDER BY elapsed_ms) AS recorded_ms
        FROM requests WHERE request_id=ANY(%s::uuid[])
    """,
        [ids],
    ).fetchone()
    totals = db.execute("""
        SELECT count(*) attempts, count(s.attempt_id) receipts,
          count(*) FILTER(WHERE a.state<>'resolved' OR a.external OR a.backend<>'mock-b'
             OR a.ordinal<>1 OR NOT a.delivered OR s.source<>'synthetic'
             OR s.cost_nusd<>10000000 OR a.cost_nusd IS DISTINCT FROM s.cost_nusd) faults,
          COALESCE(sum(s.cost_nusd),0)::bigint settled_nusd,
          (SELECT count(*) FROM requests) jobs,
          (SELECT count(*) FROM requests WHERE finished_at IS NULL) active,
          (SELECT sum(held_nusd)::bigint FROM budgets) held_nusd,
          (SELECT sum(spent_nusd)::bigint FROM budgets) spent_nusd
        FROM attempts a LEFT JOIN settlements s USING(attempt_id)
    """).fetchone()
    balanced = (
        row["jobs"] == row["delivered"] == len(set(ids)) == JOBS
        and totals["attempts"] == totals["receipts"] == totals["jobs"] == expected
        and totals["faults"] == totals["active"] == totals["held_nusd"] == 0
        and totals["settled_nusd"] == totals["spent_nusd"] == expected * PRICE
    )
    return {"series_journal": row, "cumulative_journal": totals, "balanced": balanced}


def run_series(db, port, process, clients, block, offset):
    warm = Barrier(clients + 1, timeout=30)
    done = Event()

    def worker(i):
        connection = HTTPConnection("127.0.0.1", port, timeout=15)
        try:
            warmup = local_order(connection, offset + i)
            warm.wait()
            rows = [
                local_order(connection, offset + clients + n)
                for n in range(i, JOBS, clients)
            ]
            return warmup, rows, time.perf_counter()
        finally:
            connection.close()

    def monitor():
        samples = []
        while True:
            sessions = db.execute("""
              SELECT count(*) AS total,count(*) FILTER(WHERE state='active') AS active
              FROM pg_stat_activity WHERE datname=current_database() AND usename=current_user
              AND pid<>pg_backend_pid() AND backend_type='client backend'
            """).fetchone()
            samples.append(
                (process.memory_info().rss, sessions["total"], sessions["active"])
            )
            if done.wait(0.01):
                return samples

    with ThreadPoolExecutor(max_workers=clients + 1) as pool:
        futures = [pool.submit(worker, i) for i in range(clients)]
        warm_start = time.perf_counter()
        while warm.n_waiting < clients and not warm.broken:
            if time.perf_counter() - warm_start > 25 or any(f.done() for f in futures):
                warm.abort()
                raise RuntimeError("Warm-up did not reach the barrier")
            time.sleep(0.001)
        rss_before = process.memory_info().rss
        sampling = pool.submit(monitor)
        try:
            started = time.perf_counter()
            warm.wait()
            results = [future.result() for future in futures]
        finally:
            done.set()
        readings = sampling.result()
    duration = max(finished for _, _, finished in results) - started
    measured = [s for _, data, _ in results for s in data]
    warm_errors = sum(not sample.exact for sample, _, _ in results)
    correct = [s for s in measured if s.exact]
    audit = check_db(db, measured, offset + clients + JOBS)
    return {
        "block": block,
        "clients": clients,
        "warmup_jobs": clients,
        "warmup_errors": warm_errors,
        "duration_s": round(duration, 6),
        "offered": len(measured),
        "verified": len(correct),
        "status_counts": dict(Counter(s.status for s in measured)),
        "errors": len(measured) - len(correct),
        "posted_per_s": round(len(measured) / duration, 2),
        "verified_per_s": round(len(correct) / duration, 2),
        "wire_p95_ms": p95(s.elapsed_ms for s in measured),
        "verified_wire_p95_ms": p95(s.elapsed_ms for s in correct),
        "wire_over_10s": sum(s.elapsed_ms > 10000 for s in measured),
        "rss_start_bytes": rss_before,
        "rss_peak_bytes": max(r[0] for r in readings),
        "rss_end_bytes": process.memory_info().rss,
        "peak_connections": max(r[1] for r in readings),
        "peak_active_connections": max(r[2] for r in readings),
        "samples": len(readings),
        **audit,
    }


def identity():
    digest = hashlib.sha256()
    for path in sorted(Path("src/tensorshift").rglob("*.py")):
        digest.update(path.as_posix().encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def hardware():
    cpu = platform.processor()
    if sys.platform == "darwin":
        cpu = subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
    return {
        "processor": cpu,
        "architecture": platform.machine(),
        "logical_cpus": psutil.cpu_count(),
        "memory_bytes": psutil.virtual_memory().total,
        "system": platform.system(),
        "release": platform.mac_ver()[0] or platform.release(),
    }


def main():
    dsn = os.environ.get("TS_TEST_DATABASE_URL")
    if (
        not dsn
        or dsn != os.getenv("TS_DATABASE_URL")
        or not conninfo_to_dict(dsn).get("host", "").startswith("/tmp/tspg-")
    ):
        raise SystemExit("Use scripts/postgres.py run with a fresh private cluster")
    report = {
        "hardware": hardware(),
        "utc": datetime.now(UTC).isoformat(),
        "source_sha256": identity(),
        "python": platform.python_version(),
        "package": version("tensorshift"),
        "series": [],
    }
    with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as db:
        if db.execute("SELECT 1 FROM requests LIMIT 1").fetchone():
            raise SystemExit("Refusing nonempty workspace")
        report["postgresql"] = db.execute("SHOW server_version").fetchone()[
            "server_version"
        ]
        with serve() as (port, process):
            offset = 0
            for block, levels in enumerate(ORDER, 1):
                for clients in levels:
                    row = run_series(db, port, process, clients, block, offset)
                    report["series"].append(row)
                    offset += clients + JOBS
                    print(
                        block,
                        clients,
                        row["verified"],
                        row["wire_p95_ms"],
                        row["balanced"],
                        flush=True,
                    )
    report["source_unchanged"] = report["source_sha256"] == identity()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    if not report["source_unchanged"] or any(
        not row["balanced"]
        or row["errors"]
        or row["warmup_errors"]
        or row["wire_over_10s"]
        for row in report["series"]
    ):
        raise SystemExit("Review incomplete local load evidence")


if __name__ == "__main__":
    main()
