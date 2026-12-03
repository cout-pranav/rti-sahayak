# Application Implementation Plan (Frontend + Backend + DB + Auth)

> **Scope**: [project-scope.md](./project-scope.md) · **MVP**: [MVP.md](./MVP.md) · **Stack**: [tech-stack.md](./tech-stack.md) · **Agent Plan**: [implementation-plan-agent.md](./implementation-plan-agent.md)

## Monorepo Layout & Agent Seams
```text
backend/app/    { main.py, core/, models/, schemas/, auth/, api/, ws/, services/, agents/ }
backend/        { pyproject.toml, alembic.ini, migrations/, seeds/ }
frontend/src/   { main.tsx, router.tsx, lib/, hooks/, components/, pages/ }
tests/          { backend/, components/, e2e/ }   # Unified `uv run pytest`
docker/         { backend.Dockerfile, frontend.Dockerfile } + docker-compose.yml
```
- **Seams into Agent Plan**: `WS /ws/voice/{rti_id}` ↔ `orchestrator/live_runner.py` · `POST /api/rtis/*` ↔ `FactExtractor/Drafter/Linter/Confirm` · `pio_fts` table ↔ `PIORouterAgent` · `agent_eval_runs` table ↔ `orchestrator/telemetry.py` & `/api/admin/*` · `POST /api/rtis/{id}/reply` & cron ↔ `ReplyTrackerAgent`/`AppealDrafterAgent`.

---

## Phase 0 — Monorepo Skeleton & Dev Tooling *(Foundation)*
- [x] **A0.1** Create `backend/`, `frontend/`, `tests/`, `docker/`, and `.gitignore`.
- [x] **A0.2** Init `backend/pyproject.toml` (`uv`): `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `sqlalchemy[asyncio]`, `aiosqlite`, `alembic`, `pwdlib[argon2]`, `itsdangerous`, `httpx`, `pytest`, `pytest-asyncio`, `pytest-playwright`, `axe-playwright-python`.
- [x] **A0.3** Init `frontend/` (`bun`/`pnpm`): React 19, TypeScript, Vite, React Router v7, TanStack Query v5, Tailwind CSS, `shadcn/ui`.
- [x] **A0.4** Add `core/config.py`, `main.py` (CORS `allow_credentials=True`), and `GET /api/health`.
- [x] **A0.5** Configure Vite dev proxy (`/api`, `/ws` → `:8000`) + `docker-compose.yml` for same-origin dev cookies.

## Phase 1 — Database, Migrations & Curated PIO FTS5 *(SQLite / Turso libSQL)*
- [x] **A1.1** Build async SQLAlchemy 2.0 engine (`core/db.py`) switching via `DATABASE_URL` between local `sqlite+aiosqlite` (WAL + FK pragmas) and **Turso `libSQL`**.
- [x] **A1.2** Define `users` (`id`, `email`, `phone`, `password_hash`, `role` `'citizen' | 'admin'` default `'citizen'`, `full_name`, `preferred_language`, `default_address`, `bpl_card_holder`) and `sessions` (`id`, `token_hash` SHA-256 unique, `user_id`, `expires_at`, `revoked_at`, `user_agent`).
- [x] **A1.3** Define `rti_applications` (`id`, `user_id` nullable, `guest_token_hash`, `status`, `spoken_language`, `output_language`, `facts_json`, `draft_json`, `compliance_json`, `pio_json`, `pio_confidence`, `fee_type`, `payment_status`, `filing_mode`, `registration_or_tracking_no`, `filed_at`, `statutory_due_at`, `is_life_or_liberty`), `rti_milestones`, `attachments` (`PACKET_PDF | BPL_PROOF | PIO_REPLY | APPEAL_PDF`), and `agent_eval_runs` (`id`, `rti_id`, `user_id`, `agent_name`, `stage`, `language`, `latency_ms`, `input_tokens`, `output_tokens`, `est_cost_usd`, `lint_passed`, `pio_confidence`, `eval_score`, `status`, `error_code`, `created_at`).
- [x] **A1.4** Define `pio_directory` + SQLite **FTS5** virtual table (`pio_fts`) with sync triggers (including FAA columns for MVP 5).
- [x] **A1.5** Init async Alembic and create `001_initial_schema`.
- [x] **A1.6** Write idempotent `seeds/seed_pios.py` (top Central Ministries + key State departments across the 7 language regions) and `seeds/seed_admin.py` (idempotent admin seeder reading `ADMIN_EMAIL` / `ADMIN_PASSWORD` from `.env`, Argon2id hash, `role='admin'`).
- [x] **A1.7 — Tests (`tests/backend/test_db_and_fts.py`)**: Migration smoke on in-memory SQLite, FK cascades, and FTS5 ranking checks.

## Phase 2 — Native FastAPI Cookie DB-Session Auth *(Replaces `better-auth`)*
- [x] **A2.1** Build `core/security.py`: `pwdlib[argon2]` hashing, `secrets.token_urlsafe(32)` + SHA-256 hashing, `rti_session` cookie helper (`HttpOnly`, `Secure`, `SameSite=Lax`).
- [x] **A2.2** Build `auth/service.py`: `create_session`, `validate_session` (non-revoked + non-expired + sliding renewal), `revoke_session`, `claim_guest_rtis`.
- [x] **A2.3** Build `auth/dependencies.py`: `get_current_user` (401 on invalid/revoked), `get_optional_user` (guest-first), `require_admin` (`403` for non-admin), and CSRF Origin / `X-CSRF-Token` guard for mutating cookie requests.
- [x] **A2.4** Implement `auth/router.py`: `POST /api/auth/register`, `/login`, `/logout`, `GET /api/auth/me`, plus `POST /api/admin/auth/login` (rejects non-admin roles on admin login route) (+ optional `authlib` Google OAuth).
- [x] **A2.5 — Tests (`tests/backend/test_auth.py`)**: Register/login/me/logout, cookie flags, immediate revocation on logout, expiry rejection, CSRF enforcement, and guest-draft claiming.

## Phase 3 — Backend REST API, Storage & Voice WebSocket Gateway *(MVP 1–3)*
- [x] **A3.1** Build `services/storage.py`: `StorageBackend` protocol with `LocalStorageBackend` (dev) and `GCSStorageBackend` (signed URLs + upload/download/delete).
- [x] **A3.2** Build `ws/voice.py`: `WS /ws/voice/{rti_id}` authenticating session/guest cookie, bridging 16 kHz PCM frames ↔ ADK `LiveRequestQueue`, emitting JSON state events (`transcript`, `facts_updated`, `stage_changed`, `draft_ready`), and closing idle sockets cleanly.
- [x] **A3.3** Implement `api/rtis.py`: `POST/GET /api/rtis`, `GET /api/rtis/{id}`, `PATCH /facts` & `/draft` (manual fallback + re-lint), `POST /confirm` (ownership-checked).
- [x] **A3.4** Implement `api/pios.py`: `GET /api/pios/search` (FTS5) + `PATCH /api/rtis/{id}/pio` (confirm/override).
- [x] **A3.5 — Tests (`tests/backend/test_api_and_ws.py`)**: `httpx.AsyncClient` + `websocket_connect` (mocked ADK runner) verifying user isolation, guest claiming, and WS framing.

## Phase 4 — Frontend Foundation, Routing, Styling & Auth *(Core UI)*
- [x] **A4.1** Configure Tailwind theme (high-contrast mobile-first, ≥48px touch targets), **Noto Sans** Indic fonts, and `shadcn/ui` primitives (`Button`, `Card`, `Badge`, `Dialog`, `Drawer`, `Tabs`, `Alert`, `Progress`, `Input`, `Select`).
- [x] **A4.2** Build typed fetch client (`src/lib/api.ts`) with `credentials: "include"`, CSRF header forwarding, and TanStack Query v5 provider.
- [x] **A4.3** Build `useAuth()` (`["auth", "me"]`), `/login`, `/signup`, and inline **Save & Track Account Modal** for guest-to-user conversion.
- [x] **A4.4** Set up mobile-first app shell (stage stepper + bottom action bar) and React Router v7 routes (`/`, `/capture`, `/confirm/:id`, `/packet/:id`, `/tracker`, `/appeals/:id`, `/login`, `/signup`, `/admin/login`, `/admin`, `/admin/users/:userId`).
- [x] **A4.5** Add dev-only `/__test__/components/:name` harness route for isolated Python `pytest-playwright` component testing.
- [x] **A4.6 — Tests (`tests/components/test_auth_and_shell.py`)**: `pytest-playwright` + `axe-playwright-python` mobile layout, auth form states, and WCAG checks.

## Phase 5 — Live Voice Capture & Confirm UI *(Completes MVP 1–2)*
- [ ] **A5.1** Build Web Audio `AudioWorklet` (`src/lib/audio/`) for 16 kHz PCM capture + buffered PCM playback with tap-to-interrupt barge-in.
- [ ] **A5.2** Build `useVoiceSession` hook managing WS state (`IDLE | CONNECTING | LISTENING | AI_SPEAKING | RECONNECTING | ERROR`), transcript feed, and TanStack Query cache sync.
- [ ] **A5.3** Build `/capture`: large mic orb + waveform, language selector pill (`hi`/`en` → `mr` → 7 langs), collapsible live **Extracted Facts Card** showing captured & missing slots.
- [ ] **A5.4** Build `/confirm/:id`: numbered Section 6(1) draft, green/amber **Legal Linter Badges**, **"Listen in My Language"** read-back + **"Speak a Change"** revision controls, manual edit fallback, and explicit **"Approve & Continue"** button.
- [ ] **A5.5 — Tests (`tests/components/test_voice_ui.py`, `tests/e2e/test_voice_flow.py`)**: `pytest-playwright` with `--use-fake-device-for-media-stream` + mock WS verifying Capture → Follow-Up → Draft → Read-Back → Edit → Approve.

## Phase 5B — Admin Portal & Per-User Agent Performance Dashboard *(Completes MVP 2 Observability)*
- [ ] **A5.6** Verify `seeds/seed_admin.py` CLI + `ADMIN_EMAIL` / `ADMIN_PASSWORD` in `.env.example` (never hardcoded) & `POST /api/admin/auth/login` + `require_admin`.
- [ ] **A5.7** Implement `api/admin.py` (all protected by `Depends(require_admin)`): `GET /api/admin/overview` (total/active users, requests over time, stage drop-off funnel, avg latency, tokens/est. cost, lint pass rate, PIO verified rate), `GET /api/admin/users` (paginated user list with request count, avg eval score, lint rate, est. cost), and `GET /api/admin/users/{user_id}` (user sessions + per-agent `agent_eval_runs` breakdown; PII/transcripts masked by default, optional unmasked debug payload strictly gated by `settings.DEBUG and debug=true`).
- [ ] **A5.8** Build separate `/admin/login` page and `AdminRoute` guard (`user?.role === 'admin'`).
- [ ] **A5.9** Build `/admin` dashboard (KPI cards, stage drop-off, searchable users table) and `/admin/users/:userId` user detail page (RTI list + per-agent eval performance table + dev-only debug toggle hidden in prod).
- [ ] **A5.10 — Tests (`tests/backend/test_admin.py`, `tests/e2e/test_admin_dashboard.py`)**: Test `seed_admin.py` idempotency, citizen `403` on `/api/admin/*` and rejection at `/api/admin/auth/login`, PII masking by default + debug flag rejected when `DEBUG=false`, and Playwright E2E admin login → dashboard → user detail per-agent eval inspection.

## Phase 6 — PIO Routing UI & Print-Ready PDF Packet *(Completes MVP 3)*
- [ ] **A6.1** Build `services/pdf_packet.py` (`WeasyPrint` + Jinja2 + Noto Indic fonts): Page 1 official Section 6(1) RTI letter; Page 2 Speed Post envelope & ₹10/BPL dispatch checklist.
- [ ] **A6.2** Implement `api/packets.py`: `POST /api/rtis/{id}/packet` (generate + store) and `GET /api/rtis/{id}/packet/download` (ownership-checked stream or GCS signed URL).
- [ ] **A6.3** Build **PIO Confirmation Card** (`Verified Directory` vs. `Please Verify Address`, Section 6(3) note, FTS5 search/override drawer).
- [ ] **A6.4** Build `/packet/:id`: English/state-language draft toggle, PDF preview/download, share, and dispatch checklist.
- [ ] **A6.5 — Tests (`tests/backend/test_pdf_packet.py`, `tests/e2e/test_packet_flow.py`)**: Valid PDF output with English + Devanagari text, download auth check, and Playwright packet flow.

## Phase 7 — 7-Language UI, ₹10 UPI / BPL & 30-Day Tracker *(Completes MVP 4)*
- [ ] **A7.1** Add lightweight 7-language UI dictionary (`hi, mr, ta, te, bn, kn, en`) + state-language draft toggle.
- [ ] **A7.2** Implement `api/payments.py` + Fee/BPL UI: Section 7(5) **BPL ₹0** exemption (+ optional proof upload), ₹10 UPI Intent / Razorpay test order + webhook, and Postal Order self-attestation.
- [ ] **A7.3** Implement `api/tracker.py`: `POST /mark-filed` (+30d / +48h deadlines + milestones), `POST /reply` (image/PDF upload → `reply_tracker_agent`), and `POST /api/internal/cron/check-deadlines` (Cloud Scheduler header/OIDC auth).
- [ ] **A7.4** Build `/tracker`: 30-day progress bars, red 48-hr urgency badge, **"Play Voice Status Update"** button, and PIO reply camera/file upload with point-by-point spoken & visual breakdown.
- [ ] **A7.5 — Tests (`tests/backend/test_tracker_and_payments.py`, `tests/e2e/test_tracker_flow.py`)**: Deadline math, BPL ₹0 path, webhook signature validation, cron auth, and reply-upload E2E.

## Phase 8 — Omnichannel Webhooks & First Appeal UI *(Completes MVP 5)*
- [ ] **A8.1** Implement `api/webhooks/whatsapp.py`: Meta webhook challenge, HMAC-SHA256 verification, voice-note download → ADK runner → spoken audio & PDF link reply.
- [ ] **A8.2** Implement `ws/telephony.py`: Exotel/Twilio media WebSocket (8 kHz μ-law ↔ 16 kHz PCM) bridged to ADK Gemini Live runner.
- [ ] **A8.3** Implement `POST /api/rtis/{id}/appeal` (Sec 19(1) eligibility gate + `appeal_drafter_agent` + Appeal PDF) and `/appeals/:rtiId` UI (FAA review, voice read-back, download).
- [ ] **A8.4 — Tests (`tests/backend/test_webhooks_and_appeals.py`)**: Invalid webhook signature → `403`, premature Day-10 appeal blocked, Day-31 appeal PDF generated.

## Phase 9 — Unified Python Test Gate, Docker & Cloud Run Deployment
- [ ] **A9.1** Lock `uv run pytest` markers (`backend`, `component`, `e2e`, `a11y`, `live`) in `pyproject.toml`.
- [ ] **A9.2** Write `docker/backend.Dockerfile` (`python:3.12-slim` + `uv` + `WeasyPrint` libs + Noto Indic fonts; optional mounted Vite `dist/` for single-container deploy) and `docker/frontend.Dockerfile`.
- [ ] **A9.3** Provision **Turso (`libSQL`)** free tier (`alembic upgrade head` + `seed_pios.py`), **GCS** bucket (`asia-south1` + 72-hr `audio/` auto-delete), and **Secret Manager** secrets.
- [ ] **A9.4** Deploy to **Cloud Run** (`asia-south1`, `min-instances=0`, WebSockets, `timeout=900s`, HTTPS secure cookies) + configure daily free-tier **Cloud Scheduler** cron.
- [ ] **A9.5** Run live `pytest -m smoke` against Cloud Run URL (HTTPS cookie auth, WS audio handshake, PIO search, PDF download).
