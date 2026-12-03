"""Component and accessibility tests for CapturePage and ConfirmPage."""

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


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args: dict) -> dict:
    return {
        **browser_type_launch_args,
        "args": [
            *browser_type_launch_args.get("args", []),
            "--use-fake-device-for-media-stream",
            "--use-fake-ui-for-media-stream",
        ],
    }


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


def test_capture_page_language_pill_and_facts_card(page: Page, frontend_url: str) -> None:
    """Verify CapturePage renders mic orb, language selector pill, and collapsible facts card."""
    page.goto(f"{frontend_url}/__test__/components/capture-page", wait_until="networkidle")

    expect(page.get_by_test_id("voice-state-label")).to_have_text("Tap to Speak")
    expect(page.get_by_test_id("voice-waveform")).to_be_visible()

    en_btn = page.get_by_role("button", name="English (EN)")
    en_btn.click()
    expect(en_btn).to_have_attribute("aria-pressed", "true")

    mr_btn = page.get_by_role("button", name="मराठी (MR)")
    mr_btn.click()
    expect(mr_btn).to_have_attribute("aria-pressed", "true")

    expect(page.get_by_text("3/5 captured")).to_be_visible()
    toggle_btn = page.get_by_role("button", name="Toggle extracted facts")
    toggle_btn.click()
    expect(page.get_by_text("PWD Maharashtra")).to_be_hidden()
    toggle_btn.click()
    expect(page.get_by_text("PWD Maharashtra")).to_be_visible()


def test_confirm_page_badges_and_manual_edit(page: Page, frontend_url: str) -> None:
    """Verify ConfirmPage displays Legal Linter Badges and supports inline manual editing."""
    page.goto(f"{frontend_url}/__test__/components/confirm-page", wait_until="networkidle")

    expect(page.get_by_text("Section 6(1) & 2(f) Objective")).to_be_visible()
    expect(page.get_by_text("≤500 Words")).to_be_visible()
    expect(page.get_by_text("Section 8(1)(j) Privacy Screened")).to_be_visible()

    page.get_by_role("button", name="Edit Manually").click()
    textarea = page.get_by_label("Edit questions (one per line)")
    textarea.fill("Please provide certified copies of the MG Road repair work order.")
    page.get_by_role("button", name="Save Changes").click()

    expect(page.get_by_text("Please provide certified copies of the MG Road repair work order.")).to_be_visible()


def test_voice_pages_a11y(page: Page, frontend_url: str) -> None:
    """Run axe-core accessibility checks on capture-page and confirm-page."""
    axe = Axe()
    for fixture in ("capture-page", "confirm-page"):
        page.goto(f"{frontend_url}/__test__/components/{fixture}", wait_until="networkidle")
        results = axe.run(page)
        serious = [
            v for v in results.response.get("violations", [])
            if v.get("impact") in ("critical", "serious")
        ]
        assert serious == [], f"A11y violations on {fixture}: {serious}"
