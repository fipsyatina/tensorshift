# R04 | Bounded local evidence

The [frozen collection plan](protocol.md) covers a separate local inference trace. The [sanitized observations](trace.json) contain relative monotonic times in milliseconds from a UTC origin, resource samples and a single record per serial dispatch. This data does not enter the simulator, threshold selection or held-out accuracy estimates.

## Observations

The collector ran for 600.004 s from 2026-12-28 06:16:55 UTC with Ollama 0.40.26. All 130 offered orders reached the local model exactly once. All 130 passed exact verification within the deadline. The model was initially unloaded and resident for the following 129 calls. The runtime reported a context of 2,048 tokens and 452,691,229 bytes assigned to acceleration after the first call.

| Scheduled interval | Timely verified / offered | Sensor grid | p95 wait (ms) | p95 service (ms) | Minimum shared headroom (bytes) | Peak host CPU |
|---|---:|---:|---:|---:|---:|---:|
| 0–300 s | 65 / 65 | 61 / 61 | 224.503 | 239.020 | 5,506,990,080 | 53.8% |
| 300–600 s | 65 / 65 | 61 / 61 | 214.686 | 240.894 | 5,476,876,288 | 51.6% |
| Whole trace | 130 / 130 | 121 / 121 | 224.503 | 240.894 | 5,476,876,288 | 53.8% |

Each window includes its final grid sample, so the two windows share one sensor reading at the boundary. The 130 additional samples after dispatch bring the total to 251. The longest grid gap was 5.009 s. The maximum offer lag was 10.580 ms. The median wait was 2.174 ms and the median service time was 222.596 ms. The estimated local cost totaled 2,885,400 nUSD. Both energy and invoice are null. The [machine-readable summary](summary.json) uses nearest-rank percentiles.

## Scope and limits

The host was an Apple M6 on macOS 27.3 arm64, with 24 GiB shared RAM. The checkout already contained the Ollama binary and Qwen2.5 0.5B Q4_K_M weights. Preflight verified the binary signature, pinned manifest and all layer digests without a download. The ephemeral launcher disabled cloud support, bound a private loopback port and stopped its daemon on exit. Only this local adapter was enabled. The adapter required the exact model digest before sending and used schema-constrained generated text. No external request or privileged sensor was required.

psutil 7.2.2 reports host CPU and available shared bytes across all applications. The minimum reflects discrete samples and cannot exclude lower headroom between readings. The runtime accelerator allocation overlaps shared RAM. Neither a per-kernel execution trace nor accelerator utilization was available. Wait includes client preparation and residency lookup after the actual offer. Service starts at dispatch and ends after the buffered schema check. The second order in each of ten deliberate pairs waited behind the first. The client queue does not measure other host work.

This light workload exercises the instrumented path. It cannot establish overload sensitivity, energy use, cross-device performance or cost savings. Estimated busy time uses the M09 illustrative local tariff, excludes idle time, and has no billing or promotion role.

## Check and repeat

From the checkout root, verify coverage, timing, cap and digest checks against the archived measurements.

```sh
./scripts/with-uv run --frozen python reports/forecast-v2/local/summarize.py
./scripts/with-uv run --frozen python -m pytest -q tests/test_v2_local.py tests/test_ollama.py --tb=short
```

A new measurement is optional and requires the same installed runtime and pinned local model. Use a fresh destination. Timestamps, headroom, CPU utilization, latency and verdicts are observations and may differ between runs.

```sh
mkdir -p runs
./scripts/with-uv run --frozen python scripts/model-local.py scripts/r04-local.py --output runs/r04-local.json
./scripts/with-uv run --frozen python reports/forecast-v2/local/summarize.py runs/r04-local.json
```

