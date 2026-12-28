# R06 · Synthetic Multica tool integration

**Local tool and recovery checks passed. Live Multica task NOT RUN.** The independent client verified two explicitly requested orders through MCP, a real HTTP listener and PostgreSQL. There were two provider attempts, two paid receipts, 20,000,000 simulated nUSD, no outstanding hold and two independent passes. Repeating the first step after a bridge restart returned the original ID and status only. The coding agent's own model traffic remains outside TensorShift.

[Operator guide](../../integrations/multica/README.md) · [Task](../../integrations/multica/TASK.md) · [Configuration](../../integrations/multica/agent.example.json) · [Scope](../../integrations/multica/src/ts_multica/scope.py) · [HTTP](../../integrations/multica/src/ts_multica/gateway.py) · [Independent client](../../integrations/multica/client.py) · [Integration checks](../../integrations/multica/harness.py) · [Reproduction](../../integrations/multica/reproduce.py)

## TS-086 · Scope and version matrix

| Layer | Version or reference | Result |
|---|---|---|
| Multica managed configuration | `multica-ai/multica` at `dad07aea69281849c9e246d4369ef70f0bfc2236` | Read-only contract fixture for provider `codex`. Tested `mcpServers.tensorshift_r06` with an absolute command and argument array over stdio. |
| Provider | macOS arm64, codex-cli `0.180.0-alpha.5.1` | Actual app-server initialized all three tools via `mcpServerStatus/list`. Fresh HOME and CODEX_HOME, IP networking denied by the macOS sandbox, zero agent turns. |
| Bridge | `ts-multica 0.1.0`, Python 3.13.18, uv 0.14.0, MCP Python SDK 1.30.0, HTTPX 0.29.0 | MCP `2025-11-25` negotiated. Independent JSON-RPC subprocess client checked discovery, schema, successful calls, eight denied calls, framing and shutdown. |
| Gateway | TensorShift 1.0.0rc1, FastAPI 0.169.1, Uvicorn 0.58.0 | Real loopback HTTP, single fixed mock-b, local_only, fallback disabled. Disposable service and distinct client/verifier roles. |
| Storage | PostgreSQL 16.16, psycopg 3.3.11 | Isolated Unix socket, migrated fresh cluster per run, SQL receipt and hold reconciliation. |
| Multica daemon and agent | No local Multica CLI, daemon or application found. Docker, Podman and Colima also absent. | **NOT RUN.** No disposable self-hosted instance with a compatible isolated local-only runtime was available. No account, external model, issue update or notification used. |

The pinned [support list](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/packages/core/agents/mcp-support.ts) includes Codex. The [UI schema](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/packages/views/agents/components/tabs/mcp-config-model.ts) accepts two container names. The [Codex renderer](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/server/pkg/agent/codex.go#L706-L794) reads `mcpServers` and creates `[mcp_servers.<name>]` tables. The probe translates that subset locally. The actual Multica renderer was not executed.

The [pinned runtime document](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/apps/docs/content/docs/daemon-runtimes.mdx) and [current runtime guide](https://multica.ai/docs/daemon-runtimes) agree on task identifiers and the warm-pool caveat. The [agent guide](https://multica.ai/docs/agents-create) describes managed stdio entries and merging with local configuration. The [assist client](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/server/pkg/llm/client.go) is a separate path. No `MULTICA_LLM_*` value or global endpoint changed.

A second [provider probe](../../integrations/multica/provider_probe.py) supplied three synthetic identity variables to Codex and recorded presence flags before the environment filter. `MULTICA_WORKSPACE_ID`, `MULTICA_AGENT_ID` and `MULTICA_TASK_ID` were **all absent**. This observation applies to [Codex stdio discovery](https://developers.openai.com/codex/mcp/), with no environment forwarding added. Actual Multica propagation remains unknown. The real [app-server discovery method](https://developers.openai.com/codex/app-server/) confirmed the tool catalog. No model was asked to choose a tool.

## TS-087–088 · Authority, delivery and faults

One launch grants each step a single calibration case. A private Unix socket supplies a scoped in-memory client credential, a distinct launch secret and the operator's workspace, agent, task, port, cap and ten-minute expiry. The actual bridge runs with `env -i` and rechecks the live grant before every call. The private SQLite claim transaction counts full outstanding exposure before HTTP. Stable HMACs bind operation and logical step. A sealed grant prevents a changed identity or allowance from reopening the same state. PostgreSQL alone settles attempts. The manual smoke registry prevents reissuing a used task ID. The issuer, gateway and registry are trusted. A same-user shell can access private launch resources, so live use requires a dedicated OS identity or VM with no untrusted shell access.

The two allowed calibration inputs are `c28458` and `c12171`. Only their text is sent in a single user message with `extract_order`, `local_only`, `tensorshift/auto`, 128 output tokens and no streaming. The separate verifier ignores the printed total, sums ITEM quantities times integer cents in memory and posts an `orders-v1` / `exact-v1` verdict against the delivered attempt. The client cannot label output. A receipt can only be read after a matching gateway lookup binds the request to this grant.

| Test | Observed behavior |
|---|---|
| First delivery and repeated verifier verdict | Schema-valid order starts unverified. First label accepted, identical repeat adds no verdict. Both strata passed. |
| Active duplicate and last credit | Two actual bridge processes saw a 202 while dispatch held 10,000,000 nUSD. A second step exceeded credit and remained denied after restart. |
| Terminal duplicate, case change and HTTP 409 | Status only on successful and failed duplicates. Changed fixture rejected before dispatch. A deliberately different normalized payload produced a real 409 with no second charge. Preserved original ID. |
| Process kill, HTTP timeout and MCP cancellation during dispatch | Restart with the same grant returned status only. Each had one confirmed receipt. The undelivered content stayed unverified. |
| Mock lost response, expired attempt and ambiguous cancellation | Three unresolved attempts, zero receipts for those attempts and 30,000,000 nUSD still held. Each aggregate cost remained null. |
| Invalid completion and one-cent error | Malformed content failed schema after one charge. The well-formed amount mismatch failed independent verification. |
| Wrong roles and task access | Client cannot verify and verifier cannot read the request. Both returned 403. Cross-task and unknown request IDs rejected. |
| Unknown case, invented step, extra fields, stale evidence, expired or revoked grant | Invalid tool inputs rejected. Stale study returned unavailable. No new provider call. |
| Diagnostic and recovery checks | Scans covered SQL metadata, grant storage, stderr, JSON-RPC frames, logs, metrics and redacted reports. No protected markers observed. Only deliberate first deliveries allow synthetic order fields on the wire. |

The extended run includes the two successful demo orders. Across **12 distinct requests** there were 12 attempts and 9 settlements totaling 90,000,000 known simulated nUSD. Three held charges leave the total unknown. Two passes, one failed verdict and nine unverified requests reconcile. No attempt had more than one settlement. This small mock cohort gives no production overhead estimate.

## TS-089–090 · Actual evidence and reproduction

Both frozen study tools returned `NOT_SUPPORTED`. The [allocation export](../r05/allocation/export.json) covers reassignment at the same maximum wait. The [spike export](../r05/spikes/export.json) covers gradual timing versus flow, with the surprise comparison inconclusive. The bridge checks pinned manifest digests, the summary digest and canonical export fields. No study jobs ran inside the gateway. Simulated gateway prices are independent of R05 resource prices.

The [standalone demo](evidence/demo.json) correlated the following opaque handles. The raw request IDs and order contents stay out of this report.

| Task | Step | Request | Attempt | Receipts | Verified | Simulated nUSD |
|---|---|---|---|---:|---|---:|
| `d9f27599d1807aa1` | order-01 | `5776cd93e4ed50c0` | `a630206087653c50` | 1 | pass | 10,000,000 |
| `d9f27599d1807aa1` | order-02 | `810a0ba2f490096b` | `b47e504e462191f9` | 1 | pass | 10,000,000 |

Run from the root with the frozen TensorShift environment and PostgreSQL binaries available. The first four commands also passed with `UV_OFFLINE=1` after populating the isolated dependency cache.

```sh
./integrations/multica/run contract
./integrations/multica/run provider
./integrations/multica/run demo
./integrations/multica/run test
.venv/bin/python integrations/multica/reproduce.py
.venv/bin/ruff check integrations/multica
.venv/bin/ruff format --check integrations/multica
```

All commands exited 0. The [provider result](evidence/provider.json) and [local test output](evidence/test.txt) record three tools, 16 passing focused tests, no skips, strict mypy on seven package/test files and six harness files, and the PostgreSQL scenarios. The clean reproduction installed the existing rc1 wheel and newly built bridge wheel twice in separate temporary environments from frozen dependencies. Verified 32 gateway and 41 bridge packages, module paths under isolated site-packages, and exact bridge source membership. Both runs passed 16 tests with zero skips and the contract and HTTP fault suite. Comparison removed only generated correlation handles.

[First clean run](evidence/run-1.json) · [Second clean run](evidence/run-2.json) · [Agreed results](evidence/invariants.json) · [Digests](evidence/hashes.json)

| SHA-256 input or output | Digest |
|---|---|
| Bridge lock | `42005b9cfd4f2509dae7efb3f6e502b3ca17731d4475d775bc7e215e4fef988e` |
| Bridge wheel | `bd84e7da0ca37266dcea72684f727c70d5555abac0c6388834513a0256662fce` |
| Existing rc1 wheel | `d92d06ed4f76b1ed58e32437f0f007d987ce8cd7611024d385327209dc8957b6` |
| Matched invariant outcomes | `5933df6156c3546e992de14641db18075b66509cb557a789be2a68b4ecd850ab` |
| Provider discovery | `9b1de02e016a3cb20fbe1bd2e6df18897d42158151bb1a7f14d6d664574cc244` |

### Independent review and corrections

The coordinating reviewer identified a possible transport-only ID being bound after a gateway error and a join count that could obscure repeated attempts. Require matching authorized metadata before binding. Three regression cases reject 503 and 429 diagnostic IDs. Count distinct requests and attempts and assert expected final totals. A second reviewer required strict normal shutdown and a clear separation between observed tool calls and returned agent answers. Only the intentional process interruption accepts SIGKILL. A third reviewer raised numeric JSON equality, grant reuse and scanner coverage. The bridge now compares canonical JSON, applies explicit numeric checks, validates both decisions during clean reproduction, checks issuer liveness and scans additional credentials and fixture lines. A private operator registry outside the repo blocks reissue. All corrected paths passed the reruns above.

Initial development failures involved an absent token for the zero-credit fixture, a macOS-injected locale variable, missing strict import paths and inherited root pytest flags. The contract now uses a throwaway credential, allows only shell/locale bootstrap names after filtering, and uses an explicit type search path and its own locked pytest-socket configuration. Before R05 exports were pinned, both studies returned unavailable while order and receipt tests passed.

### Opt-in live smoke

Use the [prerequisites and complete operator procedure](../../integrations/multica/README.md#opt-in-multica-smoke). Start only for a newly authorized synthetic task in an isolated runtime with a persistent owner-only registry. Supply the trusted UUIDs outside the prompt.

```sh
./integrations/multica/run smoke --isolated-local \
  --registry "$R06_PRIVATE_REGISTRY" --workspace "$WORKSPACE_UUID" \
  --agent "$AGENT_UUID" --task "$NEW_SYNTHETIC_TASK_UUID"
./integrations/multica/run teardown "$HANDLE"
```

The operator launches one disposable task with the printed no-secrets settings and [exact task text](../../integrations/multica/TASK.md). Use teardown from another terminal to stop early. The launcher closes automatically after the sequence or expiry. The smoke launcher, early teardown and refusal of a second issuance were tested locally with synthetic UUIDs only. A successful smoke sequence would prove calls were observed. Require the separate daemon launch record and returned task answer before claiming a live Multica agent result. Keep the existing policy and hold live integration approval.
