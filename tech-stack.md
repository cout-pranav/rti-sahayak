# Technical Stack & Architecture

> **Scope**: [project-scope.md](./project-scope.md) · **MVP Tiers**: [MVP.md](./MVP.md) · **Plans**: [implementation-plan-agent.md](./implementation-plan-agent.md) | [implementation-plan-application.md](./implementation-plan-application.md)

## 1. Stack Summary

| Layer | Technology | Key Notes |
| :--- | :--- | :--- |
| **Frontend** | React 19 + TypeScript + Vite, React Router v7, TanStack Query v5, Tailwind CSS + `shadcn/ui` | Mobile-first SPA; Web Audio `AudioWorklet` (16 kHz PCM WebSocket from **MVP 1**); Noto Sans Indic fonts; `bun`/`pnpm`. |
| **Backend** | Python 3.12+ (`uv`), FastAPI, Uvicorn, Pydantic v2 (`pydantic-settings`) | Async REST API + WebSocket voice gateway. |
| **Auth** | Native FastAPI Cookie DB-Session Auth *(replaces JS-only `better-auth`)* | Opaque `secrets.token_urlsafe(32)` token → SHA-256 hash stored in DB `sessions` table; `HttpOnly`, `Secure`, `SameSite=Lax` cookie (`rti_session`); `pwdlib[argon2]`; `users.role` (`'citizen' \| 'admin'`), `require_admin` guard, separate `/admin/login`, env-based `seed_admin.py`; optional `authlib` (Google OAuth); CSRF check; Guest-First → Claim Draft on signup. |
| **Agent Orchestration & Deployment** | **Google ADK** | Root orchestrator, state transitions, bidirectional **Gemini Live API** voice streaming, deployed on **Cloud Run** (optional **Vertex AI Agent Engine** at MVP 5). |
| **Typed Specialist Agents** | **Pydantic AI** (on text-mode **Gemini Flash**) | Deterministic JSON agents/tools invoked by ADK/FastAPI: `FactExtractor`, `RTIDrafter`, `LegalLinter`, `PIORouter`, `ReplyTracker` (Vision), `AppealDrafter`. |
| **Database** | **SQLite (`aiosqlite`)** local → **Turso (`libSQL`)** Free Tier on Cloud Run | SQLAlchemy 2.0 + Alembic + built-in **FTS5** for curated PIO directory + `agent_eval_runs` table for PII-safe per-user agent telemetry; zero idle Cloud SQL cost; dialect-portable to Postgres later. *(GCP-only alt: SQLite + Litestream → GCS, `max-instances=1`.)* |
| **Object Storage** | Local `./storage/` (dev) → **Google Cloud Storage (GCS)** (`asia-south1`) | RTI/Appeal PDFs, BPL proofs, PIO replies; 72-hr auto-delete lifecycle on raw audio for PII hygiene. |
| **PDF / Fee / Cron / Channels** | `WeasyPrint` + Noto Indic fonts (MVP 3); UPI Intent / Razorpay + BPL ₹0 (MVP 4); Cloud Scheduler free tier (MVP 4); Meta WhatsApp Cloud API + Exotel/Twilio (MVP 5) | Activated incrementally by MVP tier. |
| **Deployment** | Docker + **Google Cloud Run** (`asia-south1`, `min-instances=0`, `timeout=900s`, WebSockets) + **Secret Manager** | Unified FastAPI + ADK container for MVP 1–4; static frontend on Firebase Hosting / Cloudflare Pages (\$0) or mounted on FastAPI. |

## 2. Gemini Live API Decision & Cost Model
- **Decision**: Use **Gemini Live API from MVP 1** for dev/prototyping (single unified WebSocket voice pipeline across all tiers; no throwaway clip-upload rewrite).
- **Pricing Reference**: Audio In ~\$3/1M tokens (~\$0.005/min), Audio Out ~\$12/1M tokens (~\$0.018/min); **Google AI Studio Free Tier = \$0** for dev/demos.
- **Realistic Paid Cost**: ~\$0.04–\$0.08/RTI (~₹3.5–₹7) for a 3–4 min multi-turn call (including per-turn context accumulation).
- **Guardrails**: Keep PIO lookups, legal drafting, and linting in cheap text-mode **Gemini Flash** (outside Live audio context); close WebSocket immediately on confirm.
- **Est. Monthly Cloud Cost**: **\$0/mo** in dev/hackathon (Cloud Run + Turso + GCS + AI Studio free tiers); **~\$10–\$20/mo** at ~250 RTIs/mo pilot scale.

## 3. Unified Python Testing Strategy (`uv run pytest`)

| Layer | Tools | Scope |
| :--- | :--- | :--- |
| **Backend, DB & Auth** | `pytest`, `pytest-asyncio`, `pytest-cov`, `httpx` (`AsyncClient`) | REST routes, WebSocket gateway, in-memory SQLite + FTS5, cookie DB-session expiry/revocation & CSRF. |
| **Agents & Legal Evals** | `Pydantic AI` (`TestModel`/`FunctionModel`), `Google ADK` (`AgentEvaluator`) | \$0 deterministic zero-hallucination, Section 6(1)/8(1)(j), and tool-trajectory tests + `@pytest.mark.live` Gemini evals. |
| **Frontend E2E** | `pytest-playwright` | Real Chromium/WebKit flows, mobile viewports, fake mic WAV fixtures (`--use-fake-device-for-media-stream`), PDF downloads. |
| **Component & A11y** | `pytest-playwright` + dev-only `/__test__/components/<name>` harness + `axe-playwright-python` | Isolated React/`shadcn/ui` props, states, keyboard nav, and WCAG checks—all inside `pytest`. *(JS `Vitest` strictly optional.)* |

## 4. Tech Activation by MVP Tier

| Tier | Frontend | Backend / DB / Auth | Agents & Testing | Cloud / Ops |
| :--- | :--- | :--- | :--- | :--- |
| **MVP 1** | React + Vite + Tailwind + `shadcn/ui` + `AudioWorklet` PCM WS | FastAPI + WS gateway + local SQLite | ADK + Gemini Live + Pydantic AI (`FactExtractor`, `RTIDrafter`) + `pytest`/`playwright` smoke | Local Docker / single Cloud Run |
| **MVP 2** | Voice read-back/edit UI + Router v7 + TanStack Query + `/admin/login` & `/admin` dashboard | Native Cookie DB-Session Auth (`pwdlib` + `sessions` + `role`/`require_admin`) + `agent_eval_runs` + `seed_admin.py` | Multi-turn ADK follow-ups + `LegalLinter` + `VoiceConfirm` + per-agent telemetry recorder + auth/admin/mock-mic E2E | Cloud Run WS timeout + Secret Manager |
| **MVP 3** | PIO badge/search drawer + PDF packet view | SQLite FTS5 curated PIOs + `WeasyPrint` + GCS | `PIORouter` (FTS5 + LLM) + bilingual drafting + PDF tests | Turso (`libSQL`) + GCS + 72-hr audio TTL |
| **MVP 4** | 7-lang UI + ₹10 UPI/BPL + 30-day tracker + reply upload | Filing/tracker tables + payment webhook + cron endpoint | 7-lang tuning + `ReplyTracker` (Gemini Vision) + tracker tests | Cloud Scheduler daily statutory check |
| **MVP 5** | First Appeal escalation view | WhatsApp Cloud API webhook + Exotel/Twilio WS bridge | `AppealDrafter` (Sec 19(1)) + omnichannel ADK runner | Optional split to Vertex AI Agent Engine |
