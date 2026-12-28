# Local inference · one physical host

The only model installed in this private workspace was [Qwen2.5 0.5B](https://ollama.com/library/qwen2.5:0.5b)
at revision a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67,
Q4_K_M. The [publisher's model card](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct)
and the checked license layer identify Apache 2.0. No weights or runtime are
included in the TensorShift package. [Ollama 0.40.26](https://github.com/ollama/ollama/releases/tag/v0.40.26)
ran privately on an Apple M6, 24 GiB shared memory, macOS 27.3 arm64.
The [local-only setting](https://docs.ollama.com/faq) disabled cloud support.
No external inference or billable endpoints were used.

The first standalone TS-101 smoke probe returned the exact fields in 987 ms.
The subsequent [paired observations](observations.json) use a different,
publicly generated 20-case corpus and the same dispatcher without fallback.
A cold start means the model was absent from /api/ps, with the daemon and
filesystem cache still warm. A warm start repeats that input immediately with
the model resident. Each sample checks this condition. Queue and active counts
are for this one serial harness at the boundaries of each request. CPU percent
and available bytes use host-wide psutil readings. The runtime reports 2048
context tokens and 452,691,229 bytes assigned to acceleration in the probe.
This allocation overlaps host RAM. Utilization of the accelerator and physical
joules were unavailable.

| Condition | Exact and timely | Median ms | p95 ms | Estimated nUSD / success |
|---|---:|---:|---:|---:|
| Unloaded | 20 / 20 | 455.5 | 460 | 45,560 |
| Resident | 20 / 20 | 158 | 162 | 15,845 |

Model settings are temperature 0, seed 13217, 128 generated tokens maximum,
JSON schema output, single request at a time. Elapsed time is measured client
wall time rounded up to milliseconds. The illustrative rate of 100 nUSD per
millisecond equals USD 0.36 per busy hour. It excludes idle time, hardware
purchase and energy. The 500,000 nUSD reservation covers five seconds at this
rate. Missing invoices remain null. Small repeated examples with explicit
totals and constrained generation give no evidence for production quality,
relative performance of different devices, or a policy change.

## Reproduce

On macOS arm64 with the locked environment, use the following from the project
root. The first block downloads a runtime and the checksum-pinned public model.
It needs about a gigabyte of disk space. The second runs entirely locally and
writes a new observations file in the working copy.

```sh
(
  set -eu
  mkdir -p .tools/ollama
  cd .tools/ollama
  curl -qfsSL --retry 2 -o ollama-darwin.tgz https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-darwin.tgz
  echo '9398294c675959cbe0e01aa87682dc01efd36a38d307eaa7ce1ba4bae040ab3c  ollama-darwin.tgz' | shasum -a 256 -c -
  tar xzf ollama-darwin.tgz
  codesign --verify --strict ./ollama
)
.venv/bin/python scripts/model-fetch.py
```

```sh
.venv/bin/python scripts/model-local.py scripts/local-smoke.py
```

The launcher creates an ephemeral private home, listens on an unused loopback
port and terminates its own daemon on exit. The model stays in the private
checkout-specific local data directory for reuse. The server and offline
benchmark do not start this process. No second revision was present for a
paired model comparison.
