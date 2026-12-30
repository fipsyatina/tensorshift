"""Exercise the local checkout and single-file export in an offline Chrome session."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import Page, sync_playwright

from .__main__ import HERE, standalone


def exercise(page: Page, source: Path, folder: Path) -> None:
    page.goto(source.as_uri())
    assert page.title() == "Routing Lab · TensorShift"
    assert page.locator("#lab").is_visible()
    assert page.locator("#rows tr").count() == 8
    assert page.locator("#winner").inner_text() == "Reactive"
    assert page.locator("#price").inner_text() == "$1.14123"
    assert page.locator("#sample").inner_text().startswith("47,242 recorded")

    def fit() -> None:
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        assert page.evaluate(
            'document.querySelector("table").getBoundingClientRect().right <= innerWidth'
        )

    fit()
    for _ in range(7):
        page.locator("#quality").press("ArrowRight")
    assert page.locator("#winner").inner_text() == "Predictive v2"
    assert page.locator("#detail-title").inner_text().startswith("Predictive v2")
    assert page.locator("#price").inner_text() == "$1.14622"
    page.get_by_role("button", name="Steady", exact=True).click()
    assert "tied" in page.locator("#winner").inner_text()
    page.locator("#cohort").select_option("multi")
    page.locator("#quality").press("End")
    assert "No policy" in page.locator("#winner").inner_text()
    # Use the range's own input event for a precise decimal threshold.
    page.locator("#quality").evaluate(
        "el => { el.value = '95'; el.dispatchEvent(new Event('input')) }"
    )
    assert "<95.00%" in page.locator("#rows").inner_text()

    page.locator("#reset").click()
    page.locator("#mix summary").click()
    for name in ("steady", "burst", "overload"):
        page.locator("#" + name).fill("0")
    page.locator("#apply").click()
    assert page.locator("#invalid").is_visible()
    assert "Equal mix" in page.locator("#scope").inner_text()
    page.locator("#burst").fill("70")
    page.locator("#cohort").select_option("private")
    assert page.locator("#burst").input_value() == "70"
    page.locator("#overload").fill("30")
    page.locator("#apply").click()
    assert not page.locator("#invalid").is_visible()
    assert "0 / 70 / 30" in page.locator("#scope").inner_text()
    page.locator("#latency").press("Home")
    assert "No policy" in page.locator("#winner").inner_text()
    fit()

    api = page.get_by_role("button", name="API only", exact=True)
    api.press("Enter")
    assert page.locator("#detail-title").inner_text().startswith("API only")
    assert page.locator("#detail").evaluate(
        "el => el.getBoundingClientRect().top < innerHeight"
    )
    assert "Denied 100.00%" in page.locator("#legend").inner_text()
    page.locator("#back").press("Enter")
    assert api.evaluate("el => document.activeElement === el")
    page.locator("#quality").press("ArrowLeft")
    assert api.get_attribute("aria-pressed") == "true"
    page.reload()
    assert api.get_attribute("aria-pressed") == "true"
    assert page.locator("#cohort").input_value() == "private"
    with page.expect_download() as download:
        page.locator("#export").click()
    path = folder / "result.csv"
    download.value.save_as(path)
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 8 and all(r["meets_targets"] == "false" for r in rows)
    row = next(r for r in rows if r["policy"] == "api_only")
    assert row["burst_weight"] == "70" and row["overload_weight"] == "30"
    assert row["denial_rate"] == "1" and row["cost_per_timely_nusd"] == ""
    assert row["runs_sha256"] == page.locator("#digest").text_content()
    page.goto(source.as_uri() + "#mix=0,0,0&group=private&q=100&ms=0")
    page.wait_for_function(
        "document.querySelector('#winner').textContent === 'Reactive'"
    )


def main() -> None:
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        folder = Path(temp)
        packed = folder / "lab.html"
        packed.write_bytes(standalone())
        browser = pw.chromium.launch(channel="chrome")
        for source in (HERE / "index.html", packed):
            for width, height in ((1440, 900), (390, 844)):
                issues: list[str] = []
                page = browser.new_page(
                    viewport={"width": width, "height": height}, offline=True
                )
                page.set_default_timeout(5000)
                page.on("pageerror", lambda exc: issues.append(str(exc)))
                page.on(
                    "console",
                    lambda msg: (
                        issues.append(msg.text)
                        if msg.type in ("error", "warning")
                        else None
                    ),
                )
                page.on(
                    "request",
                    lambda r: (
                        issues.append(r.url) if not r.url.startswith("file:") else None
                    ),
                )
                exercise(page, source, folder)
                assert not issues, issues
                page.close()
                print(
                    f"PASS {source.name} {width}x{height} offline, keyboard, filters, CSV"
                )
        browser.close()


if __name__ == "__main__":
    main()
