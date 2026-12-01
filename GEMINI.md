# Project Memory — Voice-First RTI Filing Assistant (India)

## Core Product
- Voice-first AI assistant turning spoken Indian citizen grievances into legally valid **RTI Act, 2005** applications (`Capture → Route → Draft → Confirm → File & Track`), replacing ₹500–₹2,000 agent fees.
- **Languages (7 + code-mixing)**: `hi`, `mr`, `ta`, `te`, `bn`, `kn`, `en` (spoken); formal `en` or official state language (draft output).
- **Mandatory Legal & Safety Rules**:
  - Citizen drafting/filing assistant only (not legal representation or a gov portal).
  - Enforce **Section 6(1) & 2(f)** objective record requests (zero *"why"*, vague, or opinion queries; ≤500 words); screen **Section 8(1)(j)** third-party privacy; support **Section 7(5) BPL ₹0** exemption, **Section 6(3)** 5-day transfer awareness, **Section 7(1)** 30-day / 48-hr *life & liberty* deadlines, and **Section 19(1)** First Appeals.
  - **Zero Hallucination**: Never invent dates, receipt numbers, applicant details, or PIO addresses; use explicit placeholders (`null`) and `verified` vs. `needs_verification` PIO confidence flags.
  - Require **explicit citizen confirmation** after native-language voice read-back. Never bypass government CAPTCHAs. Redact raw PII from logs; auto-expire stored audio in 72 hrs.

## Locked Tech Stack (Minimal / Scale-to-Zero Cost)
- **Frontend**: React 19 + TypeScript + Vite + React Router v7 + TanStack Query v5 + Tailwind CSS + `shadcn/ui` + Web Audio `AudioWorklet` (16 kHz PCM WebSocket from **MVP 1**).
- **Backend**: Python 3.12+ (`uv`) + FastAPI + Uvicorn + Pydantic v2.
- **Auth**: Native FastAPI **Cookie DB-Session Auth** (chosen over JS-only `better-auth` to avoid a second runtime): opaque token → SHA-256 hash in DB `sessions` table, `HttpOnly`/`Secure`/`SameSite=Lax` cookie (`rti_session`), `pwdlib[argon2]`, CSRF guard, Guest-First → Claim Draft on signup.
- **Admin & Telemetry (MVP 2+)**: `users.role ('citizen'|'admin')`, idempotent env-based `seeds/seed_admin.py`, separate `/admin/login` + `require_admin` guard, `agent_eval_runs` per-user agent performance table, and `/admin` + `/admin/users/:userId` dashboard (PII masked by default + dev-only `DEBUG=true` toggle).
- **Database & Storage**: Local **SQLite (`aiosqlite`)** → **Turso (`libSQL`) Free Tier** on Cloud Run (SQLAlchemy 2.0 + Alembic + **FTS5** curated PIO directory); **GCS** (`asia-south1`) for PDFs/uploads.
- **Agents & AI**:
  - **Google ADK**: Root orchestrator (`rti_orchestrator`), state transitions, bidirectional **Gemini Live API** voice streaming (used from **MVP 1** for dev/prototyping), deployed on Cloud Run (optional Vertex AI Agent Engine at MVP 5).
  - **Pydantic AI** (text-mode **Gemini Flash**): Typed specialist agents/tools (`FactExtractor`, `RTIDrafter`, `LegalLinter`, `PIORouter`, `ReplyTracker`, `AppealDrafter`), keeping heavy reasoning outside the Live audio context.
- **Testing (100% Python `uv run pytest`)**: `pytest` + `pytest-asyncio` + `httpx` (backend/DB/auth/WS), Pydantic AI `TestModel` + ADK `AgentEvaluator` (agent evals), `pytest-playwright` + dev `/__test__/components/*` harness + `axe-playwright-python` (component, a11y & E2E). Keep unit test, agent eval, and end-to-end test suites short (≤5 focused tests per test file/suite covering core happy paths and highest-risk legal/security/edge cases; avoid bloated or redundant test matrices).
- **Deployment**: Docker + **Google Cloud Run** (`asia-south1`, `min-instances=0`, `timeout=900s`, WebSockets) + Secret Manager + Cloud Scheduler.

## Mandatory Documentation Lookup (Context7 MCP)
- **Fetch current docs before implementing** any code, config, migration, schema, or test using an external library, framework, or SDK (`google-adk`, `google-genai`, `pydantic-ai`, `fastapi`, `sqlalchemy`, `alembic`, `pwdlib`, `weasyprint`, `react`, `react-router`, `@tanstack/react-query`, `tailwindcss`, `shadcn/ui`, `playwright`, etc.). Never guess imports, signatures, config keys, or deprecations from training data.
- **2-step MCP workflow**: Call `context7` → `resolve-library-id` once per library (unless a verified `/org/project` ID is already known in the session), then `context7` → `query-docs` scoped to one specific API/concept per call, passing `language` (`Python` / `TypeScript`) and pinned `version` from `pyproject.toml` / `package.json` when present.
- **Scope & safety**: Skip only for pure stdlib/domain logic, trivial edits, or docs already fetched in the same session. Cap lookups at 3 calls per question, and never include secrets, API keys, or PII in queries.

## Post-MVP Security Review Gate
- After completing any MVP phase (`MVP 1`–`MVP 5`) where security-relevant application, agent, auth, API, storage, webhook, or deployment code has been implemented, invoke `security-reviewer-agent` (via `invoke_subagent`) scoped to that MVP phase before marking the phase complete or deploying.
- Skip if the phase has not been implemented yet or only non-security docs/checklists changed.
- Resolve all `Critical` and `High` findings before advancing to the next MVP phase.

## Workspace Document Map (Read Only What You Need)
- [problem-statement.md.txt](./problem-statement.md.txt) — Original hackathon problem brief.
- [project-scope.md](./project-scope.md) — Functional scope, 5-stage pipeline, RTI guardrails.
- [MVP.md](./MVP.md) — 5 progressive MVP tiers (`MVP 1` Basic → `MVP 5` Advanced) & exit criteria.
- [tech-stack.md](./tech-stack.md) — Stack choices, Gemini Live cost model, Python testing, MVP activation.
- [implementation-plan-agent.md](./implementation-plan-agent.md) — Phased ADK + Pydantic AI tasks (`T0.1`–`T10.8`), personas & per-agent evals.
- [implementation-plan-application.md](./implementation-plan-application.md) — Phased App tasks (`A0.1`–`A9.5`): DB, Auth, Backend, Frontend, Testing, Cloud Run.
- [prompt-agent.md](./prompt-agent.md) — Ordered copy-paste prompt playbook for Agent tasks (`T0.1`–`T10.8`).
- [prompt-application.md](./prompt-application.md) — Ordered copy-paste prompt playbook for Application tasks (`A0.1`–`A9.5`).
