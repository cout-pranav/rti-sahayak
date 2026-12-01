"""Phase-0 backend health, landing page, and config tests."""

import httpx
from httpx import ASGITransport

from app.core.config import Settings
from app.main import app


async def test_health_endpoint_returns_ok() -> None:
    """GET /api/health returns 200 with expected readiness keys."""
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "rti-sahayak"
    assert payload["ai_backend"] == "vertexai"


async def test_root_landing_page_renders_html() -> None:
    """GET / renders the Phase-0 HTML landing page."""
    async with httpx.AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "RTI Sahayak" in response.text


def test_cors_origins_parsing() -> None:
    """Settings.cors_origins_list splits comma-separated origins cleanly."""
    cfg = Settings(cors_origins="https://a.example, https://b.example")
    assert cfg.cors_origins_list == ["https://a.example", "https://b.example"]

