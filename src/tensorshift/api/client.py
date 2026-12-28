import json
import os
import re

import httpx
import uvicorn

from tensorshift.api import create_app
from tensorshift.services.workspace import Workspace


def serve() -> None:
    config = Workspace.load()
    uvicorn.run(
        create_app(config),
        host="127.0.0.1",
        port=config.port,
        access_log=False,
        proxy_headers=False,
        log_level="critical",
    )


def explain(identity: str) -> None:
    if not re.fullmatch(r"req_[0-9a-f-]{36}", identity):
        raise ValueError
    port = int(os.getenv("TS_PORT", "8787"))
    headers = {"Authorization": "Bearer " + os.environ["TS_CLIENT_TOKEN"]}
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=5) as client:
        response = client.get(
            f"http://127.0.0.1:{port}/v1/requests/{identity}", headers=headers
        )
        response.raise_for_status()
        print(json.dumps(response.json(), indent=2))
