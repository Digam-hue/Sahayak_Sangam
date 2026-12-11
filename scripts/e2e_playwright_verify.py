import subprocess
import sys
import time

from playwright.sync_api import sync_playwright
import httpx


def wait_for_url(url: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            r = httpx.get(url, timeout=2.0)
            if r.status_code < 500:
                return
        except Exception:
            pass
        time.sleep(0.4)
    raise RuntimeError(f"Timed out waiting for {url}")


def main() -> None:
    # 1. Seed fresh demo data
    subprocess.run(
        ["backend/.venv/bin/python", "scripts/seed_demo.py"],
        check=True,
    )

    # 2. Start live backend (uvicorn :8000) & frontend dev proxy (vite :5173)
    backend_proc = subprocess.Popen(
        [".venv/bin/uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd="backend",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    frontend_proc = subprocess.Popen(
        ["npm", "run", "dev", "--", "--port", "5173"],
        cwd="frontend",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    try:
        wait_for_url("http://127.0.0.1:8000/api/v1/health")
        wait_for_url("http://127.0.0.1:5173/")

        t0 = time.monotonic()
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path="/usr/bin/google-chrome",
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )

            # Context 1: Public Finder
            pub_ctx = browser.new_context()
            page = pub_ctx.new_page()
            page.goto("http://127.0.0.1:5173/", wait_until="networkidle")
            page.get_by_test_id("system-health-badge").wait_for()
            assert "connected" in page.get_by_test_id("system-health-badge").inner_text().lower()

            # Switch language EN -> TE -> HI -> EN
            page.get_by_label("Language").select_option("te")
            page.get_by_role("heading", name="సంగమ్ సహాయక్").wait_for()
            page.get_by_label("Language").select_option("hi")
            page.get_by_role("heading", name="संगम सहायक").wait_for()
            page.get_by_label("Language").select_option("en")

            # Helpdesk directory shows all 4 seeded desks
            page.goto("http://127.0.0.1:5173/helpdesks", wait_until="networkidle")
            page.get_by_role("heading", name="Ghat 12 Helpdesk").wait_for()
            page.get_by_role("heading", name="Police Control Room").wait_for()

            # Public search for approved alert (no name leaked!) vs non-missing child (no results)
            page.goto("http://127.0.0.1:5173/found-someone", wait_until="networkidle")
            page.get_by_placeholder("Clothing / Physical desc").fill("Pink frock")
            page.get_by_role("button", name="Search Approved Alerts").click()
            page.get_by_text("No approved public alert matches your description right now").wait_for()

            page.get_by_placeholder("Clothing / Physical desc").fill("Yellow t-shirt")
            page.get_by_placeholder("Found Zone").fill("Ghat 12")
            page.get_by_role("button", name="Search Approved Alerts").click()
            page.get_by_text("Alert MR-").wait_for()
            body_text = page.locator("body").inner_text()
            assert "Aarav" not in body_text

            # Submit public found tip
            page.get_by_role("button", name="Submit Found Tip for This Alert").click()
            page.get_by_placeholder("e.g. Boy approx 7 years old wearing yellow t-shirt, speaking Telugu").fill(
                "Child spotted near Ghat 12 pillar wearing yellow tee"
            )
            page.get_by_role("button", name="Send Found Tip").click()
            page.get_by_text("Found Tip Recorded").wait_for()
            pub_ctx.close()

            # Context 2: Family Guardian
            fam_ctx = browser.new_context()
            fpage = fam_ctx.new_page()
            fpage.goto("http://127.0.0.1:5173/family", wait_until="networkidle")
            fpage.get_by_label("Mobile Number").fill("+919800000001")
            fpage.get_by_role("button", name="Send Verification Code").click()
            fpage.get_by_label("6-Digit OTP Code").fill("123456")
            fpage.get_by_role("button", name="Verify & Continue").click()
            fpage.get_by_role("heading", name="My Family Dashboard").wait_for()
            fpage.get_by_text("Aarav Sharma").wait_for()
            fpage.get_by_text("Dadi Kamala").wait_for()
            fam_ctx.close()

            # Context 3: Officer / Staff Dashboard, Cases, Analytics, Audit
            off_ctx = browser.new_context()
            opage = off_ctx.new_page()
            opage.goto("http://127.0.0.1:5173/staff/login", wait_until="networkidle")
            opage.get_by_label("Official Email").fill("officer1@sangam.org")
            opage.get_by_label("Password").fill("DemoStaff2026!")
            opage.get_by_role("button", name="Sign In").click()
            opage.get_by_role("heading", name="Inspector Rao").wait_for()

            opage.goto("http://127.0.0.1:5173/staff/analytics", wait_until="networkidle")
            opage.get_by_text("5 / 20").wait_for()

            opage.goto("http://127.0.0.1:5173/staff/cases", wait_until="networkidle")
            opage.get_by_text("ESCALATED").first.wait_for()

            opage.goto("http://127.0.0.1:5173/staff/audit", wait_until="networkidle")
            opage.get_by_text("CASE_HANDOVER_COMPLETED").first.wait_for()
            off_ctx.close()

            browser.close()

        elapsed = round(time.monotonic() - t0, 2)
        print(f"E2E_PLAYWRIGHT_ALL_SCENARIOS_PASSED in {elapsed}s")
    finally:
        frontend_proc.terminate()
        backend_proc.terminate()
        frontend_proc.wait(timeout=5)
        backend_proc.wait(timeout=5)


if __name__ == "__main__":
    main()
