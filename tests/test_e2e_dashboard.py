"""Playwright E2E browser verification for the GT Intel Studio Next.js dashboard."""

from __future__ import annotations

import os
import subprocess
import time
import urllib.request

import pytest
from playwright.sync_api import sync_playwright

API_URL = "http://127.0.0.1:8718"
UI_URL = "http://127.0.0.1:3000"


def _is_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as resp:
            return resp.status < 500
    except Exception:
        return False


def test_dashboard_e2e_navigation_and_controls():
    if not (_is_up(f"{API_URL}/api/health") and _is_up(UI_URL)):
        pytest.skip("Dashboard servers not running on 127.0.0.1:8718 and 127.0.0.1:3000")

    console_errors: list[str] = []
    page_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        page.goto(UI_URL, wait_until="networkidle")
        page.wait_for_selector("text=GT Intel Studio")
        page.wait_for_selector("button:has-text('GENERATE DOCUMENTARY')")

        # Check model selector contains 718 Cayman GT4 and 992 GT3
        model_opts = page.locator("select[aria-label='Porsche GT Model'] option").all_text_contents()
        assert any("718 Cayman GT4" in t for t in model_opts)
        assert any("992.1" in t for t in model_opts)

        # Navigate across dashboard tabs
        for tab_prefix in ("Source Library", "Knowledge Base", "Storyboard", "QA Verification", "Exports"):
            page.locator(f"button:has-text('{tab_prefix}')").click()
            page.wait_for_timeout(150)

        assert not page_errors, f"Uncaught page errors: {page_errors}"
        assert not console_errors, f"Console errors: {console_errors}"
        browser.close()
