# R08 · Local Multica execution boundary

**Genuine task BLOCKED.** The installed Codex runtime completed one real tool-using turn with a cached local Qwen model. In a separate process the pinned Multica renderer produced a managed configuration that Codex used to discover all three real TensorShift tools. There was no authorized disposable Multica server, daemon, dedicated guest or trusted pre-dispatch controller. No task grant was issued to an agent. The experiment establishes these two capabilities separately. No end-to-end agent result or live ledger exists.

[Preflight](evidence/preflight.json) · [Refused smoke](evidence/smoke.json) · [Exit codes](evidence/exit.txt) · [Hashes](evidence.sha256) · [Source and scoped rules](../../integrations/multica_live/AGENTS.md) · [Tests](../../tests/test_r08_live.py)

## TS-096–099 evidence

| Layer | Result | Observation |
|---|---|---|
| Local inventory and input verification | PASS | [Preflight](evidence/preflight.json) found the bridge, model, runtime and PostgreSQL binaries. It checked the frozen R06 package, launcher, study digests, calibration input, task and PostgreSQL helper. False attestation fields mean no independent guest evidence was supplied. |
| Server, daemon and OS isolation | BLOCKED | No Multica binary on PATH or app at the checked system location. Docker, Podman, Colima, Lima, vfkit and QEMU were absent from PATH. No disposable guest, separate test identity, controller or authoritatively bound private registry was available. No existing service or personal configuration was opened. |
| Independent stdio contract | PASS | [R06 replay](evidence/anchors.json) negotiated MCP 2025-11-25, discovered three tools, rejected eight calls and issued no HTTP calls. |
| R06 provider fixture | PASS | [App-server discovery](evidence/anchors.json) repeated the earlier observation. Zero turns, all three task variables absent before the environment filter. This does not measure real daemon propagation. |
| Pinned Multica renderer and effective Codex configuration | PASS | [Go check](evidence/renderer.json) exercised the upstream file writer and renderer in isolation. One mode-0600 configuration matched the exact executable, argument list and paths. Codex loaded the generated file with a zero-credit scope and exposed exactly the three expected tools. No Multica daemon ran. |
| Local model tool choice | PASS | [Direct probe](evidence/model.json) sent a harmless function schema to the cached model via a private Unix socket. The assistant emitted one structured function call. Only a fixed in-memory echo was executed. |
| Real Codex local turn without authority | PASS | [Turn](evidence/turn.json) used one fresh ephemeral thread with one dynamic tool and no MCP. The local model chose the echo, Codex requested it with the same call ID and arguments, the second model request returned the matching tool output, and a terminal assistant message and completed turn followed. No task, bridge access or TensorShift inference. |
| Separate offline gateway demo | PASS | [Two synthetic orders](evidence/anchors.json), two mock-b attempts, two settlements totaling 20,000,000 simulated nUSD, no hold, two independent verdicts. Both study decisions were NOT_SUPPORTED. A restart returned metadata only. |
| Trusted task hold before claim and actual daemon launch | BLOCKED | The operator client requires a trusted guest-side controller and a normal queued task held before the daemon can poll. A CLI flag, runtime variables or the presence of the model grants no authority. |
| Actual Multica task claim, task model turn and four correlated tool calls | NOT RUN | No task UUIDs were obtained, no task prompt was dispatched, no live tool sequence was generated. |
| Live SQL capture, settlement, terminal answer and daemon delivery | NOT RUN | The required one unverified order at 10,000,000 simulated nUSD remains an acceptance condition. The demo has different accounting and a separate verifier. |
| Evidence rejection and orchestration fixtures | PASS | [60 tests](evidence/suite.txt), no skips. [Strict types](evidence/types.txt) covered ten files. A mock controller exercised hold, configure, release, bridge exit and separate completion. Its labeled fixture was rejected for live use. |
| Separate cancellation and recovery run | PASS | [Disposable PostgreSQL](evidence/recovery.json) confirmed 12 orders and attempts, nine settlements totaling 90,000,000 simulated nUSD, three unresolved charges and 30,000,000 still held. Aggregate charge remained null. |
| Cleanup of owned probes | PASS | The renderer verified child exit and grant-socket removal. The model socket, Codex listener and temporary homes closed. Recovery observed a live postmaster and Unix socket, then confirmed process exit, socket and cluster removal, closed loopback listener and terminated bridge. No live-task resources existed. |

## Tested revisions and differences from R06

Darwin arm64 27.3.0, CPython 3.13.18, uv 0.14.0, ts-multica 0.1.0, Python MCP SDK 1.30.0, HTTPX 0.29.0, TensorShift 1.0.0rc1, FastAPI 0.169.1, Uvicorn 0.58.0, PostgreSQL 16.16 and psycopg 3.3.11 matched the R06 software baseline for the installed tools. Codex remained `0.180.0-alpha.5.1`. No installed Multica release could be compared. The pinned source remains [dad07aea69281849c9e246d4369ef70f0bfc2236](https://github.com/multica-ai/multica/tree/dad07aea69281849c9e246d4369ef70f0bfc2236).

- The isolated build used the [Go 1.27.5 darwin-arm64 archive](https://go.dev/dl/) with a checked SHA-256. [renderer.py](../../integrations/multica_live/renderer.py) compiles the original `ensureCodexMcpConfig`, [renderer and helpers](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/server/pkg/agent/codex.go#L600-L1053) and [three-state selector](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/server/pkg/agent/mcp_config.go) in a small standalone entry point. Go dependency lookup and IP networking were disabled. This replaces the fixture translation only for the renderer probe. It does not exercise claim, daemon-side merging or agent settings persistence.
- [Model](evidence/model.json) and [runner](../../integrations/multica_live/model.py) pin the existing Qwen2.5 0.5B weights and llama-server 1.2.0-dev build 1, commit 868803eb5. CPU requested, context 2,048, one slot, two threads, temperature zero, seed 10, up to 96 output tokens. No new weights. The server accepted only the private socket with IP networking denied. [Codex](../../integrations/multica_live/turn.py) used [app-server](https://developers.openai.com/codex/app-server/) and a [custom Responses provider](https://developers.openai.com/codex/config-reference/). A single loopback relay checked the tool list and forwarded the two model requests to the local Responses endpoint. It applied decoding controls and forwarded actual output frames. No scripted model response. The run rejected access to another owned loopback listener under the same network rule. Codex had no inherited proxy settings, no access under /Users, no shell execution, retries or fallback, and fresh temporary homes.
- The [self-host guide](https://multica.ai/docs/self-host-quickstart) describes a server with web, API and PostgreSQL and a separately connected daemon. Its standard installation pulls published images. The [runtime guide](https://multica.ai/docs/daemon-runtimes) explains pooling, per-task environment overlays and server-side traces. The [agent settings](https://multica.ai/docs/agents-create) describe merging agent, workspace and local MCP entries. No `MULTICA_LLM_*` value or personal provider setting changed.
- At the pinned revision [claim happens first](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/server/internal/handler/daemon.go#L2708-L2739). [Managed settings are read during response assembly](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/server/internal/handler/daemon.go#L3723-L3753) and skipped for quick-create. [Local runtime settings can be merged](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/server/internal/daemon/runtime_mcp.go#L34-L85). Updating settings after polling starts can therefore race the first launch. No atomic hold/configure/release flow was demonstrated here.
- The [upstream Codex launch](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/server/pkg/agent/codex.go#L2218-L2240) inherits provider selection and task instructions. It does not request the isolated dynamic-tool mode used by the benign probe. The [Darwin sandbox default](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/server/internal/daemon/execenv/codex_sandbox.go#L64-L131) allows networking or broader access. A temporary home and a successful probe cannot establish dedicated task isolation.

## Reproduce the local checks

Run from the checkout root. The first safe retry is the no-grant command. Exit 1 and BLOCKED are expected without an authenticated guest. Preflight starts no model, server, database or daemon.

```sh
.venv/bin/python -m integrations.multica_live preflight
```

The following commands exited 0 in this checkout. `UV_OFFLINE=1` uses installed packages and the populated lockfile cache. The renderer's three input files remain under the local run directory. The package checks do not require a live account.

```sh
export UV_OFFLINE=1
./integrations/multica/run contract
./integrations/multica/run provider
./integrations/multica/run demo
./integrations/multica/run test
.venv/bin/python integrations/multica/reproduce.py
.venv/bin/python -m integrations.multica_live renderer --build runs/r08-haNgL4Ux
.venv/bin/python -m integrations.multica_live model
.venv/bin/python -m integrations.multica_live turn
.venv/bin/python -m integrations.multica_live recovery
./scripts/with-uv run --frozen python -m pytest -q tests/test_r08_live.py --tb=short
./scripts/with-uv run --frozen mypy --strict --explicit-package-bases integrations/multica_live tests/test_r08_live.py
shasum -a 256 -c reports/r08/evidence.sha256
```

[Fresh bridge checks](../../runs/r08-haNgL4Ux/exit.txt) and [clean wheel reproduction](../../runs/r07-r08-check.fGi2N5zE/r06-wheels.log) recorded 16 passes per install with no skips and identical normalized outcomes. The zero-credit contract also ran under the launcher's fresh HOME, clean PATH and offline uv settings. Preflight, smoke refusal and the missing-opt-in negative are in [the exit record](evidence/exit.txt). Missing `--isolated-local` exited 2. A supplied flag without a controller exited 1 before any grant.

If the local renderer inputs are missing, fetch only these public development inputs into a new directory. No model or project data transfer is involved. The command checks all three input hashes before unpacking or building.

```sh
set -eu
d="$(mktemp -d runs/r08-render.XXXXXXXX)"
rev=dad07aea69281849c9e246d4369ef70f0bfc2236
for file in codex.go mcp_config.go; do
  curl -qfsS --noproxy '*' "https://raw.githubusercontent.com/multica-ai/multica/$rev/server/pkg/agent/$file" -o "$d/$file"
done
curl -qfsSL --proto '=https' --proto-redir '=https' --noproxy '*' https://go.dev/dl/go1.27.5.darwin-arm64.tar.gz -o "$d/go.tgz"
.venv/bin/python -m integrations.multica_live renderer --build "$d"
```

Source review additionally used the pinned [public source archive](https://codeload.github.com/multica-ai/multica/tar.gz/dad07aea69281849c9e246d4369ef70f0bfc2236), SHA-256 `16cf666be4c89f9defc2ab98c8fdb8eb942b5eb5091dfa76288dafa6561063f2`. No persistent Go install, system service, global setting, account access, remote inference, issue or publication.

## Opt-in operator procedure

**The client is implemented. The external guest supervisor and its Multica capture adapter are unavailable and are not shipped here.** This is a prerequisite for trusted task release. The socket protocol below is local to this experiment, separate from Multica's public API. The preflight does not create, discover by polling, or administer any personal service. Do not start a system service on this host.

1. In a separately authorized disposable macOS arm64 guest, provide the pinned binaries, prepared local dependencies, model cache, clean homes, an isolated self-hosted stack at the pinned revision, one fresh agent and one empty synthetic workspace. Require concurrency one and `MULTICA_WARM_POOL=0`. Keep the sole daemon from polling after registration. Verify external egress denial for the full stack, including model fallback, proxies, telemetry, uploads and notifications. Allow only necessary private sockets and loopback. Disable shells, unrelated tools, personal file access, inherited configuration and external accounts. Protect the launcher, private registry and supervisor from agent access. No control endpoint or identity comes from the model.
2. Run the separate R06 contract, provider and demo checks in that guest. An independent operator controller must attest these checks and the effective launch constraints. Provide an existing mode-0700 operator registry outside the checkout. Preserve every used-task marker. The [client](../../integrations/multica_live/operator.py) accepts only a canonical root-owned Unix socket named `tensorshift-r08.sock` with no world access, protected parents and a root peer. Use a private operator-only group. Do not run PostgreSQL or this client as root. No record file or task identifier is accepted as authorization.
3. Use the commands below only inside that guest. `R08_CONTROL` locates the authenticated controller socket. It supplies no task identity. Preflight reads gates only. Smoke rechecks the gates after a fresh harmless local tool turn and requires a paused unclaimed normal task. It invokes the existing [R06 smoke](../../integrations/multica/README.md#opt-in-multica-smoke) once, captures its generated settings privately, checks the exact `/usr/bin/env -i` launch and passes only those settings for that held task. The daemon can poll only after confirmation and release with [TASK.md](../../integrations/multica/TASK.md) verbatim.

```sh
.venv/bin/python -m integrations.multica_live preflight --control "$R08_CONTROL"
.venv/bin/python -m integrations.multica_live smoke --isolated-local --control "$R08_CONTROL"
```

On an unprovisioned host the safe refusal is reproducible with `.venv/bin/python -m integrations.multica_live smoke --isolated-local`. Never bypass the missing controller by calling smoke with invented IDs.

### Controller contract and reconciliation

Each request and reply is one JSON line, up to 65,536 bytes. Echo the fresh nonce on every reply. Use the [exact gate set](../../integrations/multica_live/operator.py) and [evidence schema](../../integrations/multica_live/evidence.py). All records are ephemeral. The [fixture](../../tests/test_r08_live.py) is solely a schema and failure test.

| Request | Required behavior |
|---|---|
| `inspect` | Read-only attestation of every gate, pinned versions, single workspace and agent, concurrency and pool settings. Supply the existing private registry location only on this private channel. |
| `hold` | Independently obtain real workspace, agent, task and daemon UUIDs from the controlled service. Require the exact task digest, no claim, paused polling and a normal synthetic task. |
| `configure` | Apply the generated no-secrets settings only to the held agent. Read them back. Confirm unchanged binding, zero claims and polling still paused. |
| `release` | Use the original task text, permit exactly one intended daemon claim and observe the actual fresh provider process. Abort on identity, configuration, tool or network drift. Correlate ordered model calls with MCP results. Collect matching gateway and SQL request and attempt identities and amounts while the disposable database is still running. |
| `complete` | Return the separate completion even when the smoke process has already ended. Independently normalize both the terminal model message and the delivered daemon result in memory. Reject missing, ambiguous or contradictory fields, charge, unit, verification or decisions. Require matching identities, one confirmed unverified mock-b settlement, no hold, pinned exports and the surprise INCONCLUSIVE sub-analysis. Close owned resources and attest cleanup. |
| `stop_and_reconcile` or lost connection | Stop the owned session, preserve the used marker and reconcile any uncertain charge. Never recreate the issuer or credit. The launcher requests only its own R06 teardown and waits for database cleanup. |

[The R06 harness](../../integrations/multica/harness.py) can exit once it sees a set of actions. That set omits order and the actual answer. Its aggregate ledger alone omits correlation. The validator requires an independently observed four-call sequence with matching IDs, a separate gateway and SQL capture, and both terminal and delivered answers. Only the authenticated operator path can report live success. The consistency checker cannot attest provenance. Keep raw completions, identifiers and private locations out of saved reports. Only explicit MCP calls traverse TensorShift. The agent's model traffic remains separate.

For authorized recovery preserve the grant and key. A 202 means the owner is active. Terminal duplicates carry status only. After expiry, issuer loss, task rotation, ambiguous dispatch or lost content, stop and reconcile. No new logical step is allowed to recover content. All holds in the recorded drill belonged to a disposable database.

## Review and retests

Two independent coding agents inspected the actual upstream claim path, accounting, cleanup and evidence boundaries. Review led to checks for extra or conflicting fields, disabled provider fallback, the second model request's call ID and result, child and listener shutdown, a clean PostgreSQL environment, input pins and controller disconnects. The archive reviewer rechecked 18 independent negative perturbations. The second reviewer deleted each of 224 members or list entries in turn from the complete fixture and smoke record. Every mutation failed closed. The author also tested all 60 focused cases, including rejected fixtures after simulated successful bridge exit.

Early Codex thread starts exited 1 during development because the isolated dynamic mode required explicit developer instructions and empty environments and capability roots. Both were corrected. The first strict type pass exited 1 on dynamic module assignment and stream and command annotations. The initial combined invocation also needed explicit package bases for the namespace package. The corrected commands above passed. The full-stack isolation and real task checks remain blocked. Keep fixed mock-b, local_only and the existing release.
