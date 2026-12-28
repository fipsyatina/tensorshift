---
name: tensorshift-routing
description: Implement or test TensorShift fixed, cheapest and adaptive decisions, Wilson eligibility, passive shadow, failover limits and snapshot rollback.
---

# Explain the route before judging the outcome

Use `docs/routing.md` for scoring and `docs/contract.md` for failures. Test the pure decision function with immutable inputs and test the dispatcher separately with a controllable clock, call spy and recorded holds.

## Choose a primary

- Construct the snapshot from information available at selection time. Keep hidden answers and eventual outcomes outside this boundary. Apply task permission, privacy, placement, capability, context, readiness, remaining time and bounded cost checks first. Record stable exclusion codes.
- Fixed selects B if eligible and otherwise abstains. Cheapest compares quotes for the same maximum output, then stable ID. A blocked primary is a selection outcome. A fallback follows an actual eligible attempt.
- Adaptive uses matched first attempts under compatible versions. For an unknown stratum or fewer than 100 matched cases, use eligible fixed B alone or abstain. A candidate with sufficient evidence of poor quality stays excluded. If all adequately observed candidates fail, abstain.
- At 100 matched cases per candidate and stratum, compare the unrounded one-sided 95% Wilson lower bound with 0.90. Use `z = 1.6448536269514722` and the formula in `docs/routing.md`. Rank survivors by all calibration first-attempt spend per verified first-attempt success, then lower p95, then ID. Incomplete evidence cannot update the accepted snapshot.

## Count the actual sends

Give the whole request 10 s and each call at most 5 s clipped to the remaining deadline. The synthetic request cap is 20,000,000 nUSD. Disable adapter, SDK and proxy retries. Restrict any second attempt to a different backend and reapply all filters and policy-specific quality rules before reserving again.

| Injected event | Expected result |
|---|---|
| A fails before sending, with proof | At most one eligible alternate if policy permits. Release only confirmed unused funds. |
| A returns a complete buffered extraction with a bad schema | Count the charge. B may run if eligible. Under a 12,000,000 nUSD cap, deny B after a 3,000,000 nUSD A. |
| HTTP 429 or 5xx without proof of non-dispatch, lost reply, cancellation, deadline, partial client output | No switch. Reconcile any uncertain billing. |
| Valid structure but wrong amount | No retry on a hidden verdict. The verifier records failure. |
| Adaptive cold start | No alternate even if B fails. |
| Second attempt fails | Stop and expose both attempts. |

Exercise `cold_start_99`, `wilson_boundary` (94 fails, 95 passes), 96 versus 99 at mock prices, a forbidden B, ties, `ambiguous_timeout`, `no_switch_after_output` and `shadow_is_passive`. Compare proposed and served routes. Shadow must add zero sends and change neither response nor spend. Roll back to the pinned prior snapshot and repeat a hard-filter denial. Return reasons, versions, scores, exact call count and outstanding holds.

## Forecast-driven selection in R03

Use `docs/predictive.md` for the separate four-arm study. First reproduce the reactive decision with current resource guards. Then supply a fresh forecast on the same inputs. Inject rising queue pressure with 78% accelerator utilization, a private job, an eligible emulated GPU, a stale forecast and a missing hard energy bound in separate cases. Confirm every exclusion, entry and recovery threshold, dwell time and tie-break. Under incomplete soft energy coverage drop the tie-break for the comparison. A stale prediction restores eligible reactive behavior. Verify changing the forecast cannot migrate work, spend on shadow, extend a deadline or authorize an alternate.

## R05 bounded allocation

Use `./scripts/with-uv run --frozen python -m pytest -q tests/test_r05_allocation*.py` and the [allocation protocol](../../../reports/r05/allocation/protocol.md). Verify zero-wait parity and timer expiry without another arrival. Recheck each actual unsent identity on scratch queues, including privacy, hard bounds and time since arrival. Reject a failed permutation as a whole. Compare actual charges, denials, target order, start and completion times, and private outcomes on every same-wait pair. Distinguish necessary GPU slots from forecast diversions and report single-item losses. Preserve separate forecast and exchange switches.
