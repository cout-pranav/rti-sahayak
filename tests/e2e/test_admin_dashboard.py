"""End-to-end Playwright test for Admin Login -> Dashboard -> User Detail."""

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
from playwright.sync_api import Page, expect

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


@pytest.fixture(scope="module")
def vite_server() -> str:
    port = _find_free_port()
    npm_cmd = shutil.which("npm") or shutil.which("npm.cmd") or "npm"
    proc = subprocess.Popen(
        [npm_cmd, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(FRONTEND_DIR),
        env={**os.environ, "BROWSER": "none"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        _wait_for_server(url)
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_admin_login_dashboard_and_user_detail(page: Page, vite_server: str) -> None:
    """Admin logs in at /admin/login, views /admin KPIs, and inspects /admin/users/:userId."""
    is_admin_logged_in = False

    def handle_auth_me(route):
        if is_admin_logged_in:
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "id": "admin-1",
                        "email": "admin@example.com",
                        "role": "admin",
                        "preferred_language": "en",
                    }
                ),
            )
        else:
            route.fulfill(status=401, content_type="application/json", body=json.dumps({"detail": "Not authenticated"}))

    def handle_admin_login(route):
        nonlocal is_admin_logged_in
        is_admin_logged_in = True
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"id": "admin-1", "email": "admin@example.com", "role": "admin"}),
        )

    page.route("**/api/auth/me", handle_auth_me)
    page.route("**/api/admin/auth/login", handle_admin_login)
    page.route(
        "**/api/admin/overview",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "total_users": 12,
                    "active_users": 8,
                    "requests_over_time": [{"date": "2026-12-03", "count": 5}],
                    "stage_funnel": {"draft": 4, "confirmed": 4},
                    "avg_latency_ms": 340.5,
                    "total_input_tokens": 1200,
                    "total_output_tokens": 600,
                    "total_est_cost_usd": 0.0123,
                    "lint_pass_rate": 0.95,
                    "pio_verified_rate": 0.88,
                }
            ),
        ),
    )
    page.route(
        "**/api/admin/users?*",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "total": 1,
                    "page": 1,
                    "page_size": 20,
                    "items": [
                        {
                            "id": "u-1",
                            "email_masked": "as***@example.com",
                            "phone_masked": "******3210",
                            "role": "citizen",
                            "preferred_language": "hi",
                            "created_at": "2026-12-03T10:00:00Z",
                            "rti_count": 2,
                            "eval_run_count": 3,
                            "avg_latency_ms": 310.0,
                            "total_est_cost_usd": 0.0045,
                        }
                    ],
                }
            ),
        ),
    )
    page.route(
        "**/api/admin/users/u-1*",
        lambda route: route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(
                {
                    "user": {
                        "id": "u-1",
                        "email_masked": "as***@example.com",
                        "phone_masked": "******3210",
                        "role": "citizen",
                        "preferred_language": "hi",
                        "created_at": "2026-12-03T10:00:00Z",
                        "debug_unmasked": False,
                    },
                    "rtis": [
                        {
                            "id": "rti-1",
                            "status": "draft",
                            "spoken_language": "hi",
                            "output_language": "en",
                            "pio_confidence": "verified",
                            "created_at": "2026-12-03T10:05:00Z",
                        }
                    ],
                    "agent_breakdown": [
                        {
                            "agent_name": "FactExtractor",
                            "run_count": 3,
                            "success_rate": 1.0,
                            "avg_latency_ms": 310.0,
                            "total_est_cost_usd": 0.0045,
                        }
                    ],
                    "agent_eval_runs": [],
                }
            ),
        ),
    )

    page.goto(f"{vite_server}/admin/login")
    page.get_by_label("Admin Email").fill("admin@example.com")
    page.get_by_label("Password").fill("AdminPassword123!")
    page.get_by_role("button", name="Sign In as Admin").click()

    expect(page.get_by_role("heading", name="Admin Observability")).to_be_visible()
    expect(page.get_by_text("12 / 8")).to_be_visible()
    expect(page.get_by_text("as***@example.com")).to_be_visible()

    page.get_by_role("link", name="Inspect").click()
    expect(page.get_by_role("heading", name="User Detail")).to_be_visible()
    expect(page.get_by_text("FactExtractor")).to_be_visible()
    expect(page.get_by_text("rti-1")).to_be_visible()
