# TS-094 · When could an action start?

Times are seconds since the start of one trajectory. All three examples are from the fixed final roster. A signal is the causal rise to 12 offers within five seconds. A new alarm means the candidate entered a positive state. Its crossing is the time projected by that particular issue. An action could begin two seconds later. No action was taken.

| Event | Brief first breach, 17300300 | Sustained first breach, 17300312 | Gradual coincidence, 17300013 |
|---|---:|---:|---:|
| Hidden change | 341.000 | 410.000 | 302.000 |
| First additional arrival | 341.618 | 410.637 | 313.822 |
| Common observable signal | 342.553 | 411.646 | 302.739 |
| First breach interval | [347.608, 347.668) | [415.128, 416.137) | [359.220, 359.320) |
| First breach lasting ≥1 s, onset | 359.354 | 415.128 | 390.133 |
| First eligible sampled high | 360 | 450 | 360 |
| 5 s issue, waiting | 355, 7 | 415, 7 | 310, 2 |
| 5 s projection, possible action | 370, 357 | 490, 417 | 385, 312 |
| 15 s issue, waiting | 360, 8 | 420, 6 | 360, 8 |
| 15 s projection, possible action | 375, 362 | 450, 422 | 375, 362 |

In the first case, seven waiting at the 355 s alarm conceals a prior 60 ms excursion. In the second case the five-second observer alarms 128 ms before the threshold, leaving insufficient time to act. The 15 s sample does not register a new high until 450 s. The first advance match for that episode came at 195 s and predicted 285 s. It failed the timing rule and cannot be replaced.

The third case supplies the sole accurate post-change gradual first match on the 5 s grid. Its error was +25.780 s. At 310 s neither twin had received any extra arrival. Both forecasts carried the same input and projection seal, beginning `95af65ee`. The match cannot be credited to a response to the added work.

## Read-only check

Run this after [reproduction](report.md#reproduce-from-the-checkout) with the same shell variable. It prints the event clocks and new alarm times, verifies the identical prediction and counts responses preceding the first crossing. The last two columns count strictly positive lead before and after the hypothetical 2 s action delay. This is a descriptive check outside the decision rule.

```sh
.venv/bin/python - "$d/replay" <<'PY'
import gzip, json, sys
from pathlib import Path
from research.r07.study import verify

folder = Path(sys.argv[1])
verify(folder, reproduce=True)
rows = json.loads((folder / "scores.json").read_bytes())
model = "dual-2-4-4"
with gzip.open(folder / "events.jsonl.gz", "rt") as source:
    for p, r in zip(rows, map(json.loads, source), strict=True):
        if p["seed"] not in (17300300, 17300312, 17300013):
            continue
        print(p["seed"], p["change"], p["truth"]["shock"])
        for g in ("5", "15"):
            score = p["twins"]["shock"][g][model]
            ticks = r["twins"]["shock"]["issued"][g]
            issue = next(x for x in ticks if x["t"] * 1000 == score["issue"])
            print(g, issue["t"], issue["q"], issue["t"] + issue["models"][model][1], score["action"])
        if p["seed"] == 17300013:
            twins = [t["issued"]["5"][50] for t in r["twins"].values()]
            assert twins[0] == twins[1] and twins[0]["t"] == 310
for g in ("5", "15"):
    lead = []
    for p in rows:
        t = p["twins"]["shock"][g][model]["issue"]
        if p["kind"] == "surprise" and t is not None:
            lead.append(p["truth"]["shock"]["first"] - t)
    print(g, len(lead), sum(x > 0 for x in lead), sum(x > 2000 for x in lead))
PY
```
