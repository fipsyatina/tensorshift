import os
import secrets
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest

from ts_multica.scope import CASES, PRICE, Denied, Scope

SINGLE, MULTI = CASES
FIRST = "order-01"
SECOND = "order-02"


def new(folder: Path) -> Scope:
    folder.chmod(0o700)
    scope = Scope(
        str(uuid4()),
        str(uuid4()),
        str(uuid4()),
        {FIRST: SINGLE, SECOND: MULTI},
        PRICE,
        int(time.time()) + 60,
        8000,
        str(folder),
        str(folder / "state"),
        secrets.token_hex(32),
        secrets.token_hex(32),
    )
    scope.create()
    return scope


def test_sealed_grant(tmp_path: Path) -> None:
    scope = new(tmp_path)
    scope.claim(FIRST, SINGLE)
    rid = "req_" + str(uuid4())
    scope.bind(FIRST, rid)
    assert scope.claim(FIRST, SINGLE) == rid
    assert scope.key(FIRST) != scope.key(SECOND)
    with pytest.raises(Denied, match="conflict"):
        scope.bind(FIRST, "req_" + str(uuid4()))
    with pytest.raises(Denied, match="conflict"):
        scope.claim(FIRST, MULTI)
    with pytest.raises(Denied, match="unknown_step"):
        scope.claim("order-99", SINGLE)
    with pytest.raises(Denied, match="budget"):
        scope.claim(SECOND, MULTI)
    for mutation in (
        replace(scope, task=str(uuid4())),
        replace(scope, agent=str(uuid4())),
        replace(scope, workspace=str(uuid4())),
        replace(scope, cap=PRICE * 2),
        replace(scope, secret=secrets.token_hex(32)),
        replace(scope, steps={FIRST: MULTI}),
    ):
        with pytest.raises(Denied, match="scope_mismatch"):
            mutation.authorize(rid)
    raw = Path(scope.state).read_bytes()
    if any(
        v.encode() in raw
        for v in (
            scope.client,
            scope.secret,
            scope.key(FIRST),
            scope.workspace,
            scope.task,
        )
    ):
        pytest.fail("Sensitive metadata persisted", pytrace=False)
    with pytest.raises(FileExistsError):
        scope.create()


def test_expired_and_missing(tmp_path: Path) -> None:
    scope = new(tmp_path)
    with pytest.raises(Denied, match="expired"):
        replace(scope, expires=0).claim(FIRST, SINGLE)
    os.unlink(scope.state)
    with pytest.raises(sqlite3.OperationalError):
        scope.claim(FIRST, SINGLE)


def test_atomic_last_step(tmp_path: Path) -> None:
    scope = new(tmp_path)

    def contender(step: str) -> str:
        try:
            scope.claim(step, scope.steps[step])
            return step
        except Denied as exc:
            return str(exc)

    with ThreadPoolExecutor(8) as pool:
        results = set(pool.map(contender, [FIRST, SECOND] * 10))
    assert results in ({"budget", FIRST}, {"budget", SECOND})


def test_launch_fails_closed() -> None:
    exe = Path(sys.executable).parent / "tensorshift-mcp"
    for args, env in [
        ([], {}),
        (["--scope", "/tmp/invalid"], {"MULTICA_TOKEN": "must-not-leak"}),
    ]:
        result = subprocess.run([exe, *args], env=env, capture_output=True, timeout=4)
        assert result.returncode == 1 and not result.stdout
        assert result.stderr == b"Scoped launch required\n"
