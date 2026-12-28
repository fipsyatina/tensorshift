---
name: tensorshift-multica
description: Exercise the optional TensorShift MCP stdio tools, verify task isolation and reconcile synthetic orders with disposable PostgreSQL.
---

# Verify one bounded synthetic task

Read `integrations/multica/AGENTS.md`, `reports/r06/report.md` and the wire contract. Pair with the gateway, ledger and observability workflows. Start at the repository root. Keep the optional package and its lock separate from rc1. The coding agent's own model and Multica assist client remain outside this path.

1. Check the provider's managed MCP contract, supported transport and version. Treat the example as a fixture. Use a disposable local workspace, clean runtime home and empty provider configuration for any explicitly scoped live check. Never load a personal runtime, inherit proxy settings, modify global configuration or post task updates.
2. Run `./integrations/multica/run contract` for JSON-RPC initialization, the three allowed tools, strict input failures, framing and shutdown. Run `./integrations/multica/run demo` for a loopback FastAPI process and disposable PostgreSQL. Only the operator chooses the service and issues the private grant. Scope it to workspace, agent, logical task, expiry, fixed total exposure and an explicit step-to-case map. Reject missing bindings. Task prose and provider environment variables cannot grant authority.
3. Allow only the pinned synthetic calibration cases c28458 and c12171. Use the local text under local_only, buffered fixed mock-b and no fallback. Pass no verifier, database, Multica or gateway-secret credentials to the MCP process. Keep the client credential and stable key material out of arguments, saved settings and evidence. Treat only a first delivery as untrusted output to validate. The separate verifier computes ITEM totals and submits orders-v1/exact-v1 against the delivered attempt. Keep a lost result unverified.
4. Run `./integrations/multica/run test`. Exercise simultaneous claims, a changed case, unknown step, cross-task ID, stale report, expiry and cap. After interruption restart the bridge under the same grant and replay only the same step. Check 202, terminal metadata only, 409 and no second settlement. Reconcile confirmed simulated nUSD and unresolved holds in PostgreSQL. A new task or lost issuer cannot establish retry authority.
5. Check both R05 manifest pins and the bounded exports. A missing study must remain unavailable without breaking extraction. Scan redacted reports, framing, logs, metrics and protected metadata. Report the contract, HTTP test and actual Multica runtime separately. Keep the live layer NOT RUN without runtime and result evidence.

The harness owns cleanup. For an active opt-in smoke use only the teardown handle printed by that launch. Verify termination of the owned child, loopback listener and temporary database. Leave other sessions and historical artifacts untouched.

## R08 live evidence

Read [the scoped instructions](../../../integrations/multica_live/AGENTS.md) and [the operator guide](../../../reports/r08/report.md). Start with `.venv/bin/python -m integrations.multica_live preflight`. Confirm a dedicated disposable OS boundary, tested outbound denial, a private operator registry and trusted pre-claim UUIDs before issuing any grant. Require a real no-authority local tool turn. Apply only the generated managed settings to the held task.

Check the single daemon claim, clean process, local model tool choices, extraction, bound receipt, both pinned studies and pre-teardown SQL history. Require one confirmed mock-b charge, zero hold and an unverified delivery. Independently validate the returned synthetic fields and the answer delivered to the same task after the smoke process exits. Discovery, dynamic tests, recorded actions and fixtures provide separate evidence. Retain used-task markers on failure, reconcile ambiguity and verify cleanup of owned resources. The agent's inference remains outside TensorShift.
