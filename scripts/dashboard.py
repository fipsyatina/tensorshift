"""Private Grafana process, pinned to loopback with an isolated state directory."""

import argparse
import os
import runpy
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).resolve().parents[1]
GRAFANA = Path(
    os.environ.get("TS_GRAFANA_HOME", ROOT / ".tools/monitor/grafana")
).resolve()
PROVISIONING = ROOT / "ops/grafana/provisioning"


def unused_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def stop(process):
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


@contextmanager
def grafana(folder, password, port):
    local = folder / "provisioning"
    shutil.copytree(PROVISIONING, local)
    pg = conninfo_to_dict(os.environ["TS_READER_URL"])
    if (
        pg.get("user") != "ts_reader"
        or not pg.get("host", "").startswith("/")
        or pg.get("dbname") != "tensorshift"
        or pg.get("port", "5432") != "5432"
    ):
        raise RuntimeError("The dashboard requires the restricted local reader")
    shutil.copyfile(local / "native/reader.yaml", local / "datasources/reader.yaml")
    url = f"http://127.0.0.1:{port}"
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(folder),
        "TMPDIR": str(folder),
        "GF_PATHS_PROVISIONING": str(local),
        "GF_PATHS_DATA": str(folder / "data"),
        "GF_PATHS_LOGS": str(folder / "logs"),
        "GF_PATHS_PLUGINS": str(folder / "plugins"),
        "GF_PATHS_BUNDLED_PLUGINS": str(GRAFANA / "data/plugins-bundled"),
        "GF_LOG_LEVEL": "error",
        "GF_SERVER_HTTP_ADDR": "127.0.0.1",
        "GF_SERVER_HTTP_PORT": str(port),
        "GF_SERVER_ROOT_URL": url,
        "GF_SECURITY_ADMIN_PASSWORD": password,
        "GF_SECURITY_SECRET_KEY": secrets.token_hex(32),
        "GF_ANALYTICS_REPORTING_ENABLED": "false",
        "GF_ANALYTICS_CHECK_FOR_UPDATES": "false",
        "GF_ANALYTICS_CHECK_FOR_PLUGIN_UPDATES": "false",
        "GF_SECURITY_DISABLE_GRAVATAR": "true",
        "GF_PLUGINS_PREINSTALL_DISABLED": "true",
        "GF_PLUGINS_PREINSTALL_AUTO_UPDATE": "false",
        "GF_PLUGINS_PUBLIC_KEY_RETRIEVAL_DISABLED": "true",
        "GF_SNAPSHOTS_EXTERNAL_ENABLED": "false",
        "GF_NEWS_NEWS_FEED_ENABLED": "false",
        "GF_USERS_ALLOW_SIGN_UP": "false",
        "GF_AUTH_ANONYMOUS_ENABLED": "false",
        "TS_PROMETHEUS_URL": "http://127.0.0.1:9090",
        "TS_DASHBOARD_DIR": str(ROOT / "ops/grafana/dashboards"),
        "TS_PG_SOCKET": pg["host"],
        "TS_READER_PASSWORD": pg["password"],
        "HTTP_PROXY": "http://127.0.0.1:1",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "NO_PROXY": "127.0.0.1,localhost",
    }
    with (folder / "grafana.log").open("wb") as logs:
        server = subprocess.Popen(
            [GRAFANA / "bin/grafana", "server", "--homepath", GRAFANA],
            env=env,
            cwd=folder,
            stdout=logs,
            stderr=logs,
        )
        try:
            with httpx.Client(base_url=url, timeout=5, trust_env=False) as client:
                for _ in range(250):
                    if server.poll() is not None:
                        raise RuntimeError("Grafana startup failed")
                    try:
                        if client.get("/api/health").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.1)
                else:
                    raise RuntimeError("Grafana did not become ready")
                if server.poll() is not None:
                    raise RuntimeError("Lost local Grafana process")
                client.auth = ("admin", password)
                if (
                    client.get("/api/datasources/uid/ts-reader/health").status_code
                    != 200
                ):
                    raise RuntimeError("Reader health check failed")
                yield url, client
        finally:
            stop(server)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Run the acceptance suite on an empty test database",
    )
    args = parser.parse_args()
    if args.check:
        if not os.getenv("TS_TEST_DATABASE_URL") or os.getenv(
            "TS_TEST_DATABASE_URL"
        ) != os.getenv("TS_DATABASE_URL"):
            raise SystemExit(
                "Use scripts/postgres.py run with an isolated test database"
            )
        port = unused_port()
        password = secrets.token_hex(32)
    else:
        port = int(os.environ.get("TS_GRAFANA_PORT", "3000"))
        password = os.getenv("TS_GRAFANA_PASSWORD", "")
        if len(password) < 16:
            raise SystemExit("Set TS_GRAFANA_PASSWORD using a private local secret")
    with tempfile.TemporaryDirectory(prefix="tsui-", dir="/tmp") as workdir:
        folder = Path(workdir)
        with grafana(folder, password, port) as (url, client):
            if args.check:
                check = runpy.run_path(str(ROOT / "tests/ui/dashboard.py"))["check"]
                check(folder, url, client, password)
            else:
                print(url + "/d/ts-operations?refresh=15s", flush=True)
                try:
                    while True:
                        time.sleep(1)
                except KeyboardInterrupt:
                    pass


if __name__ == "__main__":
    main()
