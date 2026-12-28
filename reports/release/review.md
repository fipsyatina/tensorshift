# 1.0.0rc1 local release review

## Operating decision

Use one trusted local workspace. The supported service is buffered text on 127.0.0.1, fixed mock-b, local_only. No live promotion, remote traffic, paid inference, registry reservation, package upload, repository push or scheduled backup was performed. Dependencies, binaries, model layers, registry metadata and advisory checks required network downloads. The research runners keep read-only evidence separate from the live service. The real local model smoke harness is an explicit opt-in experiment.

## Access and data

* PostgreSQL uses separate administrator, owner, application and dashboard roles. The dashboard can select sanitized views. It cannot query raw identifiers for client keys or mutate accounting tables. Protected request IDs are available to the operator in views and never used as metric labels. A client and a separate verifier authenticate on loopback. Keep the private runtime file outside the source tree.
* Inputs, raw model replies, API authorization headers and provider failure bodies are excluded from durable diagnostics. Synthetic correctness fixtures and test examples are intentionally distributed in the local source archive. Test exact secret markers at the client, database and export boundaries. The staging scan rejects obvious credential patterns, personal progress exports, private state, archives containing links and accidental model files. Pattern matching alone cannot certify the absence of arbitrary secrets.
* Preserve unresolved jobs, forecast links and reservations through final reconciliation. The local journal has no scheduled deletion. Operators must apply their own retention window. The proposed seven-day diagnostic and thirty-day settled-record periods do not trigger deletion. A purged idempotency key loses duplicate protection. No automatic backup schedule or recovery of activity beyond the last accessible snapshot is claimed.
* Keep telemetry separate from eligibility. The dashboard test uses Chrome at two CSS viewport widths on this Mac. Five fresh-profile Grafana page-history requests returned 404. The queries, rendered statistics and protected lookup worked. No physical phone, Docker engine, Compose stack, hosted CI or production collector deployment was tested.
* No streaming, tool calls, remote endpoints, live model switching, production energy telemetry, multi-tenant boundary, production throughput guarantee or autonomous rollback is supported. A production rollout would need separate authorization, compatible hardware measurements, an operational backup policy and a fresh evaluation.

## Runtime supply chain

`uv audit --frozen --output-format json` reported no known findings among 55 audited packages on 2026-12-28 UTC. See [the recorded response](dependency-audit.json). This is a point-in-time advisory check. The [license inventory](licenses.csv) reflects declared metadata for installed Python distributions including development tools. Review the LGPL declarations for psycopg, MPL declarations for certifi and pathspec and any bundled third-party notices before redistribution. The wheel declares dependencies without bundling them. Grafana, Prometheus, the OpenTelemetry collector, PostgreSQL, Chrome, Ollama and model weights are outside the artifacts. The [model smoke record](../local-smoke/README.md) records model identity and provenance.

No TensorShift distribution license has been selected. The [PyPI JSON endpoint](https://pypi.org/pypi/tensorshift/json) returned HTTP 404 to a read-only metadata request on 2026-12-28 UTC. That response cannot establish availability, ownership, or a right to use the name. Recheck names, destination, dependencies, third-party notices and the owner's license decision before any separately authorized distribution.

## Reliability evidence

[Load](load.md) used 2,700 measured requests. [Interruptions](interrupt.json) killed seven separate loopback workers. The unsent reservation expired with zero charge. Killing after a dispatch marker, after a mock reply, inside the settlement transaction, or with all pool slots busy preserved four unresolved holds. Killing after a synthetic midnight rollover and during a partial HTTP response preserved two settled charges. A restarted application accepted each identical key as metadata only. The midnight test moved a reservation to the previous UTC date in a private test database. It made no change to the host clock.

[Restore](restore.md) verified custom-format dumps, fresh roles, duplicate protection and protected forecast links. [Application rollback](application-rollback.md) returned from 1.0.0rc1 to the older application and migrated schema before returning to rc1. The [forecast and policy rollback](../predictive-v1/rollback.md) used offline pins. The live decision remains unchanged.
