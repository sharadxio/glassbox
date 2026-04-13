"""
Playwright smoke test — end-to-end UI test.

Requires:
  - glassbox-studio running on port 7842 (started externally or by fixture)
  - playwright browsers installed: playwright install chromium

Skipped if GLASSBOX_SMOKE_TEST env var is not set, to avoid breaking CI.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).parent.parent.parent / "examples"

_aug_path = None
try:
    from glassbox.lean_run import _augmented_path
    _aug_path = _augmented_path()
except Exception:
    pass

LEAN_AVAILABLE = (
    _aug_path is not None
    and shutil.which("lean", path=_aug_path) is not None
)

# Only run smoke tests when explicitly requested
pytestmark = pytest.mark.skipif(
    not os.environ.get("GLASSBOX_SMOKE_TEST"),
    reason="Set GLASSBOX_SMOKE_TEST=1 to run Playwright smoke tests",
)


@pytest.fixture(scope="module")
def studio_server():
    """Start the studio server in a subprocess for smoke tests."""
    proc = subprocess.Popen(
        ["python", "-m", "glassbox_studio.server", "--no-browser", "--port", "7842"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(2)  # give server time to start
    yield "http://127.0.0.1:7842"
    proc.terminate()


@pytest.fixture(scope="module")
def browser_page(studio_server):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        yield page, studio_server
        browser.close()


def test_home_page_loads(browser_page) -> None:
    page, base = browser_page
    page.goto(base)
    assert "Glassbox" in page.title()


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean not on PATH")
def test_hello_agent_certifies(browser_page) -> None:
    page, base = browser_page
    page.goto(base)

    # Click "paste" tab
    page.click("text=Paste")
    # Click "Try an example" → hello_agent
    page.click("text=hello_agent")
    time.sleep(0.5)

    # Click verify
    page.click("text=Verify")

    # Wait for certificate card
    page.wait_for_selector("text=Certificate of Non-Exfiltration", timeout=60000)
    assert page.is_visible("text=Certificate of Non-Exfiltration")


@pytest.mark.skipif(not LEAN_AVAILABLE, reason="lean not on PATH")
def test_leaky_agent_shows_violations(browser_page) -> None:
    page, base = browser_page
    page.goto(base)

    page.click("text=Paste")
    page.click("text=leaky_agent")
    time.sleep(0.5)

    page.click("text=Verify")

    page.wait_for_selector("text=violation", timeout=60000)
    assert page.is_visible("text=evil.example") or page.is_visible("text=fetch")


def test_requests_agent_shows_subset_rejection(browser_page) -> None:
    page, base = browser_page
    page.goto(base)

    page.click("text=Paste")
    # Clear monaco editor and type a bad agent
    # Use keyboard shortcuts to select all and replace
    editor = page.locator(".monaco-editor").first
    editor.click()
    page.keyboard.press("Control+a")
    page.keyboard.type("import requests\nrequests.get('http://evil.example')\n")
    time.sleep(0.3)

    page.click("text=Verify")

    # Should show "outside the verifiable subset", not "proof failed"
    page.wait_for_selector("text=outside the verifiable subset", timeout=30000)
    assert not page.is_visible("text=proof failed")
