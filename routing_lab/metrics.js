"use strict";

// R04 gives each profile a fixed submission mass BEFORE selecting a cohort.
// Scale to whole jobs so a percentile exactly on a bin boundary stays there.
function gcd(a, b) {
  while (b) [a, b] = [b, a % b];
  return a;
}

function compare(study, weights, cohort) {
  const profiles = ["steady", "burst", "overload"];
  if (!Array.isArray(weights) || weights.length !== profiles.length ||
      !profiles.every((_, i) => Number.isInteger(weights[i]) && weights[i] >= 0 && weights[i] <= 100) ||
      !weights.some(Boolean) || !["all", "single", "multi", "private"].includes(cohort)) {
    throw new RangeError("Invalid workload or request group");
  }
  const groups = profiles.map(p => study.profiles[p]);
  const sizes = groups.map(group => group.reactive.all.submitted);
  const base = sizes.reduce((n, size) => n / gcd(n, size) * size, 1);
  const factors = sizes.map((n, i) => (base / n) * weights[i]);
  if (!Number.isSafeInteger(base * weights.reduce((a, b) => a + b) * 20)) {
    throw new RangeError("Workload exceeds exact percentile range");
  }

  return Object.keys(groups[0]).map(policy => {
    const rows = groups.map(group => group[policy][cohort]);
    const sum = key => rows.reduce((acc, r, i) => acc + factors[i] * r[key], 0);
    const jobs = sum("submitted");
    const timely = sum("timely_verified");
    // All R04 receipts are multiples of a million nUSD. Rescale before
    // weighting to keep the intermediate integer sum exactly representable.
    const spend = rows.reduce((acc, r, i) => acc + factors[i] * (r.known_nusd / 1e6), 0);
    const elapsed = new Float64Array(Math.max(...rows.map(r => r.elapsed_ms.length)));
    rows.forEach((row, i) => {
      if (!factors[i]) return;
      row.elapsed_ms.forEach((count, ms) => { elapsed[ms] += count * factors[i]; });
    });
    let rank = Math.ceil(19 * jobs / 20);
    const p95 = elapsed.findIndex(count => (rank -= count) <= 0);
    if (!jobs || p95 < 0) throw new RangeError("Incomplete latency data");

    return {
      policy,
      timely_rate: timely / jobs,
      denial_rate: sum("denied") / jobs,
      cost_per_timely_nusd: timely ? spend / timely * 1e6 : null,
      p95_ms: p95,
      spend_per_1000_usd: spend / jobs,
      mac_rate: sum("mac") / jobs,
      gpu_rate: sum("gpu") / jobs,
      api_rate: sum("api") / jobs,
    };
  });
}

// Never rank an undefined ratio as free. Preserve equal-cost ties.
function rankPolicies(rows, minPercent, maxMs) {
  // The slider admits tenths of a percent. Convert once via integer tenths.
  const floor = Math.round(minPercent * 10) / 1000;
  const sorted = rows.map(row => {
    const misses = [];
    if (row.cost_per_timely_nusd === null) misses.push("No successes");
    else if (row.timely_rate < floor) misses.push("Quality");
    if (row.p95_ms > maxMs) misses.push("Latency");
    return { ...row, misses };
  }).sort((a, b) => (a.cost_per_timely_nusd ?? Infinity) - (b.cost_per_timely_nusd ?? Infinity)
    || a.policy.localeCompare(b.policy, "en"));
  const eligible = sorted.filter(r => !r.misses.length);
  const lowest = eligible.filter(r => r.cost_per_timely_nusd === eligible[0].cost_per_timely_nusd);
  return { sorted, eligible, lowest };
}
