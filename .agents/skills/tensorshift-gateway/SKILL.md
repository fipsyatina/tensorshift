---
name: tensorshift-gateway
description: Build or review TensorShift FastAPI and CLI boundaries, authorized outcomes, duplicate wire responses, local Ollama integration and compatible provider emulation.
---

# Check the boundary with an adapter spy

Use `docs/contract.md` for the wire contract and `docs/operations.md` for persistent behavior. Drive the real transport and capture adapter call counts independently of response codes. Use only synthetic text and a loopback test target.

## API acceptance matrix

| Probe | Required observation |
|---|---|
| Health and readiness with storage unavailable | Liveness can stay 200 while readiness returns 503 with a reason. No inference probe. |
| Missing token, wrong role, unknown request | 401, 403, 404 respectively. Only the two health probes are public. |
| Narrow valid submit | One buffered choice, `X-Request-ID` and `tensorshift/auto`. Delivered usage covers the delivered attempt. The record explains total spend. |
| Conflicting token limits, unknown options, stream, tools, images, invalid roles, missing final user | Reject before dispatch. Test body and concurrency limits separately. |
| Same key, same input | While active return 202. Once terminal return 200 with ID and status only. Check across restart. |
| Same key, changed client payload | Return 409. Verify normalized aliases match and omitted defaults survive a server configuration change. |
| Identical verifier outcome, then conflicting outcome | Same delivered attempt and versions count once. Repeat returns 200, conflict 409. |
| Client permits external inference, server is local only | External spy count stays zero, including on failure. |

Check the canonical order example against an authenticated local service and cross-check `explain` after restart. A complete answer with 1251 cents instead of 1250 is a schema success and a semantic failure. Keep the hidden answer out of dispatch. Keep generic chat unverified. Ensure errors carry request IDs and sanitized codes.

## M09 provider boundary

Start with a loopback compatible HTTP emulator. Assert body mapping, status translation, missing usage as null, clipped timeouts, redirects that could change locality, and no library retries. Keep endpoint selection in operator configuration. Never take a URL or difficulty label from a client. A 429 or 5xx alone cannot establish that a provider did no work.

After M08, use an available local Ollama model with documented memory, model terms, revision, context and decoding settings. Classify supported `ITEM` grammar only in the final user message using the calibrated parser version. Reject ambiguous classifications. Use the eligible fixed route for an unknown stratum. Run one small synthetic probe, then separate cold and warm runs on 20 public synthetic inputs. Label observed usage, modeled local cost, runtime and unknowns. Keep real external inference disabled unless separately authorized and bounded. An emulator can verify protocol behavior. Record actual inference separately.

## Hybrid placement check

In R01–R03 test the destination separately from the adapter name. Include local CPU, Apple Silicon, remote NVIDIA and a provider with opaque hardware. An owned remote server and a loopback proxy forwarding externally are external under `local_only`. In a controlled emulator preserve the intended placement even when the network destination is loopback. Assert zero real external sends for every test. Check that clients cannot spoof a hardware or forecast override. Inspect `explain` for snapshot, forecast, served action and mature outcome. Treat a future overload as a decision about new work only.
