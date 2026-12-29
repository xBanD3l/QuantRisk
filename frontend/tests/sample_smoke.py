"""With Next running, run python frontend/tests/sample_smoke.py [base_url].

Requires pip install playwright and either system Chromium or playwright install chromium.
"""

import re
import shutil
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check_demo(browser, base_url, width, height):
    page = browser.new_page(viewport={"width": width, "height": height}, timezone_id="America/Los_Angeles")
    errors = []
    requests = []
    page.on("pageerror", lambda error: errors.append(error))

    def offline(route):
        request = route.request
        url = urlsplit(request.url)
        if request.method != "GET" or url.netloc != urlsplit(base_url).netloc or url.path.startswith("/api/"):
            requests.append(request.url)
            route.abort()
        else:
            route.continue_()

    page.route("**/*", offline)
    entry = page.get_by_role("link", name="View sample analysis")
    stock = page.get_by_role("heading", name="DEMO-A Quant Committee")
    exit_link = page.get_by_role("link", name="Run a real analysis")
    page.goto(base_url)
    page.get_by_role("dialog").get_by_role("link", name="View sample analysis").click()
    expect(stock).to_be_in_viewport()
    # The landing page can request forecast performance. The sample must work independently.
    requests.clear()
    page.reload()
    expect(stock).to_be_in_viewport()
    expect(page.get_by_role("button", name=re.compile("Export Report|^Explain$|Calibrate|Save"))).to_have_count(0)
    expect(page.locator("#research-assistant, #performance")).to_have_count(0)
    page.get_by_role("link", name="Verdict").click()
    expect(page.get_by_role("heading", name="Final Verdict")).to_be_in_viewport()
    expect(page.get_by_text("Sample data", exact=True)).to_be_in_viewport()
    page.get_by_role("button", name="Portfolio", exact=True).click()
    expect(page.get_by_role("heading", name="Portfolio Risk Analysis")).to_be_visible()
    expect(page.get_by_text("Not real market data. Not investment advice.")).to_be_in_viewport()
    expect(page.locator("main .heatmaplayer image")).to_have_count(1)
    assert not requests, requests

    exit_link.click()
    expect(page.locator("#ticker")).to_be_editable()
    expect(entry).to_be_in_viewport()
    entry.click()
    expect(stock).to_be_in_viewport()
    page.goto(base_url)
    entry.click()
    expect(stock).to_be_in_viewport()
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    origin = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        check_demo(chromium, origin, 1366, 768)
        check_demo(chromium, origin, 390, 844)
        chromium.close()
