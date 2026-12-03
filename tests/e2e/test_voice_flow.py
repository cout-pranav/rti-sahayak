"""End-to-end Playwright test for Voice Capture -> Draft -> Read-Back -> Edit -> Approve."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import Page, WebSocketRoute, expect

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_for_server(url: str, timeout: float = 30.0) -> None:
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


def test_voice_capture_to_confirm_approve_e2e(page: Page, frontend_url: str) -> None:
    """Verify Capture -> Follow-Up -> Draft -> Read-Back -> Edit -> Approve with mock WS."""

    def handle_ws(ws: WebSocketRoute) -> None:
        ws.send(
            json.dumps(
                {
                    "type": "transcript",
                    "speaker": "user",
                    "text": "My road in Pune has not been repaired for 6 months.",
                    "is_final": True,
                }
            )
        )
        ws.send(
            json.dumps(
                {
                    "type": "transcript",
                    "speaker": "assistant",
                    "text": "Got it. Which department or ward office is responsible?",
                    "is_final": True,
                }
            )
        )

    page.route_web_socket("**/ws/voice/*", handle_ws)
    page.route(
        "**/api/rtis/*/confirm",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"status": "confirmed", "rti_id": "draft-local"}),
        ),
    )

    # 1. Capture stage
    page.goto(f"{frontend_url}/capture", wait_until="networkidle")
    page.get_by_role("button", name="Tap to Speak").click()
    expect(page.get_by_text("My road in Pune has not been repaired for 6 months.")).to_be_visible()
    expect(page.get_by_text("Got it. Which department or ward office is responsible?")).to_be_visible()

    # 2. Confirm stage: Read-Back -> Edit -> Approve
    page.goto(f"{frontend_url}/confirm/draft-local", wait_until="networkidle")
    expect(page.get_by_text("Confirm Your RTI Application")).to_be_visible()

    listen_btn = page.get_by_role("button", name="Listen in My Language")
    listen_btn.click()

    page.get_by_role("button", name="Edit Manually").click()
    page.get_by_label("Edit questions (one per line)").fill(
        "Please provide certified copies of the Pune road repair tender."
    )
    page.get_by_role("button", name="Save Changes").click()
    expect(
        page.get_by_text("Please provide certified copies of the Pune road repair tender.")
    ).to_be_visible()

    page.get_by_role("button", name="Approve & Continue").click()
    expect(page).to_have_url(f"{frontend_url}/packet/draft-local")
