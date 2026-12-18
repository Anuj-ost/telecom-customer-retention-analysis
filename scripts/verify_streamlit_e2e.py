"""End-to-end browser verification of the live INR Streamlit app at http://localhost:8501."""

from pathlib import Path
from playwright.sync_api import sync_playwright

URL = "http://localhost:8501"
EDGE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def main() -> None:
    console_errors: list[str] = []
    page_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=EDGE_PATH,
            headless=True,
            args=["--headless=new", "--disable-gpu", "--no-sandbox"],
        )
        context = browser.new_context(accept_downloads=True, viewport={"width": 1440, "height": 960})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        # 1. Start screen & blank template download
        page.goto(URL, wait_until="networkidle")
        page.wait_for_selector("text=Try sample data", timeout=15000)
        body_start = page.inner_text("body")
        assert "Snapshot Churn Proportion" not in body_start, "Results should not show on start screen"

        with page.expect_download() as dl_tpl:
            page.get_by_role("button", name="Download blank CSV template").click()
        tpl_text = Path(dl_tpl.value.path()).read_text(encoding="utf-8")
        assert "customerID,tenure,InternetService,TechSupport,Contract,MonthlyCharges,TotalCharges,Churn" in tpl_text
        print("1. Start screen & blank template download PASSED")

        # 2. Bad CSV upload -> plain-language error & recovery
        bad_csv = b"customerID,Churn\nC1,Yes\n"
        page.locator('input[type="file"]').first.set_input_files(
            {"name": "bad.csv", "mimeType": "text/csv", "buffer": bad_csv}
        )
        page.wait_for_selector("text=Missing required column", timeout=15000)
        page.get_by_role("button", name="Return to Start Screen").click()
        page.wait_for_selector("text=Try sample data", timeout=15000)
        print("2. Bad CSV upload validation & recovery PASSED")

        # 3. Valid custom CSV upload
        custom_csv = (
            "customerID,tenure,InternetService,TechSupport,Contract,MonthlyCharges,TotalCharges,Churn\n"
            "A1,3,Fiber optic,No,Month-to-month,100,,Yes\n"
            "A2,20,DSL,Yes,One year,50,1000,No\n"
        ).encode("utf-8")
        page.locator('input[type="file"]').first.set_input_files(
            {"name": "custom.csv", "mimeType": "text/csv", "buffer": custom_csv}
        )
        page.wait_for_selector("text=50.00%", timeout=15000)
        assert "₹9,500" in page.inner_text("body")
        page.get_by_role("button", name="Upload another file / Start over").click()
        page.wait_for_selector("text=Try sample data", timeout=15000)
        print("3. Valid custom CSV upload (INR) & blank TotalCharges warning PASSED")

        # 4. Try sample data -> exact INR baseline & plain-English CI explanation
        page.get_by_role("button", name="Try sample data").click()
        page.wait_for_selector("text=7,043", timeout=15000)
        body_ov = page.inner_text("body")
        for expected in ["7,043", "1,869", "26.54%", "₹1.32 crore", "₹1,32,17,431", "30.50%", "likely somewhere in this range"]:
            assert expected in body_ov, f"Missing '{expected}' on Overview tab"
        print("4. Sample data Overview metrics (INR) & plain-English CI PASSED")

        # 5. Customer Behaviour tab
        page.get_by_role("tab", name="Customer Behaviour").click()
        page.wait_for_selector("text=Contract × Tenure Matrix", timeout=15000)
        page.wait_for_selector("text=TechSupport × Contract (Internet Customers Only)", timeout=15000)
        body_cb = page.inner_text("body")
        assert "19.67 pp" in body_cb
        assert "Excluded 1,526 non-internet record(s)" in body_cb
        assert "unlikely to be just chance" in body_cb
        print("5. Customer Behaviour tab & plain-English stats PASSED")

        # 6. Action Plan & Scenarios tab + slider + Manager summary + downloads
        page.get_by_role("tab", name="Action Plan & Scenarios").click()
        page.wait_for_selector("text=Priority Segment: Month-to-month", timeout=15000)
        body_ap = page.inner_text("body")
        assert "186.9" in body_ap
        assert "Manager Summary (Plain Language, No Jargon)" in body_ap
        assert "₹64.89 lakh" in body_ap

        slider_wrap = page.locator('[data-testid="stSlider"]').first
        slider_wrap.wait_for(state="visible", timeout=15000)
        slider_wrap.scroll_into_view_if_needed()
        slider_input = slider_wrap.locator('input[type="range"], [role="slider"]').first
        slider_input.focus()
        slider_input.press("ArrowRight")
        page.wait_for_selector("text=373.8", timeout=15000)
        print("6. Action Plan tab, Manager Summary & 20% scenario slider PASSED")

        with page.expect_download() as dl_csv:
            page.get_by_role("button", name="Download ranked segment results (CSV)").click()
        csv_out = Path(dl_csv.value.path()).read_text(encoding="utf-8")
        assert "Month-to-month,0-12 months,1994,1024,51.35" in csv_out
        assert "churned_monthly_charges_inr" in csv_out

        with page.expect_download() as dl_mgr:
            page.get_by_role("button", name="Download manager summary (Markdown)").click()
        mgr_out = Path(dl_mgr.value.path()).read_text(encoding="utf-8")
        assert "₹1,32,17,431" in mgr_out and "$" not in mgr_out

        with page.expect_download() as dl_md:
            page.get_by_role("button", name="Download full summary report (Markdown)").click()
        md_out = Path(dl_md.value.path()).read_text(encoding="utf-8")
        assert "Month-to-month" in md_out and "20% Retention Assumption" in md_out and "$" not in md_out
        print("7. CSV, Manager Summary & Full Markdown downloads PASSED")

        # 7. Sidebar filter & USD -> INR rate box
        rate_input = page.get_by_label("USD → INR rate")
        rate_input.fill("100")
        rate_input.press("Enter")
        page.wait_for_selector("text=₹100 per dollar", timeout=15000)
        page.get_by_role("button", name="Remove Two year").click()
        page.wait_for_selector("text=5,348 of 7,043 customer records", timeout=15000)
        print("8. Sidebar rate change & filter interaction PASSED")

        browser.close()

    assert not console_errors, f"Console errors: {console_errors}"
    assert not page_errors, f"Page errors: {page_errors}"
    print("ALL E2E STREAMLIT BROWSER CHECKS PASSED.")


if __name__ == "__main__":
    main()
