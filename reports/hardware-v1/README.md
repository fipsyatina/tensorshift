# R01 execution and resource evidence

[Structured matrix](matrix.json) and [M09 source observations](../local-smoke/observations.json).
The profile identifies the actual execution boundary. An operator-owned GPU on
another host is external. No emulator sends a request outside the process.

| Target and placement | Measured | Modeled or emulated | Unknown |
|---|---|---|---|
| Apple M6 on this host | Local Qwen2.5 0.5B Q4_K_M under Ollama 0.40.26. 40 serial deliveries and 80 resource samples. Runtime context 2,048 tokens. | Busy-time estimate, 100 nUSD/ms. Separate deterministic Apple profile in placement tests. | GPU occupancy, per-kernel execution, joules, invoice, calibrated production quality |
| CPU on this host | Host-wide CPU readings around the local run | CPU-only routing and the same unified pool as the Apple fixture | CPU-only model duration, utilization attributable to inference, package energy |
| NVIDIA on a remote host | None | Independent host RAM and VRAM requirements, logical external destination, availability and queue | Hardware execution, runtime, invoices and GPU meter |
| Provider API | None | Opaque upstream, logical external destination, synthetic quote and service | Physical processing device, power, memory and invoice |

## Local trace

2026-12-28 UTC. The Mac run took 12.379 s between the first and last sample,
including unload gaps. The rate of 3.23 completed jobs/s describes this serial
schedule. The median interval between samples was 156 ms. Intervals were
irregular because samples bracketed each call. Every sample recorded a UTC event
time, availability time, host CPU utilization and host available memory. The
maximum observed collection delay was 27.2 microseconds. The 50% peak host CPU
reading is sensitive to very short sampling intervals. The queue, active count
and waiting time were zero at the harness boundaries. The actual calls ran one
at a time. No inference about queue saturation follows from these readings.

Host memory is one shared 25,769,803,776-byte pool. Minimum reported available
memory was 6,782,582,784 bytes. Ollama reported 452,691,229 acceleration bytes.
These are part of the shared pool. The report never adds them to RAM or subtracts
them from an already observed free-memory sample. Memory availability has
80/80 sample coverage. No calibrated energy meter was available. Physical
joules stay null with zero coverage.

The local cost estimate includes all forty calls. Twenty unloaded and twenty
resident calls each produced twenty timely verified answers. At the stated
modeled rate they cost 45,560 and 15,845 nUSD per success respectively. These
are single-device observations on repeated simple inputs. Cross-device behavior
and placement decisions in the matrix come solely from isolated fixtures.

## Mechanical checks

Run these commands in the repository root with the locked environment. The
matrix command reads the local smoke trace and writes the derived matrix.
Rebuild it after separately collecting a fresh trace. The tests use a private
PostgreSQL database, no network providers and no privileged sensors.

```sh
.venv/bin/python -m tensorshift.hardware.evidence
.venv/bin/python scripts/postgres.py run -- .venv/bin/pytest -q tests/test_hardware*.py --tb=short
.venv/bin/mypy src/tensorshift/hardware
```

- TS-061 and TS-065 cover four emulated target classes. An allowlisted logical
  remote host and API both fail under local-only privacy. Explicit operator
  permission and the allowlist are separate requirements. Missing current
  quality evidence prevents treating a small smoke run as a routing policy.
- TS-062 checks timestamps, availability, stale samples, missing values, context,
  latency and discrete memory. Two independent PostgreSQL pools contest one
  remaining shared-memory allocation. The resource lease and money journal
  have separate responsibilities. Resource leases are exercised in research
  checks. The fixed mock service uses the money journal alone. The lease guard
  serializes on a transaction-scoped lock and rechecks before dispatch.
  Reflected lease IDs prevent double subtraction. Recover an abandoned reserved
  lease under lock. A running lease stays uncertain until independently
  confirmed stopped. The simulator uses a separate single-threaded clock.
- TS-063 and TS-064 use synthetic one-second power and cumulative samples. A
  20 W gross host interval lasting 10 s gives 200 J. The same interval covers
  three jobs, four attempts including one alternate and two timely successes,
  hence 100 J per success. Explicit 75% attribution assigns 150 J and leaves
  50 J unassigned. A counter reset or missing interval removes the overall
  estimate. A hard energy cap reserves conservative bounds across both attempts.
  An incompatible scope or absent meter removes the entire soft comparison.
