"""A fresh disposable database, one allowance, two clients."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg

from tensorshift.storage import Ledger, LedgerError

dsn = os.environ["TS_TEST_DATABASE_URL"]
clients = [
    Ledger(dsn, os.environ["TS_HMAC_SECRET"].encode(), 10_000_000) for _ in range(2)
]
requests = [client.claim(str(uuid4()), {}).request_id for client in clients]
barrier = Barrier(2)


def spend(i):
    client = clients[i]
    rid = requests[i]
    barrier.wait(timeout=4)
    try:
        aid = client.reserve(rid, "mock-b", "mock-b-v1", 10_000_000)
    except LedgerError as exc:
        client.finish(rid, exc.code)
        return exc.code
    assert client.dispatch(rid, aid)
    results = [
        client.settle(
            rid,
            aid,
            10_000_000,
            reason="succeeded",
            elapsed_ms=50,
            schema_ok=True,
            delivered=True,
        )
        for _ in range(2)
    ]
    assert results == [True, False]
    return "settled"


with ThreadPoolExecutor(max_workers=2) as pool:
    results = sorted(pool.map(spend, range(2)))
assert results == ["budget", "settled"]
with psycopg.connect(dsn) as conn:
    amounts = conn.execute(
        "SELECT spent_nusd,held_nusd,(SELECT count(*) FROM settlements) FROM budgets"
    ).fetchone()
    assert amounts == (10_000_000, 0, 1)
for client in clients:
    client.close()
print(
    "One reservation, one denial, duplicate ignored. Spent 10000000 nUSD, held 0, receipts 1."
)
