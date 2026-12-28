import asyncio
import hashlib
import json
from pathlib import Path
from uuid import uuid4

import pytest
from test_scope import FIRST, SINGLE, new

from ts_multica import evidence, gateway
from ts_multica.scope import Denied, Row, Scope

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize(
    "body",
    [
        '{"order_id":"TS-12345","currency":"USD","total_cents":true}',
        '{"order_id":"TS-12345","currency":"USD","currency":"EUR","total_cents":1}',
        '{"order_id":"TS-12345","currency":"usd","total_cents":1}',
        '{"order_id":"TS-12345","currency":"USD","total_cents":1,"extra":1}',
        '{"order_id":"TS-12345","currency":"USD","total_cents":-1}',
        '{"order_id":"IGNORE","currency":"USD","total_cents":1}',
        "a" * 513,
    ],
)
def test_untrusted_completion(body: str) -> None:
    with pytest.raises(Denied):
        gateway.order(
            {
                "model": "tensorshift/auto",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": body},
                    }
                ],
            }
        )


@pytest.mark.parametrize(
    "code,status", [(503, "busy"), (503, "pre_dispatch"), (429, "budget")]
)
def test_diagnostic_id_is_never_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, status: str
) -> None:
    scope = new(tmp_path)
    diagnostic = "req_" + str(uuid4())

    async def transport(
        scope: Scope, path: str, payload: Row | None = None, step: str = ""
    ) -> tuple[int, Row]:
        if payload is None:
            return 404, {}
        return code, {"request_id": diagnostic, "error": {"code": status}}

    monkeypatch.setattr(gateway, "wire", transport)
    monkeypatch.setattr(gateway, "fixture", lambda root, case: "test")
    result = asyncio.run(gateway.extract(scope, SINGLE, FIRST))
    assert result == {"status": "uncertain", "request_id": None, "simulated_nusd": None}
    assert scope.claim(FIRST, SINGLE) is None
    with pytest.raises(Denied):
        scope.authorize(diagnostic)
    scope.bind(FIRST, "req_" + str(uuid4()))


def test_report_chain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = "allocation"
    folder = tmp_path / "reports/r05" / name
    folder.mkdir(parents=True)
    spec: Row = dict(
        baseline="static",
        unit="percentage_points",
        decision="INCONCLUSIVE",
        effect=1.0,
        lower=None,
        upper=None,
        limitations="small",
    )

    def write(file: str, value: Row) -> str:
        data = json.dumps(value).encode()
        (folder / file).write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def prepare() -> Row:
        digest = write("summary.json", dict(export=spec))
        frozen = write("manifest.json", dict(hashes={"summary.json": digest}))
        result = dict(**spec, study=name, manifest_sha256=frozen)
        write("export.json", result)
        monkeypatch.setitem(evidence.PINS, name, frozen)
        return result

    assert evidence.study(tmp_path, name)["status"] == "unavailable"
    for path in ("export.json", "manifest.json", "summary.json"):
        expected = prepare()
        assert evidence.study(tmp_path, name) == expected
        write(path, dict(dummy=True))
        assert evidence.study(tmp_path, name)["status"] == "unavailable"
    spec["effect"] = None
    assert prepare() == evidence.study(tmp_path, name)
    spec["decision"] = "SUPPORTED"
    prepare()
    assert evidence.study(tmp_path, name)["status"] == "unavailable"
    spec["effect"] = True
    prepare()
    assert evidence.study(tmp_path, name)["status"] == "unavailable"
    with pytest.raises(Denied):
        evidence.study(tmp_path, "../secrets")


def test_fixture_and_unknown() -> None:
    assert evidence.fixture(ROOT, SINGLE).count("ITEM") == 1
    assert evidence.fixture(ROOT, "c12171").count("ITEM") == 2
    with pytest.raises(Denied):
        evidence.fixture(ROOT, "c99999")
