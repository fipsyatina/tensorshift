"use strict";

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");
const { gunzipSync } = require("node:zlib");

const totals = require("../reports/predictive-v2/report.json").comparison.totals;
const source = name => readFileSync(join(__dirname, name), "utf8");
const { evaluate, rankPolicies } = runInNewContext(
  `${source("data.js")}\n${source("metrics.js")}
   ({ evaluate: (weights, cohort) => compare(STUDY, weights, cohort), rankPolicies })`
);

function close(actual, expected) {
  assert.ok(Number.isFinite(actual));
  assert.ok(Math.abs(actual - expected) <= 1e-12 * Math.max(1, Math.abs(expected)),
    `got ${actual}, expected ${expected}`);
}

test("all 128 archived profile, policy and cohort combinations match R04", () => {
  const presets = { steady: [1, 0, 0], burst: [0, 1, 0], overload: [0, 0, 1], mix: [1, 1, 1] };
  for (const [profile, weights] of Object.entries(presets)) {
    for (const cohort of ["all", "single", "multi", "private"]) {
      const rows = evaluate(weights, cohort);
      assert.deepEqual(Array.from(rows, r => r.policy).sort(), Object.keys(totals[profile]).sort());
      for (const row of rows) {
        const ref = totals[profile][row.policy][cohort];
        close(row.timely_rate, ref.timely_rate);
        close(row.denial_rate, ref.denial_rate);
        assert.equal(row.p95_ms, ref.p95_ms);
        if (ref.cost_per_timely_nusd === null) assert.equal(row.cost_per_timely_nusd, null);
        else close(row.cost_per_timely_nusd, ref.cost_per_timely_nusd);
        close(row.mac_rate + row.gpu_rate + row.api_rate + row.denial_rate, 1);
        // The archive stores raw counts even for the equal-weight mixture.
        if (profile !== "mix") {
          for (const target of ["mac", "gpu", "api"]) {
            close(row[target + "_rate"], ref[target] / ref.submitted);
          }
          close(row.spend_per_1000_usd, ref.known_nusd / ref.submitted / 1e6);
        }
      }
    }
  }
});

test("API-only refuses every private job, with no price per success", () => {
  const row = evaluate([12, 3, 85], "private").find(r => r.policy === "api_only");
  assert.equal(row.denial_rate, 1);
  assert.equal(row.spend_per_1000_usd, 0);
  assert.equal(row.cost_per_timely_nusd, null);
  assert.equal(row.p95_ms, 0);
});

test("70:30 burst and overload weight the full traffic before filtering multi-item orders", () => {
  const row = evaluate([0, 70, 30], "multi").find(r => r.policy === "v2");
  const a = totals.burst.v2;
  const b = totals.overload.v2;
  // Cross multiplication gives each raw job an exact integer mass.
  const mass = { burst: 7 * b.all.submitted, overload: 3 * a.all.submitted };
  const sum = key => mass.burst * a.multi[key] + mass.overload * b.multi[key];
  const submitted = sum("submitted");
  close(row.timely_rate, sum("timely_verified") / submitted);
  close(row.denial_rate, sum("denied") / submitted);
  close(row.spend_per_1000_usd, sum("known_nusd") / submitted / 1e6);
  close(row.cost_per_timely_nusd, sum("known_nusd") / sum("timely_verified"));
  close(row.gpu_rate, sum("gpu") / submitted);

  // Independent nearest rank on the original samples, including zero-duration refusals.
  const archive = join(__dirname, "../reports/predictive-v2/runs.json.gz");
  const jobs = JSON.parse(gunzipSync(readFileSync(archive)).toString())
    .filter(r => r.policy === "v2" && r.stratum === "multi" && r.profile in mass)
    .flatMap(r => r.elapsed_ms.map(ms => ({ ms, weight: mass[r.profile] })))
    .sort((a, b) => a.ms - b.ms);
  let cumulative = 0;
  const p95 = jobs.find(job => {
    cumulative += job.weight;
    return 20 * cumulative >= 19 * submitted;
  });
  assert.equal(row.p95_ms, p95.ms);
});

test("reject empty, malformed and out-of-range mixtures", () => {
  for (const weights of [[0, 0, 0], [1, 2], [1, 2, 3, 4], [-1, 2, 3],
    [1, 101, 2], [1.5, 2, 3], [1, NaN, 2], ["2", 1, 1]]) {
    assert.throws(() => evaluate(weights, "all"));
  }
  assert.throws(() => evaluate([1, 1, 1], "unknown"));
});

const policies = rows => Array.from(rows, r => r.policy);

test("the cheapest eligible policy meets both limits on the R04 mixture", () => {
  const rows = evaluate([1, 1, 1], "all");
  const { eligible, lowest } = rankPolicies(rows, 94.7, 4770);
  assert.deepEqual(policies(eligible), ["v2", "v1", "new_original"]);
  assert.deepEqual(policies(lowest), ["v2"]);
  const impossible = rankPolicies(rows, 100, 5000);
  assert.equal(impossible.eligible.length, 0);
  assert.equal(impossible.lowest.length, 0);
});

test("all six steady-load ties survive ranking", () => {
  const { lowest } = rankPolicies(evaluate([100, 0, 0], "all"), 96, 1774);
  assert.deepEqual(policies(lowest).sort(),
    ["disabled", "local", "new_original", "reactive", "trend_selective", "v2"]);
});

test("an undefined price never wins, even with no quality floor", () => {
  const { eligible, lowest } = rankPolicies(evaluate([1, 1, 1], "private"), 0, 5000);
  assert.equal(eligible.length, 7);
  assert.ok(!policies(eligible).includes("api_only"));
  assert.ok(lowest.every(row => row.cost_per_timely_nusd > 0));
});

test("both thresholds include equality despite percentage rounding", () => {
  const atLimit = { policy: "test", timely_rate: 0.57, p95_ms: 500, cost_per_timely_nusd: 1 };
  assert.equal(rankPolicies([atLimit], 57, 500).eligible.length, 1);
  const decimal = { ...atLimit, timely_rate: 0.947 };
  assert.equal(rankPolicies([decimal], 94.7, 500).eligible.length, 1);
  assert.equal(rankPolicies([atLimit], 58, 500).eligible.length, 0);
  assert.equal(rankPolicies([atLimit], 57, 499).eligible.length, 0);
});
