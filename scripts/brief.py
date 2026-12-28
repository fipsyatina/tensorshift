"""Print the two measured rates from a completed predictive study."""

import json
from pathlib import Path

r = json.loads(Path("runs/predictive-v1/report.json").read_bytes())["comparison"]
for key in ("reactive", "predictive"):
    item = r["totals"]["mix"][key]["all"]
    print(
        f"{key:11}  {item['timely_rate']:.2%} timely and verified   {item['cost_per_timely_nusd']:,.0f} nUSD each"
    )
bounds = r["paired_differences"]["mix"]["cost_per_timely_nusd"]["ci95"]
print(f"Paired 95% interval   {bounds[0]:+,.0f} to {bounds[1]:+,.0f} nUSD per success")
print("Active policy        ", r["active"])
