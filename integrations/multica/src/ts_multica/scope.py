"""One private grant per synthetic task. State contains no tokens, keys or text."""

import contextlib
import hashlib
import hmac
import json
import os
import re
import socket
import sqlite3
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

PRICE = 10_000_000
CASES = ("c28458", "c12171")
STUDIES = ("allocation", "spikes")
ID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
STEP = r"order-[0-9]{2}"
RID = "req_" + ID
Row = dict[str, Any]


class Denied(Exception):
    """Fixed codes only. Never copy a caller value into diagnostics."""


def require(condition: object, reason: str = "invalid") -> None:
    if not condition:
        raise Denied(reason)


def private(folder: Path) -> None:
    owner = folder.lstat()
    require(folder.is_absolute() and folder.is_dir() and not folder.is_symlink())
    require(owner.st_uid == os.getuid() and not owner.st_mode & 0o077)


@dataclass(frozen=True)
class Scope:
    workspace: str
    agent: str
    task: str
    steps: dict[str, str]
    cap: int
    expires: int
    port: int
    root: str
    state: str
    client: str = field(repr=False)
    secret: str = field(repr=False)
    timeout: float = 6.0

    def check(self) -> None:
        now = time.time()
        require(now < self.expires <= now + 3600, "expired")
        require(
            all(re.fullmatch(ID, s) for s in (self.workspace, self.agent, self.task))
        )
        require(0 < len(self.steps) <= 8 and 0 <= self.cap <= PRICE * 8)
        require(
            all(re.fullmatch(STEP, k) and v in CASES for k, v in self.steps.items())
        )
        require(1024 <= self.port <= 65535 and 0.1 <= self.timeout <= 8)
        require(len(self.client) >= 32 and len(self.secret) >= 32)
        require(self.secret != self.client and Path(self.root).is_absolute())
        private(Path(self.state).parent)

    def digest(self, *parts: object) -> str:
        data = json.dumps(
            ["ts-multica/v1", self.workspace, self.agent, self.task, *parts],
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        return hmac.digest(self.secret.encode(), data, hashlib.sha256).hex()

    def key(self, step: str) -> str:
        # A mutated case is a conflict on the very same logical step.
        return self.digest("extract_order", step)

    def seal(self) -> str:
        return self.digest(
            "grant",
            self.steps,
            self.cap,
            self.expires,
            self.port,
            self.root,
            self.state,
            self.client,
            self.timeout,
        )

    def create(self) -> None:
        """Trusted issuer only. An absent ledger must never reset a live grant."""
        self.check()
        os.close(os.open(self.state, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with contextlib.closing(sqlite3.connect(self.state)) as db, db:
            db.executescript("""
                CREATE TABLE grants(seal TEXT PRIMARY KEY);
                CREATE TABLE claims(step TEXT PRIMARY KEY, fixture TEXT NOT NULL, rid TEXT UNIQUE);
                CREATE TABLE observed(action TEXT PRIMARY KEY);
            """)
            db.execute("INSERT INTO grants VALUES (?)", (self.seal(),))

    @contextlib.contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with (
            contextlib.closing(
                sqlite3.connect(
                    Path(self.state).as_uri() + "?mode=rw", uri=True, timeout=0.25
                )
            ) as db,
            db,
        ):
            db.execute("BEGIN IMMEDIATE")
            self.check()
            require(
                db.execute("SELECT seal FROM grants").fetchall() == [(self.seal(),)],
                "scope_mismatch",
            )
            yield db

    def claim(self, step: str, case: str) -> str | None:
        with self.transaction() as db:
            require(step in self.steps, "unknown_step")
            require(self.steps[step] == case, "conflict")
            existing = db.execute(
                "SELECT fixture,rid FROM claims WHERE step=?", (step,)
            ).fetchone()
            if existing:
                require(existing[0] == case, "conflict")
                return str(existing[1]) if existing[1] else None
            count = db.execute("SELECT COUNT(*) FROM claims").fetchone()
            require(count and (count[0] + 1) * PRICE <= self.cap, "budget")
            db.execute("INSERT INTO claims(step,fixture) VALUES (?,?)", (step, case))
        return None

    def original(self, step: str) -> str | None:
        with self.transaction() as db:
            require(step in self.steps, "unknown_step")
            row = db.execute("SELECT rid FROM claims WHERE step=?", (step,)).fetchone()
            return str(row[0]) if row and row[0] else None

    def bind(self, step: str, rid: str) -> None:
        require(re.fullmatch(RID, rid))
        with self.transaction() as db:
            updated = db.execute(
                "UPDATE claims SET rid=? WHERE step=? AND (rid IS NULL OR rid=?)",
                (rid, step, rid),
            )
            require(updated.rowcount == 1, "conflict")

    def authorize(self, rid: str) -> None:
        with self.transaction() as db:
            require(
                db.execute("SELECT 1 FROM claims WHERE rid=?", (rid,)).fetchone(),
                "unknown_request",
            )

    def observed(self, action: str) -> None:
        require(action in ("extract", "receipt", *STUDIES))
        with self.transaction() as db:
            db.execute("INSERT OR IGNORE INTO observed VALUES (?)", (action,))

    def envelope(self) -> bytes:
        return json.dumps(asdict(self)).encode()

    @classmethod
    def receive(cls, endpoint: Path) -> "Scope":
        private(endpoint.parent)
        require(endpoint.is_socket() and not endpoint.is_symlink())
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(2)
            conn.connect(str(endpoint))
            with conn.makefile("rb") as stream:
                raw = stream.read(8193)
                require(len(raw) <= 8192)
                scope = cls(**json.loads(raw))
        require(Path(scope.state).parent == endpoint.parent)
        with scope.transaction():
            return scope
