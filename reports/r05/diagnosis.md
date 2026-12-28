# TS-081 · What the archived R04 events can resolve

**No public multi-item partner arrived on the same millisecond as a public single-item GPU slot in either arm.** At the old prices, even pairing every v2 single-item GPU slot perfectly would recover roughly one eighth of the quality gap needed for cost parity. Bounded waiting can test whether exchanges are practical. Under the original error model there is little room for them to erase the v2 premium.

## Read-only reconstruction

From the repository root, use a previously verified R04 final. If missing, regenerate it with `./scripts/with-uv run --frozen python -m tensorshift.research_v2 final --output runs/r04-audit-new` and add `--logs runs/r04-audit-new` before the pipe.

```sh
./scripts/with-uv run --frozen python -m research.r05.diagnosis | cmp - reports/r05/diagnosis.json
```

[Audit code](../../research/r05/diagnosis.py) checks the source, both manifest pins, all ten deterministic outputs, forecast inputs and local measurement digests before counting. It reads jobs against ordered arrivals, skips the entire shadow block, checks every price, remaining balance, placement and terminal duration, and computes ratios and weighted quantiles independently. The [full results](diagnosis.json) include one record per episode per estimator. The [initial inventory](protected.sha256) covers the checkout's existing evidence, separate from the study manifests.

## Reconciled economics

Each of 36 complete histories feeds eight arms. Each arm saw 47,242 offers, including refusals. The 377,936 submissions include 355,894 paid attempts, 10,876 paid failures and 22,042 refusals. Their total simulated charge is 526,338,000,000 nUSD. Aggregate counts within each profile, divide by that profile's number of offers, and average equally over profiles before dividing spend by success. For p95 assign every latency, including zero on refusal, mass 1/(3 × profile offers) and take the first value reaching 0.95.

| Policy | Timely correct, raw | Weighted rate | All-job p95 ms | Simulated nUSD / timely success |
|---|---:|---:|---:|---:|
| Reactive | 44,303 | 94.188% | 4,849 | 1,141,235 |
| Trend + original | 45,517 | 96.352% | 3,709 | 1,319,122 |
| Flow + original | 45,691 | 96.611% | 2,419 | 1,359,745 |
| Trend + selective | 44,527 | 94.577% | 4,797 | 1,145,084 |
| Selective disabled | 44,320 | 94.226% | 4,845 | 1,141,628 |
| Flow + selective v2 | 44,615 | 94.710% | 4,770 | 1,146,218 |
| Local | 38,790 | 84.322% | 4,849 | 1,036,421 |
| API only | 37,255 | 78.859% | 259 | 4,060,104 |

V2 spent 52,075 million nUSD versus 51,438 million. Nine fewer Mac sends and 323 more GPU sends cost an additional 637 million. Of 312 net additional timely successes, 297 were private. The weighted cost premium was **4,983 nUSD (+0.44%)**. V2's 1,502 discretionary moves use its own contemporaneous queue as reference. Comparing paid GPU attempts across independently evolving arms gives 5,940 versus 5,617. R04 demonstrated no savings over Reactive.

## Exact-millisecond funnel

Group only by arm, trace and millisecond. Pair each qualifying slot once with one distinct public multi-item Mac order, respecting the original positions. Privacy excludes private partners. At identical arrival times both identity classes have the same limits and both pass the archived quality screen. The historical controller had no exchange step.

| Policy and profile | Offers | GPU | Necessary | Rejected GPU multi | Public GPU single | Co-present public Mac multi | Feasible pairs | Swaps | Changed verdicts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Reactive steady | 10,710 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Reactive burst | 14,936 | 2,004 | 2,004 | 993 | 1,011 | 0 | 0 | 0 | 0 |
| Reactive overload | 21,596 | 3,613 | 3,613 | 1,770 | 1,843 | 0 | 0 | 0 | 0 |
| v2 steady | 10,710 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v2 burst | 14,936 | 2,069 | 1,768 | 1,018 | 1,051 | 0 | 0 | 0 | 0 |
| v2 overload | 21,596 | 3,871 | 2,670 | 1,904 | 1,967 | 0 | 0 | 0 | 0 |

All 2,854 and 3,018 single-item opportunities respectively lacked a partner. There were no private GPU placements. With unchanged deadlines and independent shared per-job draws, each multi gains 0.02 in expectation and each single loses 0.01. Relaxing co-presence entirely gives 28.54 and 30.18 expected **raw** extra successes. The equal-weight gain in percentage points is the average of public GPU singles divided by all offers within each profile, because 100 × 0.01 = 1.

| Conditional diagnostic | Reactive | v2 |
|---|---:|---:|
| Perfect partners for all public GPU singles | +0.0510 pp | +0.0538 pp |
| Conditional standard deviation | 0.0167 pp | 0.0171 pp |
| Even counting every GPU slot as a single | +0.1005 pp | +0.1059 pp |

The SD assumes fixed opportunity counts and independent disjoint pairs, with variance 0.02 × 0.98 + 0.01 × 0.99 per pair and squared profile weights. It omits queue and parameter uncertainty. The relaxation is an optimistic model expectation, never an observed saving or a bound on a random realization. At v2 spend the extra timely rate needed is 100 × (v2 spend per offer / Reactive cost per success − v2 timely rate) = **0.4135 pp**. Waiting can itself change admission and latency. R05 must compare both equal-wait schedules and the full policy against immediate Reactive.

## Warning, timing and reaction

Rebuild Mac waiting counts from passive grid signals and crossings from the immutable issuance log. Require four clear samples then at least eight waiting. At clear origins 60–600 s, match to the earliest onset 30–300 s ahead. Record the first match permanently. For reaction, separately look for the first positive forecast at or within 60 s after onset, through the last primary origin. Only 38 of 67 eligible episodes still had a primary issue available at onset.

| Model | Advance hits | Outside burst stress | Stress hits (720,750] s | Accurate within 30 s, all | Accurate stress | False clusters | Positive at onset / by +60 s |
|---|---:|---:|---:|---:|---:|---:|---:|
| Persistence | 0/67 | 0/56 | 0/11 | 0/67 | 0/11 | 0 | 38/38 · 38/38 |
| Trend | 36/67 | 35/56 | 1/11 | 9/67 | 0/11 | 20 | 38/38 · 38/38 |
| Flow | 40/67 | 35/56 | 5/11 | 4/67 | 0/11 | 13 | 36/38 · 38/38 |

All four additional broad matches came from the fixed stress interval, with no accurately timed stress match. A paired intervention and placebo can check whether earlier observations contain any information and whether a ramp leaves time for action. A pre-change difference between identical prefixes would invalidate that design.

The separate [physical Qwen measurement](../forecast-v2/local/README.md) had 130/130 timely successes in 600.004 s, 121 grid samples and 130 extra samples. It was light load. It establishes neither overload performance nor GPU economics. Joules and invoices remain unknown.
