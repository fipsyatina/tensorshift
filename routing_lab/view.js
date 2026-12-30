"use strict";

const byId = id => document.getElementById(id);
const names = {
  reactive: ["Reactive", "Uses current queue and capacity readings without a forecast."],
  v1: ["Predictive v1", "The original controller reacts to a five-minute trend forecast."],
  new_original: ["Flow + original", "Uses a flow forecast with the original controller."],
  trend_selective: ["Trend + selective", "Diverts work selectively using a trend forecast."],
  v2: ["Predictive v2", "Uses a flow forecast to protect capacity for private requests under pressure."],
  disabled: ["No forecast", "Uses the selective controller with its forecast disabled."],
  local: ["Local only", "Only the simulated Mac can serve requests."],
  api_only: ["API only", "Uses the simulated API and refuses every private request."],
};
const group = byId("cohort");
const quality = byId("quality");
const latency = byId("latency");
const inputs = ["steady", "burst", "overload"].map(byId);
const presets = [...document.querySelectorAll("[data-mix]")];
const defaults = { weights: [1, 1, 1], cohort: "all", quality: 94, latency: 5000 };
const pct = n => (n * 100).toFixed(2) + "%";
const usd = n => "$" + n.toFixed(5);
const cost = row => row.cost_per_timely_nusd === null ? "—" : usd(row.cost_per_timely_nusd / 1e6);
const number = n => n.toLocaleString("en-US");
let weights, rows, selected, ranked;

function parameters() {
  const params = new URLSearchParams(location.hash.slice(1));
  if (!params.has("mix")) return defaults;
  const mix = params.get("mix").split(",");
  const q = Number(params.get("q"));
  const ms = Number(params.get("ms"));
  if (mix.length !== 3 || !mix.every(n => /^\d{1,3}$/.test(n) && Number(n) <= 100) ||
      !mix.some(Number) || ![...group.options].some(o => o.value === params.get("group")) ||
      !params.get("q") || !Number.isInteger(10 * q) || q < 0 || q > 100 ||
      !params.get("ms") || ms % 50 !== 0 || ms < 0 || ms > 10000) return defaults;
  return { weights: mix.map(Number), cohort: params.get("group"), quality: q,
    latency: ms, policy: params.get("policy") };
}

function remember() {
  const hash = new URLSearchParams({ mix: weights.join(","), group: group.value,
    q: quality.value, ms: latency.value });
  if (selected) hash.set("policy", selected);
  // Some local-file viewers restrict history updates. The lab works without them.
  try { history.replaceState(null, "", "#" + hash); } catch { /* No persistent state. */ }
}

function inspect(policy) {
  const row = rows.find(r => r.policy === policy);
  const reactive = rows.find(r => r.policy === "reactive");
  const [name, description] = names[policy];
  for (const button of byId("rows").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.policy === policy));
  }
  byId("detail-title").textContent = name + " · Route breakdown";
  byId("description").textContent = description;
  byId("spend").textContent = usd(row.spend_per_1000_usd);
  const segments = [["Mac", row.mac_rate], ["GPU", row.gpu_rate],
    ["API", row.api_rate], ["Denied", row.denial_rate]];
  byId("bar").innerHTML = segments.map(([, r]) => '<span style="width:' + r * 100 + '%"></span>').join("");
  byId("legend").innerHTML = segments.map(([key, r]) => '<li>' + key + ' <b>' + pct(r) + '</b></li>').join("");
  const raw = ["steady", "burst", "overload"].filter((p, i) => weights[i] > 0)
    .map(p => STUDY.profiles[p][policy][group.value]);
  const count = key => raw.reduce((n, r) => n + r[key], 0);
  const paidFailures = count("submitted") - count("denied") - count("timely_verified");
  byId("sample").textContent = number(count("submitted")) + " recorded requests · " +
    number(paidFailures) + " paid failures";
  const delta = row.spend_per_1000_usd - reactive.spend_per_1000_usd;
  const diff = (row.timely_rate - reactive.timely_rate) * 100;
  const signed = n => n > 0 ? "+" : n < 0 ? "−" : "";
  byId("delta").textContent = policy === "reactive"
    ? "Reactive is the study baseline. Select another policy to see the difference in spend and quality."
    : "Compared with Reactive · " + signed(delta) + usd(Math.abs(delta)) +
      " per 1,000 submissions · " + signed(diff) + Math.abs(diff).toFixed(3) +
      " percentage points in timely correctness.";
  remember();
}

function policyRow(row) {
  const { policy, misses, timely_rate, denial_rate, p95_ms } = row;
  const top = ranked.lowest.includes(row);
  // A rate of 94.9954% would otherwise look like a passing 95.00%.
  const roundedUp = misses.includes("Quality") && pct(timely_rate) === quality.valueAsNumber.toFixed(2) + "%";
  const status = misses.length ? misses.join(" + ") : top ? "Lowest" : "Met";
  const symbol = misses.length ? "×" : "✓";
  return `<tr class="${top ? "best" : ""}">
    <th scope="row"><button data-policy="${policy}" aria-controls="detail">${names[policy][0]}</button></th>
    <td data-label="Timely &amp; correct"><div class="measure">
      <span class="track" aria-hidden="true"><i style="width:${timely_rate * 100}%"></i></span>
      ${roundedUp ? "&lt;" : ""}${pct(timely_rate)}</div></td>
    <td data-label="p95">${number(p95_ms)} ms</td>
    <td data-label="Denied">${pct(denial_rate)}</td>
    <td data-label="Cost / 1k">${cost(row)}</td>
    <td data-label="Targets" class="${misses.length ? "miss" : "met"}">
      <span aria-hidden="true">${symbol}</span> ${status}</td>
  </tr>`;
}

function render() {
  const q = quality.valueAsNumber, ms = latency.valueAsNumber;
  byId("q-label").value = q.toFixed(1) + "%";
  byId("l-label").value = number(ms) + " ms";
  quality.setAttribute("aria-valuetext", byId("q-label").value);
  latency.setAttribute("aria-valuetext", byId("l-label").value);
  ranked = rankPolicies(rows, q, ms);
  const { lowest, eligible, sorted } = ranked;
  byId("summary-label").textContent = lowest.length ? "Lowest cost within targets" : "No match";
  byId("winner").textContent = lowest.length > 1 ? lowest.length + " policies tied" :
    lowest.length ? names[lowest[0].policy][0] : "No policy meets both targets";
  byId("matches").textContent = lowest.length
    ? eligible.length + " of 8 policies meet both targets" : "Lower the quality floor or allow a longer response time.";
  byId("price").textContent = lowest.length ? cost(lowest[0]) : "—";
  byId("rows").innerHTML = sorted.map(policyRow).join("");
  inspect(selected ?? lowest[0]?.policy ?? "reactive");
}

function update(next) {
  if (next) {
    weights = next;
    inputs.forEach((input, i) => { input.value = next[i]; });
    byId("invalid").hidden = true;
  }
  const divisor = weights.reduce(gcd);
  const key = weights.map(n => n / divisor).join(",");
  for (const button of presets) button.setAttribute("aria-pressed", String(button.dataset.mix === key));
  const preset = presets.find(b => b.dataset.mix === key);
  byId("scope").textContent = group.selectedOptions[0].textContent + " · " +
    (preset ? preset.textContent : "Steady / burst / overload " + weights.join(" / "));
  rows = compare(STUDY, weights, group.value);
  render();
}

function loadScenario(state) {
  group.value = state.cohort;
  quality.value = state.quality;
  latency.value = state.latency;
  byId("mix").open = false;
  selected = Object.hasOwn(names, state.policy) ? state.policy : null;
  update(state.weights);
}

function download() {
  const fields = ["policy", "timely_rate", "denial_rate", "cost_per_timely_nusd", "p95_ms",
    "spend_per_1000_usd", "mac_rate", "gpu_rate", "api_rate"];
  const header = ["source", "runs_sha256", "steady_weight", "burst_weight", "overload_weight",
    "cohort", "min_timely_percent", "max_p95_ms", ...fields, "meets_targets", "lowest_eligible_cost"];
  const records = ranked.sorted.map(row => ["R04_simulated", STUDY.source_sha256, ...weights,
    group.value, quality.value, latency.value, ...fields.map(k => row[k]), !row.misses.length,
    ranked.lowest.includes(row)]);
  const csv = [header, ...records].map(record => record.join(",") + "\r\n").join("");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "tensorshift-r04-" + group.value + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

byId("apply").onclick = () => {
  const values = inputs.map(el => el.valueAsNumber);
  if (!inputs.every(el => el.validity.valid) || !values.some(Boolean)) {
    byId("invalid").hidden = false;
    return;
  }
  update(values);
};
for (const button of presets) button.onclick = () => update(button.dataset.mix.split(",").map(Number));
group.onchange = () => update();
quality.oninput = latency.oninput = render;
byId("reset").onclick = () => loadScenario(defaults);
byId("rows").onclick = event => {
  const button = event.target.closest("tr")?.querySelector("button");
  if (!button) return;
  selected = button.dataset.policy;
  inspect(selected);
  byId("detail").focus({ preventScroll: true });
  byId("detail").scrollIntoView({ block: "nearest" });
};
byId("back").onclick = () => byId("rows").querySelector('[aria-pressed="true"]').focus();
window.addEventListener("hashchange", () => loadScenario(parameters()));
loadScenario(parameters());
byId("digest").textContent = STUDY.source_sha256;
byId("export").onclick = download;
byId("export").disabled = false;
byId("lab").hidden = false;
byId("error").hidden = true;
