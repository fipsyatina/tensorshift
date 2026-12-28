# TS-056 local HTTP load results

The 2,700 measured requests and 123 warm-up requests all delivered exact order answers. Each of the nine series ended with zero open jobs and zero held nUSD. PostgreSQL recorded 2,823 requests, attempts and receipts, at 10,000,000 simulated nUSD each. The 28,230,000,000 nUSD total includes warm-up. No external inference or real payment occurred.

2026-12-28 UTC. Apple M6 arm64, 12 logical CPUs, 24 GiB RAM, macOS 27.3. CPython 3.13.18, TensorShift 1.0.0rc1, PostgreSQL 16.16. One installed loopback service on a disposable port. The [machine-readable results](load.json) include the Python source digest, process RSS samples, HTTP status counts and cumulative ledger totals at each checkpoint. The Python package source matched 19157b1 and stayed unchanged throughout measurement.

## Measured series

Each row covers 300 measured submissions. All returned HTTP 200 and passed the independent in-memory check, so all-job and successful p95 are identical. The closed-loop offered rate equals the verified rate. No verifier writes were issued during the test.

| Block | Clients | Warm-up | Time (s) | Jobs/s | Wire p95 (ms) | Journal wall p95 (ms) | Recorded p95 (ms) | RSS peak (MiB) | DB peak / active |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 1 | 0.438 | 685.00 | 1.929 | 0.982 | 78 | 71.41 | 1 / 1 |
| 1 | 10 | 10 | 0.391 | 766.45 | 17.232 | 13.485 | 78 | 73.17 | 8 / 7 |
| 1 | 30 | 30 | 0.443 | 677.84 | 52.731 | 34.999 | 77 | 75.59 | 8 / 7 |
| 2 | 10 | 10 | 0.382 | 785.74 | 16.268 | 12.485 | 79 | 75.59 | 8 / 6 |
| 2 | 30 | 30 | 0.493 | 608.05 | 55.779 | 37.717 | 78 | 75.81 | 8 / 8 |
| 2 | 1 | 1 | 0.461 | 650.10 | 1.729 | 0.884 | 77 | 75.81 | 8 / 1 |
| 3 | 30 | 30 | 0.454 | 660.54 | 53.187 | 36.090 | 78 | 76.06 | 8 / 7 |
| 3 | 1 | 1 | 0.402 | 746.46 | 1.447 | 0.740 | 77 | 76.06 | 8 / 1 |
| 3 | 10 | 10 | 0.383 | 783.11 | 16.215 | 12.625 | 77 | 76.06 | 8 / 7 |

Wire timing includes sending the POST and reading the complete response. Journal wall timing runs from PostgreSQL request creation to durable terminal status. Recorded elapsed time includes the mock’s simulated 30–80 ms even when the adapter immediately returns. RSS denotes the sampled resident memory of the service process alone. Total and active database connection peaks use the same approximately 10 ms sampling interval and can miss brief activity. Idle pooled connections persist between blocks.

## Limits and reproduction

Ten clients produced the highest observed rates, 766.45–785.74 jobs/s. At 30 clients, wire p95 rose to 52.731–55.779 ms and observed throughput fell to 608.05–677.84 jobs/s. The pool reached its configured eight connections. These data do not isolate the bottleneck. All measured series lasted less than half a second. A larger run is needed to assess sustained throughput or memory growth. These results apply to the offline mock workload only.

Use the [frozen protocol](load-protocol.md) and [private PostgreSQL setup](../../docs/ledger-run.md). The harness refuses an ordinary application database. Running it regenerates load.json. Compare the source digest before reusing this table.

```sh
.venv/bin/python scripts/postgres.py run -- .venv/bin/python scripts/load.py
```

The initial development build also reconciled all nine series. The candidate run supersedes those timings and used identical source digest 5e713ee58ae2ef30360b5c0fb73ef8bac6b0f092d501a43e7a206d1baffcb4d3. The no-database guard exited 1 when called directly. The full disposable-cluster command exited 0.
