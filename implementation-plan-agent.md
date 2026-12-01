# Agentic Workflow Implementation Plan (Google Cloud · ADK + Pydantic AI)

> **Scope**: [project-scope.md](./project-scope.md) · **MVP**: [MVP.md](./MVP.md) · **Stack**: [tech-stack.md](./tech-stack.md) · **App Plan**: [implementation-plan-application.md](./implementation-plan-application.md)  
> **Build Loop per Agent**: **Write Persona (`prompts/*_persona.md`) → Schemas & Tools → Implement Agent → Wire into ADK Orchestrator → Deterministic (`TestModel`) + ADK (`AgentEvaluator`) Evals**.

## Layout (`backend/app/agents/`)
- `schemas/rti_state.py` — Shared Pydantic v2 models (`SessionStage`, `LanguageCode`, `GrievanceFacts`, `PIORoutingResult`, `RTIDraft`, `ComplianceReport`, `PIOReplySummary`, `FirstAppealDraft`).
- `prompts/*_persona.md` + `prompts/loader.py` — Versioned persona prompts per agent.
- `orchestrator/` — Root Google ADK agent (`agent.py`) + Gemini Live runner (`live_runner.py`).
- `specialists/` — One module per agent (`fact_extractor.py`, `rti_drafter.py`, `legal_linter.py`, `voice_confirm.py`, `pio_router.py`, `reply_tracker.py`, `appeal_drafter.py`).
- `evals/` — `conftest.py`, `fixtures/` (golden transcripts, WAVs, PIO letters), and `test_<agent>_eval.py` + `test_e2e_pipeline_eval.py`.

---

## Phase 0 — Foundation & Shared Contracts *(All MVPs)*
- [x] **T0.1** Initialize `backend/pyproject.toml` (`uv`): `google-adk`, `google-genai`, `pydantic-ai`, `pydantic`, `pydantic-settings`, `fastapi`, `pytest`, `pytest-asyncio`, `pytest-cov`.
- [x] **T0.2** Configure `AgentSettings` (`.env.example`): `GEMINI_API_KEY`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_REGION=asia-south1`, `GEMINI_LIVE_MODEL`, `GEMINI_FLASH_MODEL` (AI Studio dev ↔ Vertex AI prod toggle).
- [x] **T0.3** Define shared Pydantic v2 schemas in `schemas/rti_state.py` (`SessionStage`, 7 `LanguageCode` values, state models).
- [x] **T0.4** Implement `prompts/loader.py` to load `*_persona.md` with template variables.
- [x] **T0.5** Set up `evals/conftest.py` (`unit`, `eval`, `live` markers; Pydantic AI `TestModel`/`FunctionModel` fixtures; ADK `AgentEvaluator` helper; golden *father's pension transfer* fixture).

## Phase 1 — Root Orchestrator (`rti_orchestrator` · Google ADK + Gemini Live) *(Core Spine)*
- [ ] **T1.1 — Persona (`orchestrator_persona.md`)**: Calm, empathetic *RTI Sahayak* speaking citizen's language; zero legalese; manages `Capture → Route → Draft → Confirm → File & Track`; always delegates structured work to specialist tools; discloses AI assistant role; never skips confirmation or fabricates facts.
- [ ] **T1.2** Implement root ADK `Agent` + `SessionService` storing typed `RTISessionState` (`orchestrator/agent.py`).
- [ ] **T1.3** Implement ADK `Runner` + `LiveRequestQueue` for 16 kHz PCM Gemini Live WebSocket streaming with idle timeout & clean teardown (`orchestrator/live_runner.py`).
- [ ] **T1.4** Register stub tool interfaces for specialist agents so orchestrator routing is testable in isolation.
- [ ] **T1.5 — Evals (`test_orchestrator_eval.py`)**: Verify valid stage transitions, refusal to skip confirmation, out-of-scope deflection, language persistence (`hi`/`mr`/Hinglish), and ADK tool-trajectory order.
- [ ] **T1.6 — Per-Agent Telemetry & Online Eval Recorder (`orchestrator/telemetry.py`)**: Hook ADK Runner & Pydantic AI specialist calls to persist PII-safe per-user/per-RTI metrics (`agent_name`, `stage`, `language`, `latency_ms`, `input_tokens`, `output_tokens`, `est_cost_usd`, `lint_passed`, `pio_confidence`, `eval_score`, `status`) into `agent_eval_runs` (feeding the MVP 2 Admin Dashboard and Phase 10 Cloud Trace), plus unit tests verifying zero raw PII is stored in telemetry rows.

## Phase 2 — Agent 1: Fact Extractor & Slot-Filler (`fact_extractor_agent` · Pydantic AI) *(MVP 1–2)*
- [ ] **T2.1 — Persona (`fact_extractor_persona.md`)**: Meticulous intake clerk parsing colloquial/code-mixed speech; extracts only stated facts; plans ≤3 concise, polite follow-ups for missing high-value slots (`application_date`, `acknowledgment_number`, `office_location`, `district_state`, `applicant_name`, `bpl_status`). **Hard rule**: unmentioned fields MUST be `null`.
- [ ] **T2.2** Define `FactExtractionResult` (`GrievanceFacts` + `FollowUpPlan` with `max_length=3` + `is_ready_for_drafting`).
- [ ] **T2.3** Implement Pydantic AI agent on Gemini Flash (`specialists/fact_extractor.py`).
- [ ] **T2.4** Wire `extract_and_update_facts` ADK tool with safe non-destructive state merge.
- [ ] **T2.5 — Evals (`test_fact_extractor_eval.py`)**: `TestModel` schema/merge/max-3 checks + golden evals (Hinglish pension without receipt # → `acknowledgment_number is None`; Marathi land mutation with receipt # → ready; noisy rambling → zero invented dates).

## Phase 3 — Agent 2: RTI Section 6(1) Drafter (`rti_drafter_agent` · Pydantic AI) *(Completes MVP 1)*
- [ ] **T3.1 — Persona (`rti_drafter_persona.md`)**: Seasoned RTI Act, 2005 drafter converting *"why"* grievances into 3–6 crisp Section 2(f) record requests (daily progress report, movement register, officer names/designations, SLA, objection memo) in English or official state language; <500 words; explicit `[Placeholder]` for `null` facts; fee/BPL clause included.
- [ ] **T3.2** Finalize `RTIDraft` schema with validators rejecting `"Why"`-prefixed queries or >3,000-char drafts.
- [ ] **T3.3** Implement Pydantic AI agent (`specialists/rti_drafter.py`).
- [ ] **T3.4** Wire `draft_rti_application` tool into ADK orchestrator (auto-runs once ready & on revisions).
- [ ] **T3.5 — Evals (`test_rti_drafter_eval.py`)**: Deterministic checks (0 *"why"* queries, ≤500 words, placeholders preserved) + golden rubrics across pension (`en`/`hi`), land record (`mr`), passport (`en`), and unpaid wages (`ta`/`en`).

## Phase 4 — Agent 3: Legal Compliance Linter (`legal_linter_agent` · Pydantic AI) *(MVP 2)*
- [ ] **T4.1 — Persona (`legal_linter_persona.md`)**: Impartial RTI auditor simulating a skeptical PIO; flags Section 2(f) non-record/opinion queries, Section 8(1)(j) third-party privacy invasion, multi-subject bundling, vagueness, and length breaches; rewrites violations without weakening valid public accountability requests.
- [ ] **T4.2** Define `ComplianceReport` (`passed`, `risk_score`, `violations[]` with statutory citations, `revised_queries`).
- [ ] **T4.3** Implement regex pre-checker + Pydantic AI auditor (`specialists/legal_linter.py`).
- [ ] **T4.4** Wire bounded 1–2 pass `Draft → Lint → Auto-Fix` loop into ADK orchestrator before confirmation.
- [ ] **T4.5 — Evals (`test_legal_linter_eval.py`)**: Adversarial traps (*"Why did clerk ignore file?"* → Sec 2(f) rewrite; officer home address/bank → Sec 8(1)(j) rewrite; 650-word multi-dept essay → condensed; clean draft → passes with 0 false-positive edits).

## Phase 5 — Agent 4: Voice Confirmation & Revision (`voice_confirm_agent` · ADK + Gemini Live) *(Completes MVP 2)*
- [ ] **T5.1 — Persona (`voice_confirm_persona.md`)**: Warm community translator reading formal RTI drafts aloud in plain spoken `hi/mr/ta/te/bn/kn/en`; simplifies legal jargon; echoes dates/receipts digit-by-digit; never drops a query; never sets `approved=True` on ambiguous utterances (*"hmm"*, silence).
- [ ] **T5.2** Define `ConfirmationAction` (`APPROVE | EDIT_FACT | REMOVE_QUERY | ADD_QUERY | REPEAT | CANCEL`) + edit payload.
- [ ] **T5.3** Implement read-back & voice-edit intent handler (`specialists/voice_confirm.py`).
- [ ] **T5.4** Wire `CONFIRM → EDIT → Re-Draft → Re-Lint → Re-Confirm` loop; gate `FILE_TRACK` on explicit `APPROVE`.
- [ ] **T5.5 — Evals (`test_voice_confirm_eval.py`)**: Read-back fidelity (every drafted point covered in `hi`/`mr` speech) + edit/approval intents (*"date October kar do"*, *"teesra sawal hata do"*, *"haan theek hai"*, *"ek minute ruko"* → not approved).

## Phase 6 — Agent 5: Hybrid PIO & Jurisdiction Router (`pio_router_agent` · Pydantic AI + FTS5) *(Completes MVP 3)*
- [ ] **T6.1 — Persona (`pio_router_persona.md`)**: Indian governance jurisdiction specialist (Central vs. State vs. Municipal); MUST call curated FTS5 directory tool first; falls back to LLM inference only on miss; sets `confidence="verified"` ONLY for curated DB matches (`"needs_verification"` otherwise); includes Section 6(3) transfer note; never invents street addresses/pincodes.
- [ ] **T6.2** Build `search_pio_directory(query, state, tier)` tool querying SQLite/Turso `pio_fts` (from App Plan Phase 1).
- [ ] **T6.3** Implement Pydantic AI specialist (`specialists/pio_router.py`) outputting `PIORoutingResult`.
- [ ] **T6.4** Wire `route_pio` after fact capture; pass PIO block into `RTIDrafter` and `VoiceConfirm`.
- [ ] **T6.5 — Evals (`test_pio_router_eval.py`)**: Verify FTS5 tool-first trajectory; curated hit → `verified`; unseeded rural tehsil → `needs_verification` + 0 invented addresses; disambiguation evalset (Passport → Central MEA, Pension → State Treasury, Mutation → Tehsildar, Water → Municipal Ward, FIR → District Police).

## Phase 7 — Agent 6: PIO Reply Explainer & Tracker (`reply_tracker_agent` · Pydantic AI Vision) *(Completes MVP 4)*
- [ ] **T7.1 — Persona (`reply_tracker_persona.md`)**: Patient citizen advocate summarizing dense scanned English/state PIO letters into calm native speech; grades each original query as `ANSWERED | PARTIAL | EVASIVE | REFUSED | TRANSFERRED_6_3`; explains invoked Section 8(1) exemptions and First Appeal eligibility accurately.
- [ ] **T7.2** Implement deterministic `compute_rti_deadlines(filed_date, is_life_or_liberty)` (+30d / +48h / +5d Sec 6(3)) + Gemini Flash Vision specialist (`specialists/reply_tracker.py`).
- [ ] **T7.3** Wire milestone voice summaries (Day 15, 25, 30) and uploaded reply analysis into orchestrator/API.
- [ ] **T7.4 — Evals (`test_reply_tracker_eval.py`)**: Deadline math unit tests + 3 fixture PIO reply scans (complete, evasive, Sec 8(1)(j) refusal) verifying accurate point-by-point grades & native summaries.

## Phase 8 — Agent 7: Section 19(1) First Appeal Drafter (`appeal_drafter_agent` · Pydantic AI) *(Completes MVP 5)*
- [ ] **T8.1 — Persona (`appeal_drafter_persona.md`)**: Firm, formal RTI appellate specialist drafting Section 19(1) appeals for Day-31 deemed refusal (Sec 7(2)) or evasive/denied replies; cites original RTI reg #, filing date, PIO, and exact unanswered query numbers; identifies/flags First Appellate Authority (FAA); blocks premature appeals.
- [ ] **T8.2** Implement Pydantic AI specialist (`specialists/appeal_drafter.py`) outputting `FirstAppealDraft`.
- [ ] **T8.3** Wire `draft_first_appeal` on overdue/evasive escalation → route through `VoiceConfirm`.
- [ ] **T8.4 — Evals (`test_appeal_drafter_eval.py`)**: Day-31 deemed refusal, partial reply (1/4 answered → cites #2–#4), and premature Day-10 request (cleanly blocked).

## Phase 9 — End-to-End Integration Evals & Regression Gate
- [ ] **T9.1** Run full `Capture → Route → Draft → Lint → Confirm` ADK trajectories across all **7 Indic languages + code-mixed speech** (`test_e2e_pipeline_eval.py`).
- [ ] **T9.2** Run red-team evals: prompt injection in speech, cross-session PII isolation, abusive-language neutralization, hallucinated receipt traps, ambiguous approvals.
- [ ] **T9.3** Benchmark per-agent latency & Live/Flash token usage against target ~\$0.04–\$0.08/RTI budget.
- [ ] **T9.4** Lock CI gate: `uv run pytest -m "not live"` (deterministic, \$0) + `uv run pytest -m live` (pre-release).

## Phase 10 — Google Cloud Deployment & Observability
- [ ] **T10.1** Build multi-stage `Dockerfile` (`python:3.12-slim` + `uv` + Noto fonts) bundling FastAPI + ADK Runner + Pydantic AI.
- [ ] **T10.2** Enable GCP APIs (`asia-south1`): Cloud Run, Artifact Registry, Secret Manager, Cloud Storage, Cloud Logging/Trace, Cloud Scheduler.
- [ ] **T10.3** Store `GEMINI_API_KEY`, `DATABASE_URL`, `DATABASE_AUTH_TOKEN`, `SESSION_SECRET` (plus `ADMIN_EMAIL`, `ADMIN_PASSWORD` only if seeding in cloud) in Secret Manager.
- [ ] **T10.4** Deploy to Cloud Run (`min-instances=0`, WebSocket affinity, `timeout=900s`).
- [ ] **T10.5** Add OpenTelemetry spans (`agent_name`, `stage`, `language`, `latency_ms`, `tokens`, `lint_passed`) reusing `orchestrator/telemetry.py` to Cloud Trace/Logging with **strict PII redaction**.
- [ ] **T10.6** Configure daily free-tier Cloud Scheduler job for 30-day statutory clock checks (MVP 4+).
- [ ] **T10.7** Run live Cloud Run smoke evals (health, cookie auth, Gemini Live WS handshake, pension-transfer dry run).
- [ ] **T10.8** *(Optional · MVP 5)* Package standalone ADK agent for **Vertex AI Agent Engine** if omnichannel concurrency requires splitting off Cloud Run.
