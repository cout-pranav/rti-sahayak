# Progressive MVP Roadmap (`MVP 1` → `MVP 5`)

> **Scope**: [project-scope.md](./project-scope.md) · **Stack**: [tech-stack.md](./tech-stack.md) · **Plans**: [implementation-plan-agent.md](./implementation-plan-agent.md) | [implementation-plan-application.md](./implementation-plan-application.md)

## 1. Capability Matrix

| Area | MVP 1 (Basic) | MVP 2 (Interactive) | MVP 3 (Actionable) | MVP 4 (Full Lifecycle) | MVP 5 (Advanced) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Voice** | Single-turn live audio capture | Multi-turn 2–3 follow-ups + voice read-back/edits | + PIO read-back & digit verification | 7 Indic languages + code-mixing | + WhatsApp Voice Notes & Toll-Free IVR |
| **Languages** | `hi`, `en` | `hi`, `mr`, `en` | `hi`, `mr`, `en` (+ state draft) | All 7 (`hi, mr, ta, te, bn, kn, en`) | All 7 + dialect/noise tuning |
| **Drafting** | Section 6(1)/2(f) formal English draft | + Legal linter (*"why"*, Sec 8(1)(j), word limit) | + Full RTI letter + state language option | + BPL Sec 7(5) auto-clause | + Sec 19(1) First Appeal drafter |
| **PIO Routing** | Placeholder PIO | Dept category hint | Hybrid LLM + curated FTS5 + confidence flag | Expanded 7-region curated directory | FAA lookup + feedback verification loop |
| **Filing & Fee** | Copyable text | Copyable validated draft | Print-ready PDF packet + Speed Post/₹10/BPL checklist | ₹10 UPI flow + BPL ₹0 path + filing log | Assisted portal workflow + status sync |
| **Tracking** | — | — | Manual reference checklist | 30-day/48-hr clock + voice updates + PIO reply vision summary | Proactive omnichannel alerts + Day-31 appeal trigger |
| **Admin & Telemetry** | — | Seed admin, `/admin/login`, request metrics & per-user agent eval dashboard (PII masked + dev debug toggle) | + PIO verified-rate tracking | + 7-lang & Vision reply eval metrics | + Omnichannel & appeal eval metrics |

## 2. Tier Definitions & Exit Criteria

### MVP 1 — Basic: Voice Story → Legal RTI Draft
- **Scope**: Real-time **Gemini Live** voice capture (`hi`/`en`) → zero-hallucination fact extraction (`null` for unmentioned fields) → numbered formal English Section 6(1)/2(f) RTI queries with explicit `[Placeholder]` tags.
- **Gemini Role**: Gemini Live audio capture + Gemini Flash structured extraction & drafting.
- **Exit Demo**: Speaking the *father's pension transfer* story in Hindi produces 3–5 objective English queries (daily progress report, movement register, officer names), zero *"why"* phrasing, zero invented receipt numbers.

### MVP 2 — Interactive: Conversational Follow-Ups, Read-Back & Legal Linter
- **Scope**: + 2–3 spoken follow-up questions for missing dates/receipts/office; automated legal linter fixing *"why"*, Section 8(1)(j), and length violations; plain-language spoken read-back in `hi`/`mr`/`en`; voice-edit revision loop; explicit approval gate; seeded admin, separate `/admin/login`, and Admin Dashboard showing request volume & per-user agent eval performance (PII masked by default + dev-only debug toggle).
- **Gemini Role**: Multi-turn Gemini Live voice I/O + Gemini Flash legal compliance linter.
- **Exit Demo**: User completes intake, hears drafted legal queries read back in Hindi/Marathi, changes one fact by voice, and approves without typing; admin logs in at `/admin/login` to inspect request metrics and that user's per-agent eval breakdown.

### MVP 3 — Actionable: Smart PIO Routing & Ready-to-Mail Packet
- **Scope**: + Central/State/Municipal disambiguation; hybrid PIO lookup (curated FTS5 directory first, LLM fallback with `verified` vs. `needs_verification` badge & Section 6(3) awareness); optional state-language formal draft; downloadable print-ready PDF packet (formatted RTI letter + PIO envelope block + ₹10/BPL & Speed Post checklist).
- **Gemini Role**: Hybrid PIO routing over curated context + bilingual formal drafting.
- **Exit Demo**: District grievance resolves to exact State/Central PIO (confidence-labeled), confirms by voice, and exports a clean printable PDF packet.

### MVP 4 — Full Lifecycle: 7 Indic Languages, ₹10 Fee / BPL & 30-Day Tracker
- **Scope**: + All 7 Indic languages (`hi, mr, ta, te, bn, kn, en` + code-mixing); expanded curated PIO directory; ₹10 UPI / Razorpay flow + Section 7(5) BPL ₹0 path; filing log (Speed Post / portal reg #); **30-day statutory clock** (+48-hr *life & liberty* flag) with milestone voice updates; **PIO Reply Explainer** (photo/PDF scan → plain-language native voice summary).
- **Gemini Role**: 7-language Indic Gemini Live + Gemini Flash Vision reply explainer.
- **Exit Demo**: Full flow across ≥3 Indic languages including code-mixed speech, completes fee/BPL step, starts 30-day tracker, and summarizes a sample PIO reply in native speech.

### MVP 5 — Advanced: Omnichannel, Assisted Portal & First Appeals
- **Scope**: + WhatsApp Voice Notes & Toll-Free IVR call channels; assisted online RTI portal workflow (respecting CAPTCHAs); automated **Section 19(1) First Appeal** drafting on Day-31 deemed refusal or evasive replies (with FAA identification); continuous PIO directory verification loop.
- **Gemini Role**: Real-time telephony Gemini Live + async WhatsApp voice orchestration + comparative appeal reasoning.
- **Exit Demo**: Citizen files via WhatsApp voice notes or phone call, receives Day-30 overdue alert, and voice-confirms a Section 19(1) First Appeal PDF.
