"""One-way liveness indication. A failed poll never replaces a prior timestamp."""

import os
import time

import httpx
import psycopg

from tensorshift.services.workspace import Workspace


def heartbeat(probe: httpx.Client, port: int) -> str:
    response = probe.get(f"http://127.0.0.1:{port}/metrics", follow_redirects=False)
    response.raise_for_status()
    if "otelcol_" not in response.text:
        raise ValueError("Unexpected collector endpoint")
    with psycopg.connect(Workspace.load().dsn, connect_timeout=3) as db:
        row = db.execute("""INSERT INTO collector_health(singleton,last_ok)
                VALUES(true,clock_timestamp()) ON CONFLICT(singleton) DO UPDATE SET last_ok=excluded.last_ok
                RETURNING to_char(last_ok AT TIME ZONE 'UTC','HH24:MI:SS')""").fetchone()
        assert row
        return str(row[0])


def watch() -> None:
    port = int(os.environ.get("TS_COLLECTOR_METRICS_PORT", "8888"))
    with httpx.Client(timeout=3, trust_env=False) as probe:
        while True:
            try:
                print("Collector available UTC", heartbeat(probe, port), flush=True)
            except (httpx.HTTPError, ValueError, psycopg.Error):
                print("Collector or journal unavailable", flush=True)
            time.sleep(15)


if __name__ == "__main__":
    try:
        watch()
    except KeyboardInterrupt:
        pass
