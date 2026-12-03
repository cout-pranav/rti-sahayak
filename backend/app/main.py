"""FastAPI entrypoint for RTI Sahayak — Phase 0 Cloud Readiness."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.api.admin import router as admin_router
from app.api.pios import router as pios_router
from app.api.rtis import router as rtis_router
from app.auth.router import router as auth_router
from app.core.config import get_settings
from app.ws.voice import router as voice_ws_router

settings = get_settings()

app = FastAPI(
    title="RTI Sahayak — Voice-First RTI Assistant",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Authorization"],
)

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(rtis_router)
app.include_router(pios_router)
app.include_router(voice_ws_router)


@app.get("/api/health")
async def health_check() -> dict[str, str | bool]:
    """Zero-cost configuration readiness endpoint."""
    cfg = get_settings()
    ai_backend = "vertexai" if cfg.google_genai_use_vertexai else "ai_studio"
    vertexai_configured = bool(
        cfg.google_genai_use_vertexai
        and cfg.google_cloud_project
        and cfg.google_cloud_location
    )
    return {
        "status": "ok",
        "service": "rti-sahayak",
        "stage": "phase-0-cloud-ready",
        "environment": cfg.environment,
        "ai_backend": ai_backend,
        "vertexai_configured": vertexai_configured,
        "region": cfg.google_cloud_location,
        "gcs_bucket_configured": bool(cfg.gcs_bucket_name),
    }


@app.get("/", response_class=HTMLResponse)
async def landing_page() -> str:
    """Mobile-first Phase-0 status landing page."""
    cfg = get_settings()
    region = cfg.google_cloud_location or "asia-south1"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RTI Sahayak — Voice-First RTI Filing Assistant (India)</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #f8fafc;
      --card: #ffffff;
      --text: #0f172a;
      --muted: #475569;
      --accent: #0f766e;
      --accent-soft: #ccfbf1;
      --border: #e2e8f0;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      padding: 1.25rem;
    }}
    main {{
      max-width: 640px;
      margin: 2rem auto;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 1.75rem;
      box-shadow: 0 4px 20px rgba(15, 23, 42, 0.06);
    }}
    .badge {{
      display: inline-block;
      background: var(--accent-soft);
      color: var(--accent);
      font-weight: 600;
      font-size: 0.85rem;
      padding: 0.3rem 0.75rem;
      border-radius: 999px;
      margin-bottom: 1rem;
    }}
    h1 {{
      font-size: 1.55rem;
      margin: 0 0 0.5rem;
    }}
    p {{ color: var(--muted); margin: 0 0 1rem; }}
    .disclaimer {{
      background: #f1f5f9;
      border-left: 4px solid var(--accent);
      padding: 0.85rem 1rem;
      border-radius: 8px;
      font-size: 0.92rem;
      color: var(--text);
      margin: 1.25rem 0;
    }}
    .actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem;
      margin-top: 1.25rem;
    }}
    a.btn {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-height: 48px;
      padding: 0 1.15rem;
      border-radius: 10px;
      text-decoration: none;
      font-weight: 600;
      border: 1px solid var(--border);
      color: var(--text);
      background: #fff;
    }}
    a.btn.primary {{
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }}
  </style>
</head>
<body>
  <main>
    <span class="badge">Cloud Run · {region} · Vertex AI Ready</span>
    <h1>RTI Sahayak — Voice-First RTI Filing Assistant (India)</h1>
    <p>
      Phase-0 cloud deployment is live. This service powers the RTI Act, 2005
      voice-first drafting, compliance linting, PIO routing, and tracking pipeline.
    </p>
    <div class="disclaimer">
      <strong>Disclaimer:</strong> Citizen RTI Act, 2005 drafting assistant —
      not a government portal or legal representation.
    </div>
    <div class="actions">
      <a class="btn primary" href="/api/health">Health Status JSON</a>
      <a class="btn" href="/docs">OpenAPI Docs</a>
    </div>
  </main>
</body>
</html>
"""

