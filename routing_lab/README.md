# Routing Lab

Open [index.html](index.html) locally with its neighboring files. Choose a traffic mix, a request group, a minimum timely correctness rate and a maximum all-request p95. The lab finds the lowest simulated price per 1,000 timely, verified answers that meets both targets. Try the [four examples](../README.md#try-the-routing-lab).

Select a row to compare that policy with Reactive. The breakdown follows the cheapest qualifying policy until you select a row. **Reset** restores the initial scenario. The URL fragment keeps the settings on reload in browsers that support local history. Nothing is stored on a server.

## Portable copy

Run from the repository root with Python 3.9 or later. This step uses only the standard library and local files.

```sh
mkdir -p runs
python3 -m routing_lab > runs/routing-lab.html
```

Open the resulting file offline. The bundle contains the styling, exact aggregate data and scripts. Its content security policy restricts execution to those three inline script hashes and blocks network connections. No database, package install, browser extension or API key is needed.

## Reading the comparison

- **Traffic.** Equal mix gives steady, burst and overload equal weight. For 70% burst and 30% overload, enter 0, 70, 30 under **Custom weights** and apply. Weights are proportional integers from 0 to 100. At least one must be positive.
- **Request group.** Choose all, single-item, multi-item or private. Private requests overlap both order types. Each profile is normalized by its total submissions before selecting the group. Sample counts include the original, unweighted requests in profiles with positive weights.
- **Timely and correct.** Divide independently verified responses within ten seconds by all submissions. Denials count as failures. The p95 control filters policies by their recorded all-request latency. It does not redefine the ten-second deadline.
- **Latency.** The 95th percentile is the first millisecond whose cumulative count reaches 95% of the weighted submissions. Zero-duration denials can lower this number. For private traffic the API-only policy denies every request, so p95 is zero and cost per success is undefined.
- **Spend.** The table divides all simulated charges, including paid failures, by timely verified answers and scales to 1,000. The route breakdown uses 1,000 submissions instead. The prices per Mac, GPU and API attempt are $0.001, $0.002 and $0.004. Policies with no successes cannot win. All exact ties qualify together.
- **Export.** CSV contains one row per policy with the source digest, weights, group, targets and results. Rates are fractions. The quality target is a percent. Cost per timely success is in nUSD (a billionth of a dollar) and is blank when undefined. Spend per 1,000 submissions is in simulated USD. Mac, GPU, API and denial shares sum to one before rounding.

This is a descriptive view of the [R04 study](../reports/predictive-v2/report.md) under its [fixed prices, eligibility checks and workload design](../reports/predictive-v2/protocol.md). It cannot predict how a new arrival sequence would change queue dynamics. Only the original study reports paired uncertainty and promotion criteria. The cost gate failed. Nothing here changes the gateway.

## Verification

Run the [locked setup](../CONTRIBUTING.md#local-checks) first. Use Node.js 22+ for the arithmetic tests and an installed Chrome for the optional local browser check.

```sh
.venv/bin/python -m routing_lab.build --check
.venv/bin/python -m pytest -q tests/test_routing_lab.py
node --test routing_lab/metrics.test.cjs
.venv/bin/python -m routing_lab.smoke
```

The [builder](build.py) checks the source hashes against the public inventory, verifies paired traces and matches the archived report before aggregating. It stores counts for each millisecond in 96 histograms. Run without `--check` to regenerate [data.js](data.js). The JavaScript tests compare 128 results including the equal mix and independently sort the original latencies for a custom mixture. The offline browser check exercises both the source page and the portable file at desktop and mobile widths. The [asset scanner](../scripts/check-assets.py) pins the reviewed HTML separately from the original asset inventory.
