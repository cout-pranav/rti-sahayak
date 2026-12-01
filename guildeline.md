# Prompting, Token Efficiency & Model Selection Guidelines

> Companion guide to [GEMINI.md](./GEMINI.md), [prompt-agent.md](./prompt-agent.md), and [prompt-application.md](./prompt-application.md).

---

## 1. Effective Prompting Guidelines

### 1.1 Use the Single-Task Playbook Pattern
Every prompt in [prompt-agent.md](./prompt-agent.md) (`T0.1`–`T10.8`) and [prompt-application.md](./prompt-application.md) (`A0.1`–`A9.5`) follows a strict 4-part structure:
1. **Task ID & Source**: Reference only the exact task (`Implement A2.1 from implementation-plan-application.md`).
2. **Exact Target Files**: Name the specific file(s) to create or edit so the agent does not scan the entire repo.
3. **Concrete Acceptance Check**: End with one fast verification command (`uv run pytest ...`, `tsc --noEmit`, or `uv run python -c ...`).
4. **Checklist Sync**: Mark `- [x]` in the corresponding plan file once verified.

### 1.2 Do / Don't Prompting Rules
| Do | Don't |
| :--- | :--- |
| Send **1 task ID per turn** (or 1 tightly coupled pair like schema + unit test). | Paste an entire Phase (5–6 tasks) into a single prompt. |
| Let [GEMINI.md](./GEMINI.md) carry global rules (stack, legal rules, zero-hallucination). | Repeat the full tech stack or RTI Act rules in every prompt. |
| Point to exact file paths and symbol names when requesting fixes. | Say *"fix the auth bug"* or *"check all files for issues"*. |
| Paste only the failing traceback/error lines when debugging. | Paste 500 lines of passing test output or full build logs. |
| Use `/plan` before architectural changes and `/compact` if a thread gets long. | Keep adding unrelated tasks to a 30+ turn conversation. |

### 1.3 Session & Context Reset Cadence
- **Start a fresh conversation** at every **Phase boundary** (e.g., after `A1.7`, `A2.5`, `T2.5`, `T3.5`).
- **Start a fresh conversation** if a single thread exceeds ~10–15 turns or switches between Backend/Agents and Frontend UI.
- Always commit working milestones before switching phases so `git diff` stays small and reviewable.

---

## 2. How to Consume Less Tokens

### 2.1 Coding-Time Token Savings (IDE / Agent Sessions)
1. **Locate before reading**: Instruct the agent to search (`rg -n`) or read only the relevant function/line range (`StartLine`–`EndLine`) rather than whole files.
2. **Keep `GEMINI.md` lean**: Only global invariants and the document map belong in [GEMINI.md](./GEMINI.md) because it is auto-loaded on every turn.
3. **Prefer deterministic local checks first**: Run `uv run pytest -m "not live"` (`$0`) and `tsc --noEmit` instead of asking the agent to manually trace code paths.
4. **Batch independent reads/edits**: When creating multiple small files in one task (e.g., `A0.1` or `T0.5`), let the agent create them in parallel in a single turn.
5. **Avoid re-explaining context**: Refer to task IDs (`T2.3`, `A3.2`) and existing files instead of re-describing schemas.
6. **Targeted Context7 pre-checks**: Before coding against external libraries, run single-concept `context7` `query-docs` calls (with pinned `version` and `language`) instead of broad multi-topic queries or trial-and-error debugging against stale APIs.

### 2.2 Runtime Token & Cost Savings (Production App)
From [tech-stack.md](./tech-stack.md), a 3–4 minute multi-turn RTI call costs **~$0.04–$0.08/RTI** (~₹3.5–₹7) if guarded properly. Enforce these rules:
1. **Keep Gemini Live strictly for voice**: Never put PIO directory tables, legal linting rubrics, or full RTI templates inside the Live audio system prompt.
2. **Offload reasoning to text-mode Gemini Flash**: Delegate `FactExtractor`, `RTIDrafter`, `LegalLinter`, `PIORouter`, `ReplyTracker`, and `AppealDrafter` to Pydantic AI tools on text-mode Gemini Flash.
3. **Deterministic pre-checks before LLM calls**:
   - Use SQLite/Turso **FTS5** (`search_pio_directory`) before LLM jurisdiction inference.
   - Use **regex + word/char counters** in `legal_linter.py` before invoking `legal_linter_agent`.
   - Use pure Python math (`compute_rti_deadlines`) for +30d / +48h / +5d statutory clocks.
4. **Close Live sessions promptly**: Tear down the Gemini Live WebSocket immediately on `APPROVE`, `CANCEL`, or idle timeout.
5. **Zero-cost offline evals**: Run all CI and pre-commit checks with Pydantic AI `TestModel` / `FunctionModel` and `pytest -m "not live"`. Reserve `-m live` strictly for pre-release smoke tests.

---

## 3. Model Selection by Stage

### 3.1 IDE / Coding Agent Model Selection (During Development)

| Model Tier | Best Used For | Exact Playbook Tasks |
| :--- | :--- | :--- |
| **Fast / Flash** *(lowest token cost & latency)* | Boilerplate scaffolding, config files, static dictionaries, simple CRUD, migrations, CSS/Tailwind styling, marking checkboxes | `A0.1`–`A0.5`, `A1.5`–`A1.6`, `A4.1`–`A4.2`, `A4.5`, `A7.1`, `T0.1`–`T0.4`, `T10.2`–`T10.3` |
| **Medium / Balanced** *(default workhorse)* | ORM models, REST routers, React pages & hooks, PDF templates, unit/component/E2E tests, personas & Pydantic AI specialists | `A1.1`–`A1.4`, `A1.7`, `A3.1`, `A3.3`–`A3.5`, `A4.3`–`A4.4`, `A4.6`, `A5.3`–`A5.4`, `A5.7`–`A5.10`, `A6.1`–`A6.5`, `A7.2`–`A7.5`, `T1.1`, `T2.1`–`T2.5`, `T3.1`–`T3.5`, `T4.1`–`T4.3`, `T4.5`, `T5.1`–`T5.3`, `T5.5`, `T6.1`–`T6.3`, `T6.5`, `T7.1`–`T7.4`, `T8.1`–`T8.2`, `T8.4` |
| **Pro / High Reasoning** *(complex logic, security & concurrency)* | Auth/session crypto & CSRF guards, WebSocket PCM `AudioWorklet` & telephony media bridge, ADK root state machine & bounded revision loops, red-team evals, Docker/Cloud Run debugging | `A2.1`–`A2.5`, `A3.2`, `A5.1`–`A5.2`, `A5.5`, `A8.1`–`A8.4`, `A9.1`–`A9.5`, `T1.2`–`T1.6`, `T4.4`, `T5.4`, `T6.4`, `T8.3`, `T9.1`–`T9.4`, `T10.1`, `T10.4`–`T10.8` |

> **Rule of thumb**: Start on **Medium** by default. Drop to **Fast/Flash** for repetitive scaffolding or i18n/UI polish. Escalate to **Pro / High Reasoning** only for security boundaries, real-time audio WebSockets, ADK state transitions, or stubborn multi-file bugs.

---

### 3.2 Runtime Application AI Model Selection (Inside the Product)

| Pipeline Stage | Component / Agent | Runtime Model / Engine | Why This Choice |
| :--- | :--- | :--- | :--- |
| **Stage 1: Capture & Read-Back** | `rti_orchestrator` + `voice_confirm_agent` (Google ADK) | **Gemini Live API** (native audio WebSocket) | Low-latency bidirectional 16 kHz PCM speech in 7 Indic languages + code-mixing (`hi`, `mr`, `ta`, `te`, `bn`, `kn`, `en`) with barge-in. |
| **Stage 1: Slot Extraction** | `fact_extractor_agent` (Pydantic AI) | **Gemini Flash** (text, structured JSON) | Fast, cheap, deterministic `FactExtractionResult` extraction with `None` for unmentioned slots. |
| **Stage 2: PIO Routing** | `pio_router_agent` (Pydantic AI + Tool) | **SQLite/Turso FTS5** first → **Gemini Flash** fallback | `$0` exact lookup for curated departments (`verified`); Flash inference only on misses (`needs_verification`). |
| **Stage 3: Draft & Legal Lint** | `rti_drafter_agent` + `legal_linter_agent` | **Regex Pre-Check** → **Gemini Flash** (text, structured JSON) | Keeps heavy legal drafting and Section 2(f)/8(1)(j) auditing out of expensive Live audio context. |
| **Stage 4: Confirm & Packet** | `pdf_packet.py` | **Deterministic** (`WeasyPrint` + Jinja2) | Zero LLM cost, 100% reproducible statutory layout with Noto Indic fonts. |
| **Stage 5: Track & Reply Explain** | `reply_tracker_agent` | **Python Deadline Math** + **Gemini Flash Vision** | Deterministic +30d / +48h / +5d clocks; Vision only when citizen uploads a scanned PIO reply image/PDF. |
| **Stage 5+: First Appeal** | `appeal_drafter_agent` | **Eligibility Guard** + **Gemini Flash** | Deterministic Day-31 / evasive-reply gate before generating Section 19(1) `FirstAppealDraft`. |
| **CI / Automated Testing** | `evals/` & `tests/` | **Pydantic AI `TestModel` / `FunctionModel`** + ADK `AgentEvaluator` | `$0` deterministic regression gate (`uv run pytest -m "not live"`). |
