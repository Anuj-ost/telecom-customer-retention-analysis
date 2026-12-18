"""Test dashboard/index.html offline in Edge via Playwright and save 3 page screenshots."""

from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DASH_PATH = ROOT / "dashboard" / "index.html"
SHOT_DIR = ROOT / "dashboard" / "dashboard_screenshots"
SHOT_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    file_url = DASH_PATH.as_uri()
    console_errors: list[str] = []
    page_errors: list[str] = []
    blocked_external: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(viewport={"width": 1400, "height": 960})
        page = context.new_page()

        # Prove 100% offline capability by aborting any non-file requests
        def handle_route(route):
            url = route.request.url
            if url.startswith("file://") or url.startswith("data:") or url.startswith("blob:"):
                route.continue_()
            else:
                blocked_external.append(url)
                route.abort()

        page.route("**/*", handle_route)
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        page.goto(file_url, wait_until="load")
        page.wait_for_selector("#chart-p1-contract svg.main-svg", timeout=15000)
        page.wait_for_timeout(400)
        page.screenshot(path=str(SHOT_DIR / "page1_executive_overview.png"), full_page=True)

        # Switch to Page 2
        page.click("#tab-page2")
        page.wait_for_selector("#chart-p2-heatmap svg.main-svg", timeout=15000)
        page.wait_for_timeout(400)
        page.screenshot(path=str(SHOT_DIR / "page2_customer_behaviour.png"), full_page=True)

        # Switch to Page 3 and verify interactive selection works
        page.click("#tab-page3")
        page.wait_for_selector("#chart-p3-exposure svg.main-svg", timeout=15000)
        page.wait_for_timeout(400)
        # Test changing selection and switching back to #1
        page.select_option("#segment-select", "Month-to-month | 25+ months")
        banner_txt = page.inner_text("#selected-segment-banner")
        assert "25+ months" in banner_txt, f"Unexpected banner text: {banner_txt}"
        page.select_option("#segment-select", "Month-to-month | 0-12 months")
        page.wait_for_timeout(300)
        page.screenshot(path=str(SHOT_DIR / "page3_exposure_and_action.png"), full_page=True)

        browser.close()

    assert not blocked_external, f"Unexpected external requests: {blocked_external}"
    assert not console_errors, f"Console errors: {console_errors}"
    assert not page_errors, f"Page errors: {page_errors}"
    print("Dashboard offline verification PASSED (0 external requests, 0 console/page errors).")
    for f in sorted(SHOT_DIR.glob("*.png")):
        print(f"Saved screenshot: {f} ({f.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
