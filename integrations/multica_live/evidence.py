"""Reconcile trusted observations in memory. A fixture cannot claim a live result."""

import hashlib
import json
import re
from dataclasses import dataclass
from uuid import UUID

from .common import (
    CODEX,
    MODEL,
    R06,
    REVISION,
    ROOT,
    TOOLS,
    Row,
    check,
    decode,
    digest,
    same,
)

PRICE = 10_000_000
CASE = "c28458"
STEP = "order-01"
TASK_DIGEST = "c091d3c1c71446cebaefe9e577869aaa0e212ac6c87c21008aaa885796cfd27e"
INPUT_DIGEST = "f506b96ad84c152653a46a3a82c692944f1bafd3bbdd4ea4b93a278b8f9bf774"
PINS = {
    "allocation": "91ecedb73c7968678ec0024952bd9123115f839cb1254c16bc9b3c02900c6ee8",
    "spikes": "c95172d6994eae528816fddffb5281a156c5ec2179a5e37d3b24f40f39536165",
}
LEDGER = dict(
    orders=1,
    attempts=1,
    paid_receipts=1,
    passed=0,
    failed=0,
    unverified=1,
    simulated_nusd=PRICE,
    known_nusd=PRICE,
    held_nusd=0,
)


def task() -> str:
    path = R06 / "TASK.md"
    check(digest(path) == TASK_DIGEST)
    return path.read_text()


def expected() -> Row:
    # Recompute the single ITEM amount. No printed total or stored answer.
    path = ROOT / "datasets/orders-v1/inputs.jsonl"
    check(digest(path) == INPUT_DIGEST)
    (item,) = [
        r for r in map(decode, path.read_bytes().splitlines()) if r["case_id"] == CASE
    ]
    check(item["split"] == "calibration" and item["stratum"] == "single")
    title, line, _ = item["text"].splitlines()
    tag, units, _, currency, price = line.split()
    check(tag == "ITEM" and re.fullmatch(r"[0-9]+\.[0-9]{2}", price))
    return dict(
        order_id=title.split()[1],
        currency=currency,
        total_cents=int(units) * int(price.replace(".", "")),
    )


def studies() -> dict[str, Row]:
    exports = {}
    for name, pin in PINS.items():
        path = ROOT / "reports/r05" / name
        manifest = path / "manifest.json"
        check(digest(manifest) == pin)
        summary = path / "summary.json"
        check(
            digest(summary) == decode(manifest.read_bytes())["hashes"]["summary.json"]
        )
        data = json.loads(summary.read_bytes())
        if name == "spikes":
            check(data["classes"]["surprise"]["paired"]["decision"] == "INCONCLUSIVE")
        row = decode((path / "export.json").read_bytes())
        same(row, {**data["export"], "study": name, "manifest_sha256": pin})
        check(row["decision"] == "NOT_SUPPORTED")
        exports[name] = row
    return exports


def uuid(value: str) -> str:
    check(type(value) is str and str(UUID(value)) == value and UUID(value).int > 0)
    return value


@dataclass(frozen=True, repr=False)
class Binding:
    """Only supplied by a trusted hold, never accepted from the evidence."""

    workspace: str
    agent: str
    task: str
    daemon: str

    def ids(self) -> Row:
        row = dict(
            workspace=self.workspace,
            agent=self.agent,
            task=self.task,
            daemon=self.daemon,
        )
        check(len({uuid(v) for v in row.values()}) == 4)
        return row


def handle(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def reconcile(binding: Binding, data: Row, smoke: Row, *, fixture: bool) -> Row:
    """Compare a separate completion and delivery with the pre-teardown ledger.

    All inputs are process-local. Only the authenticated operator path can supply
    live records. This is a consistency check, not an attestation mechanism.
    """
    check(type(fixture) is bool)
    check(
        set(data)
        == {
            "origin",
            "claim",
            "launch",
            "model",
            "mcp",
            "gateway",
            "postgres",
            "terminal",
            "delivery",
            "cleanup",
        }
    )
    ids = binding.ids()
    same(smoke, dict(smoke="tool calls observed", ledger=LEDGER))
    same(data["origin"], "fixture" if fixture else "supervisor")
    same(
        data["claim"], dict(**ids, count=1, task_sha256=TASK_DIGEST, revision=REVISION)
    )
    same(
        data["launch"],
        dict(
            **ids,
            managed=True,
            fresh=True,
            config_match=True,
            transport="stdio",
            tools=TOOLS,
            codex=CODEX,
            grant_expired=False,
            early_shutdown=False,
        ),
    )
    model = data["model"]
    check(set(model) == {"binding", "turns", "route", "calls"})
    same(model["binding"], ids)
    check(type(model["turns"]) is int and 1 <= model["turns"] <= 16)
    same(
        model["route"],
        dict(weights=MODEL, local=True, external_sends=0, fallback=False),
    )
    check(len(model["calls"]) == 4)
    seen = set()
    calls = []
    for event in model["calls"]:
        cid = event["call_id"]
        check(
            type(cid) is str
            and re.fullmatch("[a-zA-Z0-9_-]{1,128}", cid)
            and cid not in seen
        )
        seen.add(cid)
        calls.append(cid)
    gateway = data["gateway"]
    request = gateway["request_id"]
    attempt = gateway["attempt_id"]
    check(
        request == "req_" + uuid(request[4:]) and attempt == "att_" + uuid(attempt[4:])
    )
    same(
        gateway,
        dict(
            **ids,
            request_id=request,
            attempt_id=attempt,
            backend="mock-b",
            external=False,
            privacy="local_only",
            strategy="fixed",
            calls=1,
        ),
    )
    same(
        data["postgres"],
        dict(
            **ids,
            request_id=request,
            attempt_id=attempt,
            backend="mock-b",
            delivery=True,
            settlement="confirmed",
            before_teardown=True,
            **LEDGER,
        ),
    )
    order = expected()
    receipt = dict(
        request_id=request,
        status="succeeded",
        attempts=1,
        settlements=1,
        settlement="confirmed",
        simulated_nusd=PRICE,
        held_nusd=0,
        verification="unverified",
    )
    results = studies()
    names = [event["arguments"]["study"] for event in model["calls"][2:]]
    check(set(names) == set(results))
    arguments = [
        dict(case_id=CASE, step_id=STEP),
        dict(request_id=request),
        *[dict(study=n) for n in names],
    ]
    names_and_args = zip(calls, (*TOOLS, TOOLS[-1]), arguments, strict=True)
    expected_calls = [
        dict(call_id=cid, tool=tool, arguments=args)
        for cid, tool, args in names_and_args
    ]
    same(model["calls"], expected_calls)
    returned = [
        dict(**receipt, order=order, http_status=200, delivery="first"),
        receipt,
        *[results[n] for n in names],
    ]
    same(
        data["mcp"],
        dict(
            binding=ids,
            events=[
                dict(**call, result=result, isError=False)
                for call, result in zip(expected_calls, returned, strict=True)
            ],
        ),
    )
    answer = dict(
        order=order,
        attempts=1,
        charge=PRICE,
        unit="simulated nUSD",
        verification="unverified",
        decisions={k: v["decision"] for k, v in results.items()},
    )
    same(
        data["terminal"],
        dict(**ids, status="completed", unambiguous=True, answer=answer),
    )
    same(
        data["delivery"],
        dict(**ids, status="delivered", unambiguous=True, answer=answer),
    )
    same(
        data["cleanup"],
        dict(
            processes_stopped=True,
            listener_closed=True,
            sockets_removed=True,
            cluster_stopped=True,
            marker_preserved=True,
        ),
    )
    return dict(
        layer="fixture_only" if fixture else "consistent",
        task_handle=handle(binding.task),
        request_handle=handle(request),
        attempt_handle=handle(attempt),
        matching_fields={k: True for k in answer},
        model_turns=model["turns"],
        tool_calls=len(calls),
        model_sha256=MODEL,
        ledger=LEDGER,
        delivery_matched=True,
        cleanup_verified=True,
    )
