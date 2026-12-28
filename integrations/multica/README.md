# TensorShift tools for a disposable Multica task

This optional Python package exposes three explicit stdio tools. It has no provider model setting. The bridge does not depend on TensorShift's Python package or on a Multica installation. Its test harness hosts the real TensorShift app and a separate verifier.

## From the TensorShift root

Use Python 3.13, the frozen root environment and PostgreSQL 16 binaries as described in the [root guide](../../README.md). The root `scripts/with-uv` wrapper installs the bridge from its own [lock](uv.lock) into `integrations/multica/.venv`. The first sync needs ordinary build dependencies or a populated cache. Once cached, set `UV_OFFLINE=1` for dependency resolution without network access. The demo itself uses loopback only.

```sh
./integrations/multica/run contract
./integrations/multica/run demo
./integrations/multica/run test
.venv/bin/python integrations/multica/reproduce.py
```

The first command launches an independent JSON-RPC client and the actual bridge with zero admission credit. The second runs two cases, a verifier, a restart and a conflict. The third adds strict typing, focused tests and fault injection. The last installs two pairs of wheels in temporary environments, requires both pinned R05 decisions and compares the recovery results in a new `runs/r06-wheels-*` directory. A missing study returns `unavailable` in the ordinary demo. Results and known limitations are in the [R06 report](../../reports/r06/report.md).

The optional macOS command `./integrations/multica/run provider` runs Codex app-server discovery with IP networking denied, fresh temporary homes and no model turn. It needs `codex` on PATH and `/usr/bin/sandbox-exec`. It never uses saved account settings. The Multica configuration transformation here is a [reference fixture](agent.example.json).

## Trust and lifetime

The operator selects a dedicated local gateway by starting the harness. It pre-binds a fresh loopback socket and passes that port through an ephemeral owner-only Unix socket. The dedicated client bearer and the launch secret travel in memory. The child rechecks the grant on every call. The launcher and gateway must stay alive. Protect the entire machine user boundary. A process with arbitrary shell or file access under the same OS identity could access the grant. Use a disposable user or VM and prohibit untrusted shells, filesystem tools and other tasks in that runtime.

A step is authorized for exactly one case. A private SQLite transaction reserves 10,000,000 simulated nUSD before the first send. It never refunds uncertainty or releases credit to another step. A sealed grant binds the IDs, cap, steps, service, expiry and key material. The database holds only the seal, step, case, request ID and bounded observation names. The HMAC input contains workspace, agent, logical task, operation and step. The case is checked separately so mutating it cannot create a fresh key. PostgreSQL owns final accounting. Study exports must agree with their frozen manifest, pinned summary and typed fields.

Use the same grant for a restarted bridge and repeat only the original step. Active duplicates yield 202. Terminal replies carry only metadata, including failed attempts. A lost completion stays unverified. The client has a six-second HTTP timeout, a seven-second tool deadline, a 65,536-byte HTTP response limit and a 4,096-byte JSON result limit. After expiry, revocation, changed task identity, launcher loss or an unresolvable conflict, stop and reconcile. Never reissue a grant to recover missing output. A new task needs independent authorization. The private ten-minute state and disposable gateway are destroyed on shutdown. Only the operator's smoke registry retains an empty directory keyed by a task digest. Retain the registry for the entire life of the disposable workspace, including any late retry window.

## Opt-in Multica smoke

Only proceed with an isolated, self-hosted **local-only** Multica daemon, a supported fresh Codex runtime with a local model and an empty disposable workspace, no notifications, no uploads and no outbound model traffic. Disable pooling for this disposable run. Use a single synthetic task and a dedicated agent with concurrency one. Do not copy any personal MCP configuration. The agent may only use the three explicit tools. If a safe runtime cannot provide those conditions, stop at the provider probe.

The operator obtains three UUIDs from the trusted disposable launcher before it releases the task. Reuse an existing private registry outside the repository. Create it once if needed with mode 0700. The IDs and registry path are operator metadata. No token belongs in the command.

```sh
./integrations/multica/run smoke --isolated-local \
  --registry "$R06_PRIVATE_REGISTRY" --workspace "$WORKSPACE_UUID" \
  --agent "$AGENT_UUID" --task "$NEW_SYNTHETIC_TASK_UUID"
```

Use the emitted JSON in the disposable agent's managed MCP configuration for that single run. It fills in the two paths in [agent.example.json](agent.example.json) and clears the inherited environment. Give the runtime [TASK.md](TASK.md) verbatim. Check the actual daemon launch and capture a redacted record of the returned fields, attempts, charge, verification state and two decisions. The smoke harness observes tool calls only. A successful tool sequence alone does not establish that the agent returned a result. The separate automatic verifier operates in the demo and tests. The manual smoke has no independent verdict and should report unverified.

The launcher closes after all four successful calls or ten minutes. To end early, use the exact handle it prints.

```sh
./integrations/multica/run teardown "$HANDLE"
```

Discard the disposable runtime and its per-task configuration after the check. Never repurpose the generated socket path or delete the used-task marker to replay a request.
