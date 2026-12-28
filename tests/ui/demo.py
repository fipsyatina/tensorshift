"""Run locally after recording a fresh synthetic terminal session."""

from pathlib import Path

from playwright.sync_api import sync_playwright

recording = Path("reports/release/demo.html").resolve()
with sync_playwright() as pw:
    chrome = pw.chromium.launch(
        channel="chrome", headless=True, args=["--disable-background-networking"]
    )
    for width in (390, 1440):
        page = chrome.new_page(viewport={"width": width, "height": 880})
        errors = []
        page.on("pageerror", lambda e: errors.append(type(e).__name__))
        page.route("https://**/*", lambda route: route.abort())
        page.goto(recording.as_uri())
        assert "tensorshift --version" in page.locator("pre").inner_text()
        page.get_by_role("button", name="Play", exact=True).click()
        page.wait_for_timeout(200)
        page.get_by_role("button", name="Pause", exact=True).click()
        page.locator("input").press("End")
        page.get_by_role("button", name="Replay", exact=True).wait_for(timeout=1500)
        assert "fixed/mock-b" in page.locator("pre").inner_text()
        assert (
            page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            and not errors
        )
        print("Offline recording verified", width)
        page.close()
    chrome.close()
