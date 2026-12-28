---
name: tensorshift-hardware
description: Build or review TensorShift hardware profiles, placement rules, memory headroom and energy accounting. Use for R01 sensor validation, heterogeneous routing and joules per timely verified result.
---

# Verify where a request can run and what the meter covers

Use `docs/predictive.md` for the experiment and `docs/contract.md` for access. For a review, inspect existing evidence. For an implementation, use deterministic sensor fixtures as well as available authorized local measurements. Record the evidence level for each device.

## Check eligibility before ranking

- Separate execution class (Apple Silicon accelerator, NVIDIA GPU, CPU or opaque API) from placement (this host, remote host or provider). Record the actual runtime, model revision, context, concurrency and cold or warm state. If execution cannot be confirmed, label the device unknown. A local proxy does not make an upstream model local.
- Apply the stricter privacy policy to every attempt. Under `local_only`, exclude a remote NVIDIA server even if owned by the operator. Require separate authorization and allowlisting for any external route. Test zero external sends when local capacity runs out. An API-only policy must record a denial for private jobs.
- Snapshot queue depth, service time, utilization, memory headroom in bytes, collection time, source, scope and freshness. Track which resources share a pool. Count shared memory once. Keep host RAM and discrete GPU memory constraints distinct. Account for work already admitted without subtracting it twice.
- Model a race for the last usable capacity. Recheck availability before dispatch. A stale or missing reading cannot establish a required hard bound. Disable any optimization depending on an unavailable signal and retain only independently eligible candidates.

## Reconcile energy

1. Pin a measurement interval, clock, meter source, sampling cadence, boundary (whole host, package or GPU), idle treatment and attribution method. Keep measured, estimated, simulated and unavailable values distinct. Do not rank whole-host readings against GPU-only readings.
2. Use a valid energy counter difference or integrate sampled power over elapsed seconds. Check resets, gaps and clock order. For concurrent work, reconcile allocated energy plus unassigned energy to the interval total. Count each shared interval once. When allocation is unsupported, report cohort totals only.
3. Include failed and alternate attempts. Divide attributable cohort joules by timely verified successes. Show coverage, raw totals and the denominator. Zero successes leaves the ratio undefined. Missing API energy stays unknown, confers no ranking advantage and prevents any complete energy comparison. A hard energy cap requires a defensible upper bound before each attempt.
4. Keep observed energy separate from electricity cost, assumed utilization, hardware amortization and provider receipts. Express any modeled local cost in a declared basis and retain the tariff version.

**Fixture.** A constant 30 W over 4 s measures 120 J for the chosen boundary. With two simultaneous attempts and one timely verified success, total gross energy is 120 J and the gross ratio is 120 J per success. Removing the meter should remove the energy claim. Return the eligibility reasons, sensor coverage and reconciled totals.
