"""Export the generated public schema with an inert local connection."""

import json
from pathlib import Path

from tensorshift.api import create_app
from tensorshift.services.workspace import Workspace

app = create_app(Workspace("", b"schema", "", "", 0))
try:
    Path("schemas/openapi.json").write_text(
        json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    )
finally:
    app.state.ledger.close()
