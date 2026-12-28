"""Private persistent or disposable Unix-socket PostgreSQL for local checks."""

import argparse
import hashlib
import json
import os
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[1]
KEY = hashlib.sha256(bytes(ROOT)).hexdigest()[:12]
BASE = Path.home() / ".local/share/tensorshift" / KEY
PRIVATE = BASE / "pg16/bin"
PG = Path(
    os.environ.get("TS_PGBIN")
    or (
        PRIVATE
        if PRIVATE.exists()
        else Path(shutil.which("pg_ctl") or "/missing/pg_ctl").parent
    )
).resolve()


def control(folder, *args, check=True):
    return subprocess.run(
        [PG / "pg_ctl", "-D", folder / "data", "-w", *args],
        check=check,
        stdout=subprocess.DEVNULL,
    ).returncode


def stop(folder):
    if (folder / "data").exists() and control(folder, "status", check=False) == 0:
        control(folder, "stop", "-m", "fast")


def start(folder):
    folder.mkdir(mode=0o700, exist_ok=True, parents=True)
    if folder.stat().st_mode & 0o077:
        raise RuntimeError("Private directory required")
    secrets_path = folder / "secrets.json"
    if not secrets_path.exists():
        values = {
            key: secrets.token_hex(32)
            for key in (
                "ts_admin",
                "ts_owner",
                "ts_app",
                "ts_reader",
                "TS_CLIENT_TOKEN",
                "TS_VERIFIER_TOKEN",
                "TS_HMAC_SECRET",
            )
        }
        with secrets_path.open("x") as handle:
            json.dump(values, handle)
    values = json.loads(secrets_path.read_text())
    if "ts_reader" not in values:
        values["ts_reader"] = secrets.token_hex(32)
        temporary = folder / "reader.tmp"
        with temporary.open("x") as f:
            json.dump(values, f)
        temporary.replace(secrets_path)
    data = folder / "data"
    if not data.exists():
        subprocess.run(
            [
                PG / "initdb",
                "-D",
                data,
                "-U",
                "ts_admin",
                "--auth-local=scram-sha-256",
                "--auth-host=reject",
                "--no-locale",
                "-E",
                "UTF8",
                "--pwfile=/dev/stdin",
            ],
            input=values["ts_admin"] + "\n",
            text=True,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        with (data / "postgresql.conf").open("a") as handle:
            handle.write("\nlisten_addresses = ''\ntimezone = 'UTC'\n")
            handle.write(
                "unix_socket_directories = '" + str(folder).replace("'", "''") + "'\n"
            )
            handle.write(
                "unix_socket_permissions = 0700\nlog_min_error_statement = panic\n"
            )
    if control(folder, "status", check=False) != 0:
        control(folder, "-l", folder / "postgres.log", "start")

    def dsn(role, db="tensorshift"):
        return make_conninfo(
            user=role, dbname=db, host=str(folder), password=values[role], port=5432
        )

    with psycopg.connect(dsn("ts_admin", "postgres"), autocommit=True) as db:
        for role in ("ts_owner", "ts_app", "ts_reader"):
            if not db.execute(
                "SELECT 1 FROM pg_roles WHERE rolname=%s", [role]
            ).fetchone():
                verifier = db.pgconn.encrypt_password(
                    values[role].encode(), role.encode()
                )
                db.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(role), sql.Literal(verifier.decode())
                    )
                )
        if not db.execute(
            "SELECT 1 FROM pg_database WHERE datname='tensorshift'"
        ).fetchone():
            db.execute("CREATE DATABASE tensorshift OWNER ts_owner")
            db.execute("REVOKE ALL ON DATABASE tensorshift FROM PUBLIC")
        db.execute("GRANT CONNECT ON DATABASE tensorshift TO ts_app, ts_reader")
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.attributes["dsn"] = dsn("ts_owner")
    command.upgrade(cfg, "head")
    env = {key: value for key, value in values.items() if key.startswith("TS_")}
    env.update(
        TS_DATABASE_URL=dsn("ts_app"),
        TS_READER_URL=dsn("ts_reader"),
        TS_DAILY_CAP_NUSD="1000000000",
    )
    (folder / "runtime.env").write_text(
        "".join(f"export {name}={shlex.quote(value)}\n" for name, value in env.items())
    )
    return {
        **env,
        "TS_TEST_DATABASE_URL": dsn("ts_app"),
        "TS_READER_URL": dsn("ts_reader"),
        "TS_MIGRATION_URL": dsn("ts_owner"),
        "TS_ADMIN_URL": dsn("ts_admin", "postgres"),
        "TS_PGBIN": str(PG),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "env", "stop", "run"])
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    folder = BASE / "local"
    if args.action == "env":
        if not (folder / "runtime.env").is_file():
            raise SystemExit("Run start first")
        print(folder / "runtime.env")
        return 0
    if not (PG / "pg_ctl").exists():
        raise SystemExit("Set TS_PGBIN or run python scripts/postgres-build.py first")
    if args.action == "stop":
        stop(folder)
    elif args.action == "start":
        start(folder)
        print("Private database ready")
    else:
        cmd = args.command
        if not cmd:
            parser.error("run requires a command")
        with tempfile.TemporaryDirectory(prefix="tspg-", dir="/tmp") as workdir:
            tmp = Path(workdir)
            try:
                env = {**os.environ, **start(tmp)}
                env["PATH"] = (
                    str(Path(sys.executable).parent)
                    + os.pathsep
                    + os.environ.get("PATH", "")
                )
                os.umask(0o022)
                return subprocess.run(cmd, env=env).returncode
            finally:
                stop(tmp)
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit(f"Private cluster failed ({type(exc).__name__})")
