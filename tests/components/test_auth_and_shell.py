"""Component and accessibility tests for AppShell, Login, Signup, and SaveAccountModal."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page, expect

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_server(url: str, timeout: float = 20.0) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with opener.open(url, timeout=1.0) as resp:
                if resp.status < 500:
                    return
        except Exception:
            time.sleep(0.25)
    raise TimeoutError(f"Vite dev server did not become ready at {url}")


@pytest.fixture(scope="module")
def frontend_url() -> str:
    env_url = os.getenv("FRONTEND_URL")
    if env_url:
        return env_url.rstrip("/")

    port = _find_free_port()
    url = f"http://127.0.0.1:{port}"
    bun_cmd = shutil.which("bun") or "bun"
    proc = subprocess.Popen(
        [bun_cmd, "run", "dev", "--port", str(port), "--host", "127.0.0.1"],
        cwd=str(FRONTEND_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for_server(url)
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture()
def mobile_page(page: Page) -> Page:
    page.set_viewport_size({"width": 390, "height": 844})
    return page


def test_mobile_shell_stepper_and_touch_targets(mobile_page: Page, frontend_url: str) -> None:
    """Verify mobile-first AppShell renders 5-stage stepper, bottom bar, and >=48px targets."""
    mobile_page.goto(frontend_url, wait_until="networkidle")

    stepper = mobile_page.get_by_role("navigation", name="RTI filing stages")
    expect(stepper).to_be_visible()
    expect(stepper.get_by_text("Capture")).to_be_visible()
    expect(stepper.get_by_text("File & Track")).to_be_visible()

    bottom_nav = mobile_page.get_by_role("navigation", name="Primary navigation")
    expect(bottom_nav).to_be_visible()
    speak_link = bottom_nav.get_by_role("link", name="Speak")
    box = speak_link.bounding_box()
    assert box is not None and box["height"] >= 48


def test_login_page_form_and_a11y(mobile_page: Page, frontend_url: str) -> None:
    """Verify /login form renders, accepts input, and has zero WCAG violations."""
    mobile_page.goto(f"{frontend_url}/__test__/components/login-page", wait_until="networkidle")

    expect(mobile_page.get_by_role("button", name="Sign In")).to_be_visible()
    mobile_page.get_by_label("Phone Number or Email").fill("citizen@example.com")
    mobile_page.get_by_label("Password").fill("strongpass123")
    expect(mobile_page.get_by_role("button", name="Sign In")).to_be_enabled()

    results = Axe().run(mobile_page)
    assert results.violations_count == 0, results.generate_report()


def test_signup_page_form_and_a11y(mobile_page: Page, frontend_url: str) -> None:
    """Verify /signup form renders, accepts input, and has zero WCAG violations."""
    mobile_page.goto(f"{frontend_url}/__test__/components/signup-page", wait_until="networkidle")

    expect(mobile_page.get_by_role("button", name="Create Account")).to_be_visible()
    mobile_page.get_by_label("Full Name (optional)").fill("Asha Devi")
    mobile_page.get_by_label("Phone Number or Email").fill("+919876543210")
    mobile_page.get_by_label("Password (min 8 characters)").fill("strongpass123")
    expect(mobile_page.get_by_role("button", name="Create Account")).to_be_enabled()

    results = Axe().run(mobile_page)
    assert results.violations_count == 0, results.generate_report()


def test_save_account_modal_a11y(mobile_page: Page, frontend_url: str) -> None:
    """Verify Save & Track Account Modal renders and passes WCAG checks."""
    mobile_page.goto(
        f"{frontend_url}/__test__/components/save-account-modal",
        wait_until="networkidle",
    )
    expect(mobile_page.get_by_role("heading", name="Save & Track Your RTI")).to_be_visible()

    results = Axe().run(mobile_page)
    assert results.violations_count == 0, results.generate_report()
