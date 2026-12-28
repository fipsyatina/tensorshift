# Compatible text provider · loopback emulator

This is contract evidence for TS-048 and TS-049. All HTTP requests in this
suite terminate at the test process on IPv4 loopback. No remote integration,
metered inference or real provider pricing has been exercised. The default
workspace continues to serve fixed mock B.

## Configuration and dispatch

`tensorshift.adapters.compatible.Compatible` takes one operator origin, its
independent allowed origin, a pinned revision, a bearer token in memory,
an explicit enable flag and integer input and output prices in nUSD. A test
fixture creates a fresh token and listener per case. The endpoint must be
exactly `http://127.0.0.1:<port>`. Paths, redirects, proxy settings,
credentials in URLs, aliases and other hosts are excluded. The immutable
profile supplies the only model identifier. Never include a token in CLI
arguments, provider snapshots, repository files or evidence.

Although the socket is local, the candidate is logically external. Invoke
through the shared dispatcher. The profile must be enabled, the server must
independently permit external routing and the request privacy must be
`allowed`. Persistent dispatch also requires a matching journal permission,
a bounded reservation and both request and daily budget headroom. The
ordinary local-only API never authorizes this adapter. A failed local
candidate cannot grant permission to an alternate.

The server classifies the final user message with the same `item-v1`
classifier used in calibration. The adapter sends only text messages, the
pinned model revision, a single output allowance and `stream=false`. There
are no client-supplied classification, destination or verifier fields.

## Timing, accounting and failures

- One HTTPX POST goes to `/v1/chat/completions`. Redirects and retries are
  disabled. The asynchronous transport runs inside the synchronous dispatcher
  worker. A whole-exchange timeout clips the remaining allowance at 5 s.
- The emulator defines its billed input ceiling as the sum of UTF-8 bytes
  per message plus the ASCII role length and four framing units. Completion
  usage is bounded by the requested token allowance. The test tariff uses
  1,000 and 2,000 synthetic nUSD per input and output unit. Other tariffs
  require the same integer bounds. This emulator convention cannot establish
  tokenizer bounds for an external model.
- With 15 input and 9 output tokens the charge is 33,000 synthetic nUSD.
  Invalid or absent usage leaves the charge null. A valid delivery can still
  have a pending bill. The journal retains the entire reservation. Valid
  reported usage exceeding the reservation remains visible for the overcharge
  guard.
- A complete reply must identify the pinned revision and contain a single
  stopped assistant text choice. The response is buffered up to 65,536
  uncompressed bytes. Missing fields, revision drift, truncation or a malformed
  envelope stop delivery. Valid usage on an unusable 200 response is retained.
  Non-200 responses, lost replies and redirects are ambiguous. The client
  discards provider bodies. Only the dispatcher validates extraction shape.
- Cancellation observed before dispatch prevents the HTTP call. Cancellation
  during a call suppresses delivery and fallback. The bounded worker may
  finish and record a known charge. Cancellation cannot promise that an
  upstream worker stopped or that a bill is zero.

## Reproduce

```sh
.venv/bin/python scripts/postgres.py run .venv/bin/pytest -q tests/test_compatible.py
```

The 15 tests include a real loopback server and a disposable PostgreSQL
journal. Without the private database the journal test is skipped.
