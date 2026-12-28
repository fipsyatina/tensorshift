"""Labeled in-memory negatives only. No supervisor, task, grant, model or API."""

import io
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest

from integrations.multica_live import operator as op
from integrations.multica_live.common import (
    CODEX,
    MODEL,
    REVISION,
    ROOT,
    TOOLS,
    Row,
    decode,
)
from integrations.multica_live.evidence import (
    LEDGER,
    TASK_DIGEST,
    Binding,
    expected,
    reconcile,
    studies,
    task,
)

BIND = Binding(*(str(uuid4()) for _ in range(4)))
RID = "req_" + str(uuid4())
AID = "att_" + str(uuid4())


def fixture() -> tuple[Row, Row]:
    ids = BIND.ids()
    calls = [
        dict(call_id=f"call-{i}", tool=name, arguments=args)
        for i, (name, args) in enumerate(
            zip(
                (*TOOLS, TOOLS[-1]),
                [
                    dict(case_id="c28458", step_id="order-01"),
                    dict(request_id=RID),
                    dict(study="spikes"),
                    dict(study="allocation"),
                ],
                strict=True,
            )
        )
    ]
    receipt = dict(
        request_id=RID,
        status="succeeded",
        attempts=1,
        settlements=1,
        settlement="confirmed",
        simulated_nusd=10_000_000,
        held_nusd=0,
        verification="unverified",
    )
    results = studies()
    replies = [
        dict(**receipt, order=expected(), http_status=200, delivery="first"),
        receipt,
        results["spikes"],
        results["allocation"],
    ]
    answer = dict(
        order=expected(),
        attempts=1,
        charge=10_000_000,
        unit="simulated nUSD",
        verification="unverified",
        decisions=dict(allocation="NOT_SUPPORTED", spikes="NOT_SUPPORTED"),
    )
    data = dict(
        origin="fixture",
        claim=dict(**ids, count=1, task_sha256=TASK_DIGEST, revision=REVISION),
        launch=dict(
            **ids,
            managed=True,
            fresh=True,
            config_match=True,
            transport="stdio",
            tools=list(TOOLS),
            codex=CODEX,
            grant_expired=False,
            early_shutdown=False,
        ),
        model=dict(
            binding=ids,
            turns=1,
            route=dict(weights=MODEL, local=True, external_sends=0, fallback=False),
            calls=calls,
        ),
        mcp=dict(
            binding=ids,
            events=[
                dict(**call, result=reply, isError=False)
                for call, reply in zip(calls, replies, strict=True)
            ],
        ),
        gateway=dict(
            **ids,
            request_id=RID,
            attempt_id=AID,
            backend="mock-b",
            external=False,
            privacy="local_only",
            strategy="fixed",
            calls=1,
        ),
        postgres=dict(
            **ids,
            request_id=RID,
            attempt_id=AID,
            backend="mock-b",
            delivery=True,
            settlement="confirmed",
            before_teardown=True,
            **LEDGER,
        ),
        terminal=dict(**ids, status="completed", unambiguous=True, answer=answer),
        delivery=dict(**ids, status="delivered", unambiguous=True, answer=answer),
        cleanup=dict(
            processes_stopped=True,
            listener_closed=True,
            sockets_removed=True,
            cluster_stopped=True,
            marker_preserved=True,
        ),
    )
    return decode(json.dumps(data).encode()), dict(
        smoke="tool calls observed", ledger=LEDGER.copy()
    )


def test_complete_fixture_is_never_live() -> None:
    data, smoke = fixture()
    out = reconcile(BIND, data, smoke, fixture=True)
    assert out["layer"] == "fixture_only"
    assert all(
        v not in json.dumps(out) for v in [RID, AID, BIND.task, expected()["order_id"]]
    )
    with pytest.raises(ValueError):
        reconcile(BIND, data, smoke, fixture=False)
    data["origin"] = "supervisor"
    assert reconcile(BIND, data, smoke, fixture=False)["layer"] == "consistent"


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        ("model.turns", 0),
        ("model.turns", True),
        ("model.calls", []),
        ("model.fallback", True),
        ("model.calls.2.call_id", "call-0"),
        ("model.route.external_sends", 1),
        ("model.route.fallback", True),
        ("model.route.local", False),
        ("model.binding.agent", str(uuid4())),
        ("model.route.weights", "other"),
        ("claim.count", 2),
        ("claim.count", True),
        ("claim.task_sha256", "other"),
        ("claim.task", str(uuid4())),
        ("launch.daemon", str(uuid4())),
        ("launch.managed", False),
        ("launch.grant_expired", True),
        ("launch.early_shutdown", True),
        ("launch.config_match", False),
        ("launch.fresh", False),
        ("mcp.events.0.arguments.case_id", "c12171"),
        ("mcp.events.0.arguments.step_id", "order-02"),
        ("mcp.events.0.result.delivery", "metadata"),
        ("mcp.events.0.result.order.total_cents", 0),
        ("mcp.events.1.tool", TOOLS[0]),
        ("mcp.events.1.arguments.request_id", "req_" + str(uuid4())),
        ("mcp.events.1.result.status", "active"),
        ("mcp.events.1.result.settlements", 0),
        ("mcp.events.1.result.verification", "pass"),
        ("mcp.events.1.result.simulated_nusd", 1),
        ("mcp.events.2.result.manifest_sha256", "drift"),
        ("mcp.events.3.result.decision", "SUPPORTED"),
        ("postgres.attempt_id", "att_" + str(uuid4())),
        ("postgres.paid_receipts", 2),
        ("postgres.before_teardown", False),
        ("postgres.held_nusd", 10_000_000),
        ("postgres.known_nusd", None),
        ("gateway.backend", "mock-a"),
        ("terminal.answer.attempts", True),
        ("terminal.answer.charge", 10_000_000.0),
        ("terminal.answer.unit", "USD"),
        ("terminal.answer.verification", "pass"),
        ("terminal.answer.decisions.spikes", "INCONCLUSIVE"),
        ("terminal.answer.order.currency", "BAD"),
        ("terminal.unambiguous", False),
        ("delivery.status", "pending"),
        ("delivery.answer", None),
        ("cleanup.marker_preserved", False),
        ("cleanup.cluster_stopped", False),
        ("unexpected", True),
    ],
)
def test_bad_observation(path: str, replacement: object) -> None:
    data, smoke = fixture()
    node = data
    *parents, key = path.split(".")
    for parent in parents:
        node = node[int(parent)] if isinstance(node, list) else node[parent]
    node[key] = replacement
    with pytest.raises(ValueError):
        reconcile(BIND, data, smoke, fixture=True)


def test_partial_or_out_of_order_and_harness_only() -> None:
    for stage in (
        "model",
        "terminal",
        "delivery",
        "claim",
        "postgres",
        "cleanup",
        "mcp",
    ):
        data, smoke = fixture()
        del data[stage]
        with pytest.raises(ValueError):
            reconcile(BIND, data, smoke, fixture=True)
    for count in (1, 2, 3, 4):
        data, smoke = fixture()
        data["mcp"]["events"] = list(reversed(data["mcp"]["events"][:count]))
        with pytest.raises(ValueError):
            reconcile(BIND, data, smoke, fixture=True)
    for raw in (
        {},
        {"smoke": "closed"},
        {"smoke": "tool calls observed"},
        {"smoke": "tool calls observed", "ledger": LEDGER | dict(paid_receipts=2)},
    ):
        with pytest.raises(ValueError):
            reconcile(BIND, fixture()[0], raw, fixture=True)


@pytest.mark.parametrize("raw", [b'{"status":1,"status":2}', b"[]", b" " * 65537])
def test_reject_ambiguous_frames(raw: bytes) -> None:
    with pytest.raises(ValueError):
        decode(raw)


def test_registry_outside_tree_and_exact_mode(tmp_path: Path) -> None:
    private = tmp_path / "registry"
    private.mkdir(mode=0o700)
    assert op.check_registry(private.resolve()) == private.resolve()
    link = tmp_path / "alias"
    link.symlink_to(private)
    with pytest.raises(ValueError):
        op.check_registry(link)
    private.chmod(0o750)
    with pytest.raises(ValueError):
        op.check_registry(private.resolve())
    with pytest.raises(ValueError):
        op.check_registry(ROOT)
    with pytest.raises(ValueError):
        op.Controller(private.resolve())


def test_cli_has_no_task_authority(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(op, "inspect", lambda: dict(grant_issued=False))
    monkeypatch.setenv("MULTICA_TASK_ID", BIND.task)
    for smoke in (False, True):
        state, code = op.operate(None, smoke)
        assert (
            code == 1
            and state["status"] == "BLOCKED"
            and state["grant_issued"] is False
        )
        assert BIND.task not in json.dumps(state)


def test_controller_refuses_missing_checks_and_bad_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    private = tmp_path.resolve()
    private.chmod(0o700)
    controller = Mock()
    monkeypatch.setattr(op, "Controller", lambda path: controller)
    monkeypatch.setattr(op, "inspect", lambda: dict(named_runtime_inputs_ready=True))
    mock_popen = Mock(side_effect=AssertionError("Unexpected launch"))
    monkeypatch.setattr(subprocess, "Popen", mock_popen)
    for gate in op.GATES:
        controller.request.return_value = dict(
            gates=op.REQUIRED | {gate: False}, registry=str(private)
        )
        with pytest.raises(ValueError):
            op.operate(private, True)
    controller.request.return_value = dict(gates=op.REQUIRED, registry=str(private))
    monkeypatch.setattr(op, "probe", lambda: dict(completed=False))
    assert op.operate(private, False)[1] == 0
    with pytest.raises(ValueError):
        op.operate(private, True)
    controller.request.assert_called_with("stop_and_reconcile")
    mock_popen.assert_not_called()


def test_simulated_controller_waits_after_exit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # No subprocess or sockets. A complete fixture is intentionally rejected at
    # the live boundary even after a successful simulated handshake and exit.
    registry = tmp_path.resolve()
    registry.chmod(0o700)
    data, smoke = fixture()
    settings: Row = {"mcpServers": {"tensorshift_r06": {}}}
    ids = BIND.ids()
    calls = []
    stopped = False

    def request(action: str, **kwargs: object) -> Row:
        nonlocal stopped
        calls.append(action)
        if action == "inspect":
            return dict(gates=op.REQUIRED, registry=str(registry))
        if action == "hold":
            return dict(
                binding=ids,
                claimed=0,
                normal_task=True,
                paused=True,
                task_sha256=TASK_DIGEST,
            )
        if action == "configure":
            return dict(binding=ids, claimed=0, paused=True, managed=settings)
        if action == "release":
            assert kwargs == dict(binding=ids, text=task())
            stopped = True
            return dict(binding=ids, released=True)
        if action == "complete":
            assert stopped
            return data
        assert action == "stop_and_reconcile"
        return {}

    def launch(*args: object, **kwargs: object) -> Mock:
        op.marker(registry, BIND).mkdir(mode=0o700)
        proc = Mock(returncode=0)
        proc.stdout = io.BytesIO(
            json.dumps(settings).encode()
            + b"\nTeardown with ./integrations/multica/run teardown tsr06-abcdef12\n"
            + task().encode()
            + b"\n"
        )
        proc.poll.side_effect = lambda: 0 if stopped else None
        proc.communicate.return_value = (json.dumps(smoke).encode(), None)
        return proc

    monkeypatch.setattr(op, "Controller", lambda path: Mock(request=request))
    monkeypatch.setattr(op, "inspect", lambda: dict(named_runtime_inputs_ready=True))
    monkeypatch.setattr(op, "probe", lambda: dict(completed=True))
    monkeypatch.setattr(op, "line", lambda stream: stream.readline())
    monkeypatch.setattr(op, "check_settings", lambda config, handle: None)
    monkeypatch.setattr(subprocess, "Popen", launch)
    with pytest.raises(ValueError):
        op.operate(registry, True)
    assert calls == [
        "inspect",
        "inspect",
        "hold",
        "configure",
        "release",
        "complete",
        "stop_and_reconcile",
    ]
    assert op.marker(registry, BIND).is_dir()
    with pytest.raises(ValueError):
        op.operate(registry, True)
    assert calls[-2:] == ["hold", "stop_and_reconcile"]


def test_reject_malicious_settings() -> None:
    with pytest.raises(ValueError):
        op.check_settings(
            {"mcpServers": {"other": {"command": "/bin/sh"}}}, "tsr06-abcdef12"
        )
    with pytest.raises(ValueError):
        op.check_settings({}, "../../other")
