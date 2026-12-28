# Predictive, Hardware-Aware LLM Routing

**Research question.** At the same arrivals and under the same constraints, does using a five-minute forecast reduce the cost of a correct answer delivered by its deadline compared with reacting to current conditions? Measure the accuracy of the forecast separately from the value of the decision.

This protocol defines R01–R03 after M09 and before M10. M08 remains the original three-policy benchmark on the orders-v1 split. Keep that experiment intact. Treat new parameters below as proposed fixtures, to be frozen before examining test outcomes. No hardware performance, savings or novelty claims follow from this specification.

## R01 · Observe the execution target

Represent each candidate as a **model revision on a particular execution target**. The same model on two devices may have different limits, queues, runtime settings, quality evidence and energy boundaries.

| Dimension | Fields and interpretation |
|---|---|
| Identity | Stable opaque target ID, backend and model revisions, runtime, precision, context, profile version, cold or warm state |
| Execution | Apple Silicon accelerator, NVIDIA GPU, CPU or opaque API. Record actual execution evidence. A Mac can also execute a CPU-only profile. |
| Placement | This host, operator-approved remote host, or provider API. A proxy inherits its ultimate processing location. Remote NVIDIA is external even if privately owned. |
| Capacity | Queue depth, oldest wait, in-flight jobs, observed completions per second, service-time distribution, resource-specific utilization, available memory in bytes and shared pool ID |
| Observation | UTC event and availability timestamps, actual sampling interval, units, sensor scope, method, availability, staleness and measurement uncertainty |
| Economics | Bounded quote for admission, price version, known receipts, separate local cost model, energy boundary and coverage. Unavailable values stay null. |

Count shared memory once. Keep independent memory pools separate and check each required pool. Account for admitted work that is absent from the sample, avoiding subtraction of already reflected allocations. Serialize the final capacity check for concurrent contenders or use an equivalent capacity lease with a tested recovery path. A prediction cannot create physical capacity.

**Energy.** Prefer a valid cumulative joule-counter difference or integrate sampled power over elapsed seconds. Reject negative intervals, meter resets and gaps beyond the declared limit. Record gross or idle-adjusted scope, cadence, idle treatment, missing intervals and allocation method. Use whole-window cohort energy for overlapping attempts unless an attribution method reconciles allocated plus unassigned joules to the metered total. Include failed work and alternates. A 20 W gross load over 10 seconds consumes 200 J. Two timely verified results and one failure in that interval give 100 J per verified result. An absent meter yields unknown energy.

Only compare energies at matching boundaries and coverage. Separate whole-host Apple Silicon, GPU-only NVIDIA, CPU-package and unknown provider data. Divide a cohort total only by successes from that same cohort. Do not mix measured and modeled values in a ranking. If a soft comparison is incomplete, omit the energy tie-break for the entire comparison and show why. Under a hard energy cap, require and reserve a defensible upper bound for each attempt, including any alternate, or reject it. A point estimate is insufficient.

## R02 · Forecast before acting

At issue time `t` freeze the information available to the policy. Define the window as `(t, t + 300 s]`. The 300-second horizon never extends the 10-second job deadline. Choose the forecast cadence, maximum signal age, mandatory inputs, minimum coverage, thresholds and scoring rules on calibration and validation data. Log a reason for abstention.

| Target | Prediction and matching observation |
|---|---|
| Overload | Peak queue depth, queue threshold crossing and time to first crossing. Also record realized deadline misses. Define threshold and persistence per profile. |
| Memory | Minimum headroom in bytes per required pool, a breach of the safe floor and estimated time to first breach. No crossing and no observation are different states. |
| Spend | Sum of nUSD charges attributable to attempts dispatched within the window, including failures and alternates under the stated allocation assumption. Attribute by dispatch time, even if settled later. Report unresolved totals as incomplete. |
| Service | Predicted service plus waiting time relative to remaining job time. Track error and on-time delivery separately from task correctness. |

Start with a persistence forecast for queue and memory and a recent spending rate times 300 seconds. Challenge it with a trailing consumption or arrival trend, exponential smoothing or another simple causal rule. Include service completions when projecting queue growth and use bounded inputs. Use heavier models only if forward validation warrants their maintenance cost. Evaluate a forecast against persistence and a forecasting router against the reactive router. These are different comparisons.

### Store four linked records

1. **Observation** carries `observed_at` and `available_at`. Require both at or before the decision cutoff. Preserve immutable versioned features so a delayed sample cannot rewrite a decision.
2. **Forecast** carries `forecast_id`, issue and horizon timestamps, target and pool IDs, feature snapshot, versioned estimator, assumed routing policy and workload allocation, price and thresholds, estimates and validity. Append before a decision can cite it.
3. **Decision** links request and attempt IDs to the profile, forecast and stable reason codes. Record the served route and any passive proposal separately. Capture changes to allocation, including interventions by earlier jobs affecting the same pool.
4. **Outcome** joins a forecast to mature observations by target, time, versions and compatible assumptions. Keep observed values, coverage, intervention flag, comparison eligibility and error per target. Separate pending settlement and missing observations. Append any later correction with its reason. Repeated reconciliation must be idempotent.

No payload, token, raw machine identifier or arbitrary URL belongs in these records. Keep high-cardinality IDs in protected records. An unavailable forecast disables the forecast-dependent optimization. Accounting and routing hard limits remain in force.

### Verify with a clock-controlled fixture

At 12:00 UTC, forecast a peak queue of 8, minimum headroom of 1.5 GiB and spend of 12,000,000 nUSD. At 12:05, suppose matching observations are 10, 1 GiB and 15,000,000 nUSD. Absolute errors for this window are 2, 0.5 GiB and 3,000,000 nUSD. Change a 12:01 event or deliver an 11:59 observation late at 12:02. The 12:00 prediction must stay byte-for-byte unchanged after removing volatile IDs.

In another fixture, divert traffic at 12:02. Log the resulting queue, memory and spend. Exclude affected targets from unchanged-allocation accuracy and count them in intervention coverage. A quiet queue after a diversion is neither proof of prevention nor a demonstrated false alarm. Prefer passive shadow windows for unaltered forecast validation. Preserve actual jobs for policy evaluation.

### Score the forecasts

Use chronological calibration, validation and untouched later test periods. Drop training or validation windows whose outcome reaches into the next period. Fit transformations using only prior data and labels available by the fitting cutoff. Use rolling origins. Do not admit late outcomes retroactively into earlier training. Freeze choices before opening the test period.

Report scheduled, issued, mature, comparable, missing and intervened windows for each target. For comparable windows, show mean absolute error in natural units, signed bias, and error against persistence. For breaches show TP, FP, FN, TN, precision, recall, false alerts among alerts, false positive rate among negatives and observed lead time to matched events. Declare whether counts use windows or distinct episodes. For crossing-time error use matched events only and show misses. Undefined denominators stay undefined. A model that declines hard cases must disclose coverage.

## R03 · Choose and test the route

### Common decision procedure

1. Resolve the stricter operator and request permissions. Filter all strategies by task, privacy, allowlist, calibrated quality, context, current capacity, remaining time and defensible cost bounds. Reapply these checks before any allowed alternate. The API-only arm abstains on private traffic. Real remote endpoints remain disabled unless separately authorized. An emulated external candidate carries external placement semantics even on a loopback test server.
2. For the reactive and predictive arms, use the same predeclared current-state waiting-time and resource guards. Only the predictive arm adds the valid forecast. When a projected queue or memory limit will be crossed, consider directing **new** work away from the affected target. Never migrate, duplicate or retry existing work on a forecast. Assess projected cost under the intended allocation against the agreed spending plan. Current atomic caps always decide admission.
3. Among comparable survivors, rank by expected all-attempt cost per timely verified result for the task and hardware stratum. Derive scores from compatible earlier measurements under the same attempt rules. Keep fitted estimates separate from reported experimental outcomes. Use comparable energy per timely success as a secondary criterion, then latency and stable target ID. If prices or evidence are incompatible, use the eligible accepted baseline or abstain. Never favor a missing cost or energy reading.
4. Freeze entry and recovery thresholds and a minimum dwell time to limit oscillation. Hard exclusions always override dwell time. Without a fresh valid forecast use the same eligible reactive decision. Without valid mandatory inputs fall back only to an independently safe admitted route, otherwise abstain. Recheck capacity and reserve before sending. Log the forecast reference and any fallback reason.
5. The common dispatcher retains the original two-attempt ceiling, per-call timeouts and ambiguity rules. A forecast breach is never a fallback trigger. In shadow mode, log a proposal without a reservation, additional inference, delayed delivery or change to the served response.

### Demonstration

Use a synthetic trace with 78% accelerator utilization on a MacBook, an increasing queue, a five-minute memory or waiting-time warning, an eligible remote NVIDIA profile and a faster but costlier API. Utilization alone cannot trigger a switch. Under `local_only`, consider an eligible on-device CPU or accelerator or return a reasoned denial. Under the emulated allowed profile, route the next job to the GPU only when admission, quality, latency and the predeclared ranking justify it. Repeat with a stale forecast, a missing energy bound under a hard cap, and no fit. Verify external network call count is zero throughout the local demonstration.

### Paired workload experiment

Use four policies, `local`, `api_only`, `reactive` and `predictive`, on three profiles, steady traffic, a short burst and sustained overload. These yield **12 combinations per independent repeat**. Only the forecast may differ between the reactive and predictive decision rules. All arms retain the same privacy, validation, budget, deadline and failure rules. Freeze an actionable workload manifest with relative arrival times, task IDs, seeds, profile rates and duration, warm-up, concurrency, starting caches, initial budgets, price basis, telemetry sampling, external eligibility mix and measurement boundaries. Allow full windows to mature.

Use fresh chronological test traces. If M08 outcomes informed design, generate independently held-out orders for this comparison. At equal relative timestamps submit the same offered work regardless of each arm's response speed. Allow the queues to evolve independently. Reset state, rotate execution order and isolate keys by run, arm and case. A rejected job still belongs to the workload.

Begin with passive decisions and offline replay. Run each eligible arm separately to measure outcomes. Never substitute unobserved alternative costs or times. Distinguish simulation, loopback emulation, real local inference and real remote evidence in every report. Synthetic monetary assumptions must cover all arms on a common basis. Show actual invoices, local cost estimates and synthetic totals separately.

### Decide what the experiment supports

- Report per profile, task stratum and prespecified workload mix. Count all jobs, denials, attempts, late results, verification coverage, unknown charges, p95 from admission through terminal state, timely verified successes divided by all submissions, and all-attempt cost divided by timely verified successes. Count at most one success per logical job. Add energy per success with its scope, coverage, switching frequency, forecast errors and false alarms.
- Pair entire independent repetitions within each profile. Preserve their queue histories and policy results. For a prespecified mixture, aggregate counts and costs with fixed weights before dividing. Resample pairs of whole runs within profile, using a fixed seed and 2,000 replicates as a starting protocol. Report paired 95% intervals. Never resample individual dependent requests as if independent. Insufficient independent repeats, zero success or incomplete cost evidence make the comparison inconclusive.
- Proposed gates mirror M08 with **reactive** as reference. Require complete outcomes and spend, no locality or hard cap violations, at least 90% timely verified success per declared stratum, overall paired lower success difference of at least −2 percentage points, p95 no more than 10 s and 1.20 times reactive, and an upper paired bound below zero for predictive minus reactive cost per timely success. Freeze a denial-rate guard before test, for example no increase relative to reactive. Disclose regressions by profile. Report energy savings only for comparable data.
- Keep the simpler accepted policy on negative, unsafe or inconclusive evidence. Release readiness requires an honest reproducible evaluation regardless of which policy won. Keep manual rollback working. A broader infrastructure simulator and automatic rollback are secondary options. A real traffic change requires matching calibration, shadow evidence, operator approval, a limited rollout and rollback drills.

Save a versioned protocol, workload generator and manifest, protected evidence references, reconciled cohort tables, per-target coverage, comparison script, commands and an explicit negative or positive decision in `reports/predictive-v1/`. Document hardware limitations. The local release requires at least one measured local resource path and reproducible controlled comparisons. It does not require purchasing a GPU, a metered API call or privileged sensor access.
