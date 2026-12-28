# TensorShift API and CLI contract

This appendix specifies the proposed v1 interface. The planned v1 service supports one local workspace through Python and FastAPI at `http://127.0.0.1:8787`. PostgreSQL holds request state, attempts and outcomes. The offline demo requires no external provider accounts.

## Local access

Bind to loopback only. Generate separate client and verifier tokens during local setup. Supply secrets through the process environment or a local secret manager. Never pass them as CLI arguments. Use `Authorization: Bearer <token>` on every endpoint except the two health probes. Reject missing or invalid credentials with HTTP 401 and the wrong role with 403. The client can submit requests, inspect their metadata and read metrics. Only the trusted verifier can submit outcomes.

| Endpoint | Contract |
|---|---|
| `GET /healthz` | HTTP 200 with `{"status":"ok"}` while the process can respond. |
| `GET /readyz` | HTTP 200 when PostgreSQL, migrations, policy and at least one permitted adapter are ready. Otherwise 503 with a short reason code. Never run billable probes. |
| `GET /metrics` | Prometheus text for request and attempt counts, duration histograms, failures and spend. Keep IDs, message text and credentials out of metric labels. |
| `GET /v1/requests/{request_id}` | Return the authorized request record and ordered attempts. Return 404 for an unknown ID. |

## Submit a text request

`POST /v1/chat/completions` accepts a narrow OpenAI-style JSON shape. Its only model alias is `tensorshift/auto`. The server chooses a routing policy. The client cannot force a provider.

```http
POST /v1/chat/completions HTTP/1.1
Host: 127.0.0.1:8787
Content-Type: application/json
Authorization: Bearer <client-token>
Idempotency-Key: demo-001-7ef21a
X-TS-Task: extract_order
X-TS-Privacy: local_only
```

```json
{
  "model": "tensorshift/auto",
  "messages": [
    {"role": "user", "content": "Order TS-101 contains one notebook. Total USD 12.50."}
  ],
  "max_completion_tokens": 128,
  "stream": false
}
```

Require a nonempty array of text messages with roles `system`, `user` or `assistant`. Require a final user message. Accept either `max_tokens` or `max_completion_tokens` as a positive integer within the configured limit. Normalize both names to `max_completion_tokens` and reject simultaneous use. If omitted, use the configured default. Reject unknown fields and unsupported options with 422 before dispatch.

Require `X-TS-Task` to be `extract_order` or `chat`. The extraction schema requires exactly a nonempty string `order_id`, a nonnegative integer `total_cents` and a three-letter uppercase `currency`. A valid shape cannot establish that the amounts are correct. Only the offline evaluator holds expected values. For fixtures the harness knows the item count. When enabling the real adapter, classify supported order inputs on the server with the same versioned parser used in calibration. Count explicitly formatted ITEM records in the final user message only after confirming the supported order grammar. Reject ambiguous classifications, ignore client-supplied difficulty labels and default to an eligible fixed baseline for unknown strata. Keep the parser version in the policy snapshot. Generic chat has no automatic correctness score.

The server defaults to `local_only`. An omitted privacy header inherits server policy. `X-TS-Privacy: local_only` excludes every external route. `allowed` permits approved external routes only when the operator has explicitly enabled them. Resolve the stricter policy before considering cost, and enforce it again on fallback. Reject unknown privacy values.

### Successful delivery

Return HTTP 200 with `X-Request-ID: req_b50d9c71-5114-4c50-a274-a8360b538fe4` and one choice. The example uses synthetic usage.

```json
{
  "id": "req_b50d9c71-5114-4c50-a274-a8360b538fe4",
  "object": "chat.completion",
  "model": "tensorshift/auto",
  "choices": [{
    "index": 0,
    "message": {
      "role": "assistant",
      "content": "{\"order_id\":\"TS-101\",\"total_cents\":1250,\"currency\":\"USD\"}"
    },
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens": 24, "completion_tokens": 19, "total_tokens": 43}
}
```

Usage describes the delivered attempt. Inspect the request record for the full cost across attempts. Return a request ID on errors too. Prefix request and attempt UUIDs with `req_` and `att_` on the wire.

### Duplicate submissions and persistence

Require an opaque `Idempotency-Key` per logical request. Atomically claim its workspace-scoped digest in PostgreSQL before calling a model. Compare a keyed fingerprint of normalized client inputs and routing headers on reuse. Exclude mutable server defaults. A changed payload returns 409. Concurrent matching duplicates receive 202 while active. Completed duplicates receive 200 with status metadata only, for example `{"request_id":"req_b50d9c71-5114-4c50-a274-a8360b538fe4","status":"succeeded"}`. Return the original request ID. Preserve deduplication records across restarts for at least seven days. Never dispatch a duplicate during retention. A previously used key can trigger fresh work after its record expires.

Do not persist prompts, model output, raw keys or provider error bodies in logs, traces or storage by default. Persist a dispatch marker before sending each attempt. A process crash after that marker can leave the outcome unknown. Surface the uncertainty for inspection and suppress automatic resubmission.

## Attempt limits and failures

Use at most two model calls per request, including the first. Disable automatic retries in provider clients. The demo allows ten seconds overall, five seconds per call and 20,000,000 USD nanodollars per request. Each simulated call to `mock-a` costs 3,000,000 and `mock-b` costs 10,000,000. Reserve enough time and budget before each dispatch. Count rejected outputs toward spend.

One alternative may run after a confirmed pre-dispatch failure or a locally detected schema mismatch in a complete buffered response. Never switch after emitting output, receiving a semantic verdict or encountering an ambiguous failure such as a timeout after dispatch. Mark uncertain spend as `null` pending reconciliation. Never substitute zero.

```json
{
  "request_id": "req_7f20e6ce-8c3d-4c8f-b9f1-3643b7c88d86",
  "error": {"code": "outcome_unknown", "message": "Delivery to the provider could not be confirmed."}
}
```

Use 504 for an expired deadline, 503 for no eligible route, 429 for exhausted budget and 502 for unusable provider output after available attempts. Do not retry an uncertain call under a new key automatically.

### Compatibility boundary

V1 buffers replies and defaults to `stream: false`. Reject `stream: true`, tools, function calls, side effects, multimodal inputs, multiple choices and provider-specific extensions. The Responses API and full SDK compatibility are outside scope. If server-sent events arrive later, commit to one route before sending the first event. On interruption, terminate the stream, record partial delivery and suppress fallback. Cancellation cannot guarantee a provider stopped billing.

## Verification and explanations

Each request record carries `request_id`, status, task, effective privacy, `policy_version`, `price_version`, `dataset_version`, `validator_version`, aggregate `cost_nusd` and outcome. Each attempt adds `attempt_id`, `model_revision`, reason code, elapsed milliseconds, usage, schema result and `cost_nusd`. Use integer USD nanodollars throughout. Mark unavailable measurements and inapplicable versions as `null`.

The verifier sends `POST /v1/outcomes` after delivery. Allow only `pass` or `fail` as a verdict. Return 200 on acceptance, 404 for a missing request and 422 for invalid fields. Match the delivered attempt and registered versions. Reject conflicts with 409. Identical repeated verdicts return 200 without double counting. Keep unverified results separate from failures.

```json
{
  "request_id": "req_b50d9c71-5114-4c50-a274-a8360b538fe4",
  "attempt_id": "att_1bb368ca-fc85-4fcf-b5e2-d82df2815dde",
  "dataset_version": "orders-v1",
  "validator_version": "exact-v1",
  "verdict": "pass"
}
```

## Command-line workflow

| Command | Expected behavior |
|---|---|
| `tensorshift doctor` | Check local configuration, database, migrations, port and adapter readiness. Redact secrets and exit nonzero on blockers. |
| `tensorshift serve` | Start the loopback API. Default to the fixed policy using `mock-b`. |
| `tensorshift demo` | Run synthetic orders offline through both mocks. Print request IDs and separate simulated spend from real spend. |
| `tensorshift explain <request_id>` | Display candidate exclusions, selection reasons, attempts, budget and verification status. |
| `tensorshift bench` | Compare fixed, cheapest and adaptive policies on the same held-out cases. Report total cost per verified success, success rate, p95 latency and sample counts. |
| `tensorshift replay` | Re-evaluate policy choices against recorded synthetic fixtures offline. Mark missing candidate observations unknown. Never infer alternative outcomes from the selected route alone. |

Return exit code 0 on success, 1 for an operational failure and 2 for invalid arguments. Add Ollama after the mock workflow passes. Enable an optional OpenAI-compatible provider separately. Keep real requests out of offline fixtures.

## Research extensions after M09

Use `docs/predictive.md` for the separate R01–R03 workload protocol. Keep the v1 submission shape, buffered response and role checks. A client cannot set hardware class, device utilization, predicted load, forecast thresholds, route, price, URL or the active policy. Keep `tensorshift/auto` as the only model alias. A server-owned GPU on another host is external under `local_only`. Apply the same rule to the logical destination of an emulator.

Extend the protected request detail and `explain` with a versioned resource snapshot reference, execution class, placement, observation age, forecast ID and issue time, horizon, estimated queue, headroom and spend, served route, optional shadow proposal and decision reasons. Show later matched observations separately. Mark pending, intervened, missing and stale data explicitly. Show energy source, scope, coverage and joules where known. Keep addresses, unique machine identifiers and raw payloads out of responses. Older records may have no forecast.

The planned `tensorshift bench --suite predictive` runs the isolated four-arm workload experiment on test profiles. Default `bench` retains the M08 study. Use `tensorshift replay` on saved synthetic traces for decision reproduction only. Validation and reports must distinguish simulated external targets from measurements on real endpoints. No new public endpoint or model probe is required.

## Local wire decisions · v1

The transport assigns an ID even to errors. Authentication runs first. The client
may read the generated schema at `/openapi.json`. Interactive documentation is
disabled. A missing or malformed key or task, an invalid version shape, an
unsupported feature or a blank message returns 422. A well-formed verdict that
contradicts stored versions or the delivered attempt returns 409. Accept one
text choice implicitly. Limit the body to 65,536 bytes (413), concurrent protected
requests to 32 (503), and either output allowance to 1–1,024 tokens (128 by
default). Repeated security or routing headers are invalid. The service treats
an explicit false stream flag and its omission as equivalent.

Resolve overlapping dispatch failures in this order.

1. An observed expired deadline is 504 (`deadline`). A lost response without
   proof of expiry is 502 (`outcome_unknown`). Both stop routing immediately.
   A missing receipt leaves the reserved amount held in either case.
2. When another attempt is permitted but its reservation would exceed the
   request or daily allowance, return 429 (`budget`). Preserve the earlier
   schema error and charge on its attempt.
3. After a complete unusable response with no remaining usable alternative,
   return 502 (`schema`). If no initial route passes hard constraints, return
   503 (`no_route`) unless bounded time or money caused the refusal.
4. A confirmed zero-charge pre-dispatch failure without an alternate returns
   503. Valid but semantically wrong data still returns 200. No verdict triggers I/O.

Routing ends independently of settlement. Reusing the same key after a terminal
error yields HTTP 200 with only the original request_id and status. Reusing it
after a successful delivery also omits all content. Keys are retained indefinitely
in this local candidate. Changing the digest secret requires preserving the old
key for the entire deduplication period.
