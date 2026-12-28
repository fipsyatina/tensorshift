"""One trusted workspace. Only opaque digests of inputs reach PostgreSQL."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from psycopg.conninfo import conninfo_to_dict

from tensorshift.routing.adaptive import Snapshot
from tensorshift.storage import Ledger


@dataclass(frozen=True)
class Workspace:
    dsn: str = field(repr=False)
    secret: bytes = field(repr=False)
    client: str = field(repr=False)
    verifier: str = field(repr=False)
    daily_cap: int
    port: int = 8787
    baseline: str = "mock-b"
    policy: str = "fixed"
    fallback: bool = True
    default_tokens: int = 128
    cap_nusd: int = 20_000_000
    shadow: Snapshot | None = None

    @classmethod
    def load(cls) -> "Workspace":
        shadow = None
        if path := os.getenv("TS_SHADOW_SNAPSHOT"):
            from tensorshift.routing.adaptive import read_snapshot

            shadow = read_snapshot(Path(path))
        config = cls(
            os.environ["TS_DATABASE_URL"],
            os.environ["TS_HMAC_SECRET"].encode(),
            os.environ["TS_CLIENT_TOKEN"],
            os.environ["TS_VERIFIER_TOKEN"],
            int(os.environ["TS_DAILY_CAP_NUSD"]),
            int(os.getenv("TS_PORT", "8787")),
            shadow=shadow,
        )
        params = conninfo_to_dict(config.dsn)
        host = str(params.get("host", ""))
        if (
            (host not in {"127.0.0.1", "::1"} and not host.startswith("/"))
            or any(k in params for k in ("service", "hostaddr"))
            or "," in host
            or os.getenv("PGHOSTADDR")
            or os.getenv("PGSERVICE")
        ):
            raise ValueError("A local PostgreSQL connection is required")
        if (
            min(len(config.secret), len(config.client), len(config.verifier)) < 16
            or len({config.secret, config.client.encode(), config.verifier.encode()})
            != 3
            or not 1 <= config.port <= 65535
            or not 0 <= config.daily_cap < 2**63
        ):
            raise ValueError("Invalid local credentials or limits")
        return config

    def ledger(self) -> Ledger:
        return Ledger(self.dsn, self.secret, self.daily_cap)


def normalized(body: dict[str, Any], task: str, privacy: str | None) -> dict[str, Any]:
    payload = {**body, "task": task, "privacy": privacy}
    if "max_tokens" in payload:
        payload["max_completion_tokens"] = payload.pop("max_tokens")
    payload.pop("stream", None)
    return payload
