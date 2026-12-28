# TensorShift routing and evaluation

This appendix specifies a testable first policy for the `tensorshift` package and CLI. Its decisions depend on observed task quality and request constraints. Start with two mock backends. Add Ollama and an optional OpenAI-compatible endpoint only after the mock experiment reproduces from a clean checkout. All values below are proposed experiment settings or arithmetic fixtures.

## What counts as a successful order

Generate 500 synthetic orders with a fixed seed and a versioned generator. Use two equally sized strata, single-item and multi-item. Each has 100 calibration, 50 validation and 100 held-out test cases. Keep variants of an order in one partition, reject duplicate inputs across partitions and freeze the split manifest. Trusted request metadata supplies the stratum before dispatch. The router and model never see expected answers.

The evaluator checks each response in order.

1. **Delivery.** Require a complete response before the deadline. Record timeouts, transport failures and provider errors separately.
2. **Schema.** Parse exactly one JSON object. Reject duplicate keys, extra fields, missing fields and incorrect types. Require a nonempty string `order_id`, a nonnegative integer `total_cents` excluding booleans, and a three-letter uppercase string `currency`.
3. **Meaning.** Compare all three fields to the generator's hidden answer. A valid object containing 1499 instead of 1599 fails this check even with HTTP 200.

Only a timely, correct final answer earns one verified success per `request_id`. Record every backend invocation under a distinct `attempt_id`. Store the winning attempt when known. A late label attaches to that attempt once, even if delivered twice. Unknown outcomes stay unverified. Report label coverage and keep incomplete cohorts out of policy updates. Never use a hidden answer to trigger another call.

## How a request gets routed

Build an immutable calibration snapshot by calling each backend once per calibration case with fallback disabled. Include all first-attempt failures. Group by stratum, backend, `model_revision`, input parser version, prompt template, decoding settings, `dataset_version` and `validator_version`. Pin `price_version` and the currency basis. Refresh the snapshot through a new paired run when model behavior or validation changes. A price update can revalue recorded usage if complete. Publish a new `policy_version` for every promoted snapshot or rule change.

**Hard filters apply to every strategy.** Remove candidates that violate data locality or permissions, lack the required capability or context capacity, are unavailable, or exceed the remaining time or cost allowance. Reserve the maximum charge before dispatch using bounded input and output sizes. Treat unknown upper bounds as ineligible under a hard cap. Return a reason when no candidate qualifies. A local-only job must stay local even during an outage.

| Strategy | Primary selection |
| --- | --- |
| `fixed` | Use the configured baseline, initially `mock-b`. If blocked, abstain and record the reason. |
| `cheapest` | Minimize the quoted price for the request at a common output allowance. Resolve ties by backend ID. |
| `adaptive` | Screen for reliability, then minimize calibration spend per verified first-attempt success. Break ties by lower p95 latency, then backend ID. |

For `adaptive`, require 100 distinct matched calibration cases per candidate and stratum. With sparse evidence or an unknown stratum, use the fixed baseline if it clears the hard filters. Otherwise abstain. A backend with sufficient evidence of poor quality cannot reenter through the cold-start rule.

For each calibrated candidate let `n` count all cases and `p` equal verified successes divided by `n`. Require the one-sided 95% Wilson lower bound to reach 0.90. Use full precision for comparisons. This is a conservative screening heuristic for the synthetic population. Correlated cases, tuning and live workload changes limit what it says about future reliability. [NIST describes the Wilson interval and one-sided bounds.](https://www.itl.nist.gov/div898/handbook/prc/section2/prc241.htm)

```text
z = 1.6448536269514722
lower = (p + z²/(2n) − z × sqrt((p(1−p) + z²/(4n))/n)) / (1 + z²/n)
```

In the single-item calibration fixture, `mock-a` passes 96/100 and `mock-b` passes 99/100. Lower bounds round to 0.9138 and 0.9564. At $0.003 and $0.010 per call respectively, scores are $0.300/96 and $1.000/99. Both qualify and A wins. At 94/100 in a different stratum, A misses the floor and B wins if eligible.

## Failures and accounting

Allow two total calls to distinct backends. Disable automatic provider and SDK retries. Mock defaults are a 10-second shared deadline, up to 5 seconds per call and $0.020 per job. Before any client output, allow one alternate only on a confirmed pre-dispatch failure or a schema mismatch in a complete buffered response. Recheck hard filters, reservations and applicable quality rules. Stop on ambiguous delivery, a post-dispatch timeout, cancellation, invalid input, authorization errors or any emitted output. No alternate is available during adaptive cold start. Keep unsettled charges reserved until reconciled.

Report verified successes divided by **all submitted jobs** on fully labeled experiments, including rejected jobs and final failures in the denominator. Report p95 end-to-end time from admission to terminal state across all jobs using nearest rank. Show rejections, fallback frequency and successful-job p95 separately.

```text
cost per accepted task = sum(charges across all attempts) / verified successful jobs
```

Use integer USD nanodollars for stored charges. Include failed calls and fallbacks. Zero successes makes the ratio undefined. Unknown billing makes it incomplete. Separate quoted estimates, observed provider charges and modeled local compute costs. Publish local runtime alongside the cost assumptions.

**Accounting fixture.** On a separate 100-order mock test slice, suppose A fails schema validation four times, B once, with one failure in common. Assume both qualify, all failures occur before client output and each retry fits the limits. A-first uses 104 calls, accepts 99 and costs $0.340/99 ≈ $0.00343 per success. B-first uses 101 calls, accepts 99 and costs $1.003/99 ≈ $0.01013. These numbers test arithmetic only.

## Backtest, shadow and release

Use `tensorshift bench` to collect paired observations with identical cases, settings and caps. Counterbalance endpoint order and log the seed. Tune on validation, freeze the policy, then open the test set once. Every strategy gets the same cases and failure rules. Compare by stratum and overall. Record sample counts, paired differences and the full cost of collecting evidence separately from policy costs.

`tensorshift replay` makes no network calls. Reconstruct decisions from timestamps, versioned snapshots, synthetic case metadata, eligibility and recorded attempt events. With paired observations, label alternative paths as counterfactual estimates. A direct call cannot establish how that endpoint would behave after another provider returned invalid JSON. Missing observations remain unknown. Report replay coverage. Never claim savings from simulated or unobserved outcomes. For measured comparisons run each frozen strategy independently on the same held-out inputs, alternating execution order and recording actual fallback paths.

In shadow mode, log the proposed route while the baseline serves the request. Make no extra calls by default. Inspect disagreements and constraint violations with `tensorshift explain <request_id>`, which prints version IDs, eligibility reasons, bounds, scores, attempts and final verification state without prompt contents. Promote manually to limited traffic only after paired validation and held-out verification meet predeclared quality, latency and budget thresholds. Revert to the previous snapshot on regression. Keep hard filters active during rollback.

## Named acceptance tests

| Test | Required observation |
| --- | --- |
| `wrong_total_http_200` | Schema passes, semantic check fails, no hidden-label retry. |
| `cold_start_99` | At 99 matched cases use eligible B. A prohibited B yields abstention. |
| `wilson_boundary` | At 100 cases, 94 successes fail the screen and 95 pass. |
| `fallback_accounting` | The fixture reproduces both totals including the double failure. |
| `no_switch_after_output` | A disconnect after the first client byte creates no second call. |
| `ambiguous_timeout` | A timeout after dispatch preserves the hold and never switches. |
| `replay_gap` | Missing alternate observations produce unknown outcomes and no savings claim. |
| `duplicate_label` | Replayed feedback never increases the success count. |
| `shadow_is_passive` | Shadow scoring adds zero backend calls and leaves the served result unchanged. |

## Predictive extension after M09

The fixed, cheapest and adaptive policies above form the original M08 benchmark. Keep its artifacts and baseline unchanged. Use `docs/predictive.md` for an additional workload comparison with local, API-only, reactive and predictive arms. Only the last arm can use the five-minute forecast. Measure hardware and quality at the correct model and runtime revision. Do not mix the two experiment denominators.

Keep the decision function pure. Feed it immutable pre-decision resource features and optional forecasts. Do not give it sensor readers, future schedules, test labels or post-decision measurements. Recheck present eligibility and reserve outside scoring. A stale prediction selects the eligible reactive path. A predicted breach can change where new work goes without authorizing another attempt.

| Additional acceptance case | Required observation |
|---|---|
| `private_remote_gpu` | External GPU and API remain excluded at 78% utilization and under projected overload. |
| `shared_meter` | Concurrent jobs count one measured interval, including failed work. |
| `unknown_energy_limit` | An unknown upper bound cannot satisfy a hard energy cap. |
| `late_sample` | A sample arriving after issue time cannot change the prior forecast. |
| `intervened_window` | Realized costs remain counted while a changed load is flagged separately for accuracy. |
| `stale_reactive` | With a stale forecast and valid current measurements the same eligible reactive decision is returned. |
| `paired_arrivals` | Four arms receive each of three identical offered traces per repeat with isolated state. |
