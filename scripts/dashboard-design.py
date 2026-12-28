"""Generate the Grafana board from explicit query and layout definitions."""

import json
from pathlib import Path

source = {"type": "grafana-postgresql-datasource", "uid": "ts-reader"}
board = {
    "uid": "ts-operations",
    "title": "TensorShift · Operations",
    "refresh": "15s",
    "timepicker": {"refresh_intervals": ["15s", "30s", "1m", "5m", "15m"]},
    "timezone": "utc",
    "editable": False,
    "schemaVersion": 40,
    "time": {"from": "now-1h", "to": "now"},
    "panels": [],
}


def panel(title, query, x, y, w, h, kind="stat", color="text"):
    target = {
        "refId": "A",
        "format": "table",
        "rawQuery": True,
        "editorMode": "code",
        "rawSql": query,
        "datasource": source,
    }
    defaults = {
        "unit": "none",
        "noValue": "—",
        "color": {"mode": "fixed", "fixedColor": color},
        "decimals": 0,
    }
    opts = {
        "reduceOptions": {"values": False, "calcs": ["lastNotNull"], "fields": "/.*/"},
        "colorMode": "value",
        "graphMode": "none",
        "justifyMode": "center",
        "textMode": "value",
        "wideLayout": False,
        "orientation": "horizontal",
    }
    if kind == "table":
        defaults["custom"] = {
            "align": "auto",
            "cellOptions": {"type": "auto", "wrapText": True},
            "minWidth": 166 if title.startswith("Receipts") else 100,
            "wrapText": True,
        }
        defaults.pop("unit")
        opts = {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}}
    if title == "Collector":
        defaults["mappings"] = [
            {
                "type": "value",
                "options": {
                    k: {"color": v, "index": i, "text": k}
                    for i, (k, v) in enumerate(
                        [
                            ("STALE", "#FFB660"),
                            ("NO SIGNAL", "#FFB660"),
                            ("LIVE", "#7EDCC3"),
                        ]
                    )
                },
            }
        ]
    board["panels"].append(
        {
            "id": len(board["panels"]) + 1,
            "title": title,
            "type": kind,
            "gridPos": dict(x=x, y=y, w=w, h=h),
            "datasource": source,
            "targets": [target],
            "fieldConfig": {"defaults": defaults, "overrides": []},
            "options": opts,
        }
    )


def table(title, query, y, height=9, x=0, w=24):
    panel(title, query, x, y, w, height, "table")


J = " FROM ops_jobs WHERE $__timeFilter(created_at)"
F = " FROM ops_forecasts WHERE $__timeFilter(created_at)"
R = " FROM ops_routes WHERE $__timeFilter(created_at)"
panel("Collector", "SELECT state FROM ops_source", 0, 0, 6, 3)
panel(
    "Last good UTC",
    "SELECT coalesce(to_char(last_ok AT TIME ZONE 'UTC','HH24:MI:SS'),'NO SIGNAL') FROM ops_source",
    6,
    0,
    6,
    3,
)
panel(
    "Forecast",
    "SELECT coalesce((SELECT freshness"
    + F
    + " ORDER BY issued_at DESC LIMIT 1),'NO DATA')",
    12,
    0,
    6,
    3,
    color="#FFB660",
)
panel("Energy", "SELECT 'NO SENSOR' AS scope", 18, 0, 6, 3)
for i, (title, expr) in enumerate(
    [
        ("Jobs", "count(*)"),
        ("Attempts", "sum(attempts)"),
        ("Verified", "count(*) FILTER(WHERE outcome='pass')"),
        ("Labeled", "count(outcome)"),
        ("Mock nUSD", "sum(mock_nusd)"),
        ("Held nUSD", "sum(held_nusd)"),
        ("Unknown", "sum(unknowns)"),
        ("p95 ms", "percentile_disc(0.95) WITHIN GROUP (ORDER BY elapsed_ms)"),
    ]
):
    panel(
        title,
        "SELECT " + expr + " AS value" + J,
        i % 4 * 6,
        3 + i // 4 * 3,
        6,
        3,
        color="#7EDCC3" if i == 2 else "#FFB660" if i in (5, 6) else "text",
    )
panel(
    "Coverage · %",
    "SELECT round(100.0*count(outcome)/nullif(count(*),0),1)" + J,
    0,
    9,
    6,
    3,
)
panel("Local estimate · nUSD", "SELECT sum(estimated_nusd)" + J, 6, 9, 6, 3)
panel("Billed · nUSD", "SELECT sum(billed_nusd)" + J, 12, 9, 6, 3)
panel("Provider usage · nUSD", "SELECT sum(provider_nusd)" + J, 18, 9, 6, 3)
table(
    "Receipts · synthetic workspace",
    """SELECT backend AS "Route", state AS "Receipt",coalesce(cost_nusd::text,'held '||reserved_nusd) AS "nUSD",coalesce(outcome,status) AS "Result",
'tensorshift explain req_'||request_id AS "Protected lookup" """
    + R
    + " ORDER BY (state='unknown') DESC, created_at DESC,ordinal",
    12,
    9,
)
table(
    "Forecast · Mac unified memory · 300 s",
    """SELECT allocation AS "Scenario", served AS "Served",shadow AS "Shadow",maturity AS "Outcome",
CASE WHEN intervened THEN 'changed' WHEN intervened=false THEN 'matched' ELSE 'pending' END AS "Load",
to_char(issued_at AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI') AS "Issued UTC",
round(extract(epoch from now()-issued_at)) AS "Age s",estimator AS "Estimator",
'tensorshift explain req_'||request_id AS "Protected lookup" """
    + F
    + " ORDER BY allocation",
    21,
    8,
)
for i, (label, col) in enumerate(
    [
        ("Peak queue · jobs", "queue"),
        ("Minimum headroom · bytes", "bytes"),
        ("Window spend · nUSD", "nusd"),
    ]
):
    table(
        label,
        f"""SELECT allocation AS "Scenario", predicted_{col} AS "Issued", observed_{col} AS "Actual", {col if col == "queue" else "memory" if col == "bytes" else "spend"}_error AS "Abs error" """
        + F
        + " ORDER BY allocation",
        29 + i * 7,
        7,
    )
table(
    "Live cohorts · separate policy and price versions",
    """SELECT strategy AS "Policy",policy_version AS "Revision",price_version AS "Price",stratum AS "Stratum",count(*) AS "Jobs", count(*) FILTER(WHERE outcome='pass') AS "Verified",count(*) FILTER(WHERE status NOT IN ('active','succeeded') OR outcome='fail') AS "Failed",
CASE WHEN sum(held_nusd)=0 AND sum(unknowns)=0 AND count(estimated_nusd)+count(provider_nusd)+count(billed_nusd)=0 AND count(outcome)=count(*) THEN round(sum(mock_nusd)/nullif(count(*) FILTER(WHERE outcome='pass'),0)) END AS "Mock nUSD / verified", dataset_version AS "Dataset", validator_version AS "Validator", task AS "Task" """
    + J
    + " GROUP BY 1,2,3,4,dataset_version,validator_version,task ORDER BY 1,2,3,4",
    50,
    6,
)
for i, profile in enumerate(["steady", "burst", "overload"]):
    table(
        f"R03 · {profile} · predictive-v1 · simulated nUSD",
        f"""SELECT policy AS "Policy",stratum AS "Stratum",verified||' / '||jobs AS "Timely / jobs",failures AS "Failures",denied AS "Denied",round(100.0*denied/jobs,2) AS "Denied %",p95_ms AS "p95 ms",round(per_success) AS "nUSD / timely",
round(coverage*100) AS "Labels %",round(energy_coverage*100) AS "Energy %",energy_j AS "J / timely",coalesce(energy_scope,'unavailable') AS "J scope" FROM ops_study WHERE profile='{profile}' ORDER BY stratum, policy""",
        56 + 14 * i,
        14,
    )
table(
    "Predictive minus reactive · 95% paired interval · nUSD per timely success",
    """SELECT profile AS "Profile",round(ci_low) AS "Low",round(ci_high) AS "High" FROM ops_study WHERE ci_low IS NOT NULL ORDER BY profile""",
    98,
    6,
)
(
    Path(__file__).resolve().parents[1] / "ops/grafana/dashboards/operations.json"
).write_text(json.dumps(board, indent=2, ensure_ascii=False) + "\n")
