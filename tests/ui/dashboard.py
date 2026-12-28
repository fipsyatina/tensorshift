"""Run via scripts/dashboard.py --check with a disposable private cluster."""

import json
import os
import runpy
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

from tensorshift.telemetry.collector import heartbeat

OUT = Path("reports/operations/ui")
COLLECTOR = runpy.run_path("scripts/diagnostics.py")["collector"]
MEASURES = {
    "Jobs": "jobs",
    "Attempts": "attempts",
    "Verified": "verified",
    "Labeled": "labeled",
    "Unknown": "unknowns",
    "Held nUSD": "held_nusd",
    "Mock nUSD": "mock_nusd",
    "p95 ms": "p95_ms",
}


def available():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def explain(identity):
    port = available()
    env = {**os.environ, "TS_PORT": str(port)}
    service = subprocess.Popen(
        ["tensorshift", "serve"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", timeout=3, trust_env=False
        ) as http:
            for _ in range(100):
                if service.poll() is not None:
                    raise RuntimeError("Private API startup failed")
                try:
                    if http.get("/readyz").status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.05)
            else:
                raise RuntimeError("Private API not ready")
            assert http.get("/v1/requests/" + identity).status_code == 401
        result = subprocess.run(
            ["tensorshift", "explain", identity],
            env=env,
            capture_output=True,
            timeout=10,
        )
        assert result.returncode == 0
        record = json.loads(result.stdout)
        assert record["outcome"] == "fail"
        receipt = record["attempts"][0]["receipt"]
        assert receipt["cost_nusd"] == 10_000_000
        return {
            "anonymous": 401,
            "verdict": "fail",
            "settled_nusd": receipt["cost_nusd"],
        }
    finally:
        service.terminate()
        service.wait(timeout=10)


def panel(page, title):
    return page.locator(f'section[data-testid="data-testid Panel header {title}"]')


def expect(page, title, value, timeout=7000):
    section = panel(page, title)
    section.scroll_into_view_if_needed(timeout=timeout)
    try:
        section.get_by_text(str(value), exact=True).first.wait_for(timeout=timeout)
    except Exception:
        print("Unexpected panel", title, section.inner_text()[:100], flush=True)
        raise


def snapshot(page, name):
    text = page.locator("body").inner_text()
    if any(
        secret in text
        for secret in (
            os.environ["TS_CLIENT_TOKEN"],
            os.environ["TS_VERIFIER_TOKEN"],
            os.environ["TS_HMAC_SECRET"],
            "one notebook",
            "total_cents",
        )
    ):
        raise RuntimeError("Unexpected private display")
    assert not any(
        token in text
        for token in (
            "Unexpected error",
            "Plugin unavailable",
            "An error occurred",
            "Error loading",
        )
    )
    page.screenshot(path=OUT / (name + ".png"))


def contrast(page, title):
    # Compose the text and all ancestor backgrounds, including alpha.
    return panel(page, title).evaluate("""e => {
      const color = x=>x.match(/[0-9.]+/g).map(Number);
      const over = (c,b) => b.map((v,i)=>c[i]*(c[3]??1)+v*(1-(c[3]??1)));
      const lum = c=>c.map(x=>x/255).map(x=>x<=0.04045?x/12.92:((x+.055)/1.055)**2.4)
                             .reduce((s,x,i)=>s+x*[.2126,.7152,.0722][i],0);
      const ratios = Array.from(e.querySelectorAll("*")).filter(el=>el.children.length===0 &&
        el.innerText && el.innerText.trim() && el.getBoundingClientRect().width>0).map(el=>{
        const bases=[];
        for(let p=el;p;p=p.parentElement)bases.unshift(color(getComputedStyle(p).backgroundColor));
        const bg=bases.reduce((v,c)=>over(c,v),[255,255,255]);
        const fg=over(color(getComputedStyle(el).color),bg);
        const a=lum(fg),b=lum(bg);
        return (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
      });
      return ratios.length ? Math.min(...ratios):null;
    }""")


def interactions(page, requests):
    page.keyboard.press("Tab")
    focus = page.evaluate("document.activeElement.tagName")
    assert focus not in ("BODY", "HTML")
    before = len(requests)
    refresh = page.get_by_role("button", name="Refresh", exact=True)
    refresh.focus()
    page.keyboard.press("Enter")
    for _ in range(40):
        page.wait_for_timeout(100)
        if len(requests) > before:
            return {"tab": focus, "enter_refresh": True}
    raise RuntimeError("Refresh action did not issue a query")


def inspect(page, width, summary, requests, base_url):
    page.set_viewport_size({"width": width, "height": 920})
    page.goto(base_url, wait_until="domcontentloaded")
    expect(page, "Collector", "LIVE")
    assert "Grafana" in page.title() and "/d/ts-operations" in page.url
    result = {
        "title": page.title(),
        "keyboard": interactions(page, requests),
        "metrics": {},
    }
    page.keyboard.press("Escape")
    page.wait_for_timeout(400)
    snapshot(page, f"live-{width}")
    ratios = []
    for title, key in MEASURES.items():
        expect(page, title, summary[key])
        ratio = contrast(page, title)
        if ratio:
            ratios.append(ratio)
        result["metrics"][title] = summary[key]
    assert ratios and min(ratios) >= 4.5
    result["minimum_stat_contrast"] = round(min(ratios), 2)
    result["page_overflow_px"] = page.evaluate(
        "document.documentElement.scrollWidth-innerWidth"
    )
    result["panel_errors"] = page.get_by_role("button", name="Panel status").count()
    print("Rendered", width, result, flush=True)
    seen = set()
    needles = (
        "EXPIRED",
        "NO SENSOR",
        "false_alarm",
        "missed",
        "tensorshift explain req_",
        "reactive",
        "predictive",
        summary["request_ids"]["wrong"],
    )
    sections = page.locator("section[data-testid^='data-testid Panel header']")
    for i in range(sections.count()):
        section = sections.nth(i)
        section.scroll_into_view_if_needed(timeout=3000)
        page.wait_for_timeout(200)
        text = section.inner_text()
        present = {item for item in needles if item in text}
        heading = section.get_attribute("data-testid") or ""
        if "Receipts ·" in heading:
            section.evaluate('el=>el.scrollIntoView({block:"center"})')
            page.wait_for_timeout(200)
            # Grafana virtualizes offscreen cells on narrow screens.
            if width == 390:
                section.evaluate("""e => {
                    for (const n of e.querySelectorAll("*")) {
                      if(n.scrollWidth>n.clientWidth && ["auto","scroll"].includes(getComputedStyle(n).overflowX))
                          n.scrollLeft = n.scrollWidth;
                    }
                }""")
                page.wait_for_timeout(300)
                seen.update(item for item in needles if item in section.inner_text())
            lookup = section.get_by_text(
                "tensorshift explain " + summary["request_ids"]["wrong"], exact=True
            ).first
            lookup.scroll_into_view_if_needed(timeout=4000)
            page.wait_for_timeout(200)
            box = lookup.bounding_box()
            assert (
                box and 0 <= box["x"] < width and box["x"] + box["width"] <= width + 1
            )
            result["table_scroll_px"] = section.evaluate(
                "e=>Math.max(...Array.from(e.querySelectorAll('*'), c=>c.scrollLeft))"
            )
            snapshot(page, f"drilldown-{width}")
        for prefix, name in (
            ("Minimum headroom", "forecast"),
            ("R03 · burst", "comparison"),
        ):
            if prefix in heading:
                section.evaluate('el=>el.scrollIntoView({block:"center"})')
                page.wait_for_timeout(300)
                snapshot(page, f"{name}-{width}")
        seen.update(present)
    result["missing_detail"] = [
        item if not item.startswith("req_") else "failed request"
        for item in needles
        if item not in seen
    ]
    print("Missing", width, result["missing_detail"], flush=True)
    assert (
        not result["missing_detail"]
        and not result["panel_errors"]
        and not result["page_overflow_px"]
    )
    return result


def check(folder, url, client, password):
    OUT.mkdir(exist_ok=True, parents=True)
    dashboard = client.get("/api/dashboards/uid/ts-operations")
    assert (
        dashboard.status_code == 200
        and dashboard.json()["dashboard"]["refresh"] == "15s"
    )
    info = {
        "browser_plugin": "Browser plugin not available",
        "grafana": client.get("/api/health").json()["version"],
        "flow": "Open the operations dashboard, reconcile a fixed window, inspect a failed receipt and observe collector recovery.",
        "refresh_seconds": 15,
        "stale_after_seconds": 45,
    }
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=[
                "--disable-background-networking",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            ],
        )
        info["chrome"] = browser.version
        context = browser.new_context(
            viewport={"width": 1440, "height": 920},
            service_workers="block",
            timezone_id="UTC",
        )
        blocked = []

        def local(route):
            if route.request.url.startswith(url + "/"):
                route.continue_()
            else:
                blocked.append(1)
                route.abort()

        context.route("**/*", local)
        assert (
            context.request.post(
                url + "/login", data={"user": "admin", "password": password}
            ).status
            == 200
        )
        page = context.new_page()
        messages = []
        queries = []

        def observe(request):
            if "/api/ds/query" in request.url:
                queries.append(time.monotonic())

        failures = []

        def check_response(response):
            if response.status >= 400:
                if "/user-storage/grafana-page-history:" in response.url:
                    failures.append(f"grafana_history_{response.status}")
                else:
                    failures.append(f"other_{response.status}")

        page.on("response", check_response)
        page.on("request", observe)
        page.on(
            "console",
            lambda msg: (
                messages.append(msg.type) if msg.type in ("warning", "error") else None
            ),
        )
        page.on("pageerror", lambda error: messages.append("pageerror"))
        path = url + "/d/ts-operations?kiosk&refresh=15s"
        page.goto(path, wait_until="domcontentloaded")
        expect(page, "Collector", "NO SIGNAL", timeout=12000)
        page.wait_for_timeout(300)
        snapshot(page, "empty-1440")
        expect(page, "Jobs", 0)
        expect(page, "Forecast", "NO DATA")
        page.set_viewport_size({"width": 390, "height": 920})
        page.wait_for_timeout(350)
        snapshot(page, "empty-390")
        seed = folder / "ledger"
        summary = json.loads(
            subprocess.check_output(
                [sys.executable, "scripts/dashboard-seed.py", "--output", seed]
            )
        )
        subprocess.run(
            [sys.executable, "scripts/dashboard-study.py"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        fixed = path + f"&from={summary['from_ms']}&to={summary['to_ms']}"
        monitor = available()
        port = available()
        with COLLECTOR(port, monitor) as probe:
            heartbeat(probe, monitor)
            info["1440"] = inspect(page, 1440, summary, queries, fixed)
            info["390"] = inspect(page, 390, summary, queries, fixed)
            info["protected_failure"] = explain(summary["request_ids"]["wrong"])
            first = heartbeat(probe, monitor)
            last_seen = time.monotonic()
            page.set_viewport_size({"width": 1440, "height": 920})
            page.goto(path, wait_until="domcontentloaded")
            expect(page, "Last good UTC", first)
        print(
            "Collector stopped. Waiting for the 45-second stale threshold.", flush=True
        )
        stopped = time.monotonic()
        old = len(queries)
        expect(page, "Collector", "STALE", timeout=70000)
        info["since_heartbeat_seconds"] = round(time.monotonic() - last_seen, 2)
        info["since_collector_stop_seconds"] = round(time.monotonic() - stopped, 2)
        info["refresh_query_batches"] = sum(
            a - b > 5 for a, b in zip(queries[old:], queries[old - 1 :])
        )
        expect(page, "Last good UTC", first)
        snapshot(page, "stale-1440")
        page.set_viewport_size({"width": 390, "height": 920})
        expect(page, "Collector", "STALE")
        page.wait_for_timeout(300)
        snapshot(page, "stale-390")
        with COLLECTOR(port, monitor) as probe:
            again = heartbeat(probe, monitor)
            assert again != first
            interactions(page, queries)
            expect(page, "Collector", "LIVE", timeout=18000)
            expect(page, "Last good UTC", again)
            page.wait_for_timeout(350)
            snapshot(page, "restored-390")
            page.set_viewport_size({"width": 1440, "height": 920})
            page.wait_for_timeout(500)
            snapshot(page, "restored-1440")
        info["heartbeat"] = {"preserved": first, "restored": again}
        info["browser_events"] = {
            k: messages.count(k) for k in ("warning", "error", "pageerror")
        }
        info["blocked_external_requests"] = len(blocked)
        info["failed_resource_categories"] = {
            k: failures.count(k) for k in sorted(set(failures))
        }
        info["verified_empty_states"] = [1440, 390]
        assert info["refresh_query_batches"] >= 2
        assert not blocked and not info["browser_events"]["pageerror"]
        browser.close()
        shutil.copytree(seed, OUT.parent / "ledger", dirs_exist_ok=True)
        (OUT / "evidence.json").write_text(json.dumps(info, indent=2) + "\n")
        print(json.dumps(info), flush=True)
