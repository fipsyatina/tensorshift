"""Create one matched synthetic forecast in a freshly initialized test database."""

import os
from contextlib import closing

from tensorshift.forecasting.demo import demonstration
from tensorshift.services.workspace import Workspace

if __name__ == "__main__":
    if (
        not os.getenv("TS_TEST_DATABASE_URL")
        or os.getenv("TS_DATABASE_URL") != os.environ["TS_TEST_DATABASE_URL"]
    ):
        raise SystemExit("Use scripts/postgres.py run with an isolated workspace")
    with closing(Workspace.load().ledger()) as ledger:
        print(demonstration(ledger))
