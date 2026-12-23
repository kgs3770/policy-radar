#!/usr/bin/env python
"""Capture PolicyRadar screenshots with headless Chromium (Playwright).

Usage:
    python manage.py runserver 127.0.0.1:8765 --noreload &
    python scripts/capture_screenshots.py --base-url http://127.0.0.1:8765

Outputs (1440x900 viewport, 2x device scale -> 2880x1800 PNG):
    docs/screenshots/01_dashboard.png
    docs/screenshots/02_network.png
    docs/screenshots/03_topics.png
    docs/screenshots/04_trends_report.png
    docs/screenshots/05_bill_detail.png
    docs/screenshots/06_bills_list.png
    docs/screenshots/07_report.png
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"


def wait_idle(page, ms=900):
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(ms)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8765")
    parser.add_argument("--bill-id", default="", help="specific bill id for the detail screenshot")
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--scale", type=int, default=2)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    console_errors: list[tuple[str, str]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=args.scale)
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append((page.url, m.text)) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append((page.url, "pageerror: " + str(e))))

        # 1. dashboard
        page.goto(base + "/", wait_until="networkidle")
        wait_idle(page, 1200)
        page.screenshot(path=str(out / "01_dashboard.png"))
        page.screenshot(path=str(out / "_dashboard_full.png"), full_page=True)

        # 2. network
        page.goto(base + "/network/", wait_until="networkidle")
        wait_idle(page, 3800)  # let the force simulation settle
        page.screenshot(path=str(out / "02_network.png"))

        # 3. topics
        page.goto(base + "/topics/", wait_until="networkidle")
        wait_idle(page, 1800)
        page.screenshot(path=str(out / "03_topics.png"))

        # 4. trends
        page.goto(base + "/trends/?kw=%EC%A0%84%EC%84%B8%EC%82%AC%EA%B8%B0", wait_until="networkidle")
        wait_idle(page, 1500)
        page.screenshot(path=str(out / "04_trends_report.png"))
        page.screenshot(path=str(out / "_trends_full.png"), full_page=True)

        # 5. bill detail (default: a well connected bill with vote + party breakdown)
        bill_id = args.bill_id
        if not bill_id:
            page.goto(base + "/bills/?sort=yes&age=22", wait_until="networkidle")
            bill_id = page.eval_on_selector(".bills-table td.title a", "el => el.getAttribute('href').split('/').filter(Boolean).pop()")
        page.goto(base + f"/bills/{bill_id}/", wait_until="networkidle")
        wait_idle(page, 1500)
        page.screenshot(path=str(out / "05_bill_detail.png"))
        page.screenshot(path=str(out / "_bill_detail_full.png"), full_page=True)

        # 6. bills list
        page.goto(base + "/bills/", wait_until="networkidle")
        wait_idle(page, 600)
        page.screenshot(path=str(out / "06_bills_list.png"))

        # 7. report
        page.goto(base + "/report/", wait_until="networkidle")
        wait_idle(page, 500)
        page.screenshot(path=str(out / "07_report.png"))

        browser.close()

    print(json.dumps({"bill_id": bill_id, "console_errors": console_errors}, ensure_ascii=False, indent=2))
    return 0 if not console_errors else 1


if __name__ == "__main__":
    sys.exit(main())
