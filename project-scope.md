# Project Scope: Voice-First RTI Filing Assistant (India)

> **Source**: [problem-statement.md.txt](./problem-statement.md.txt) · **Phasing**: [MVP.md](./MVP.md) · **Stack**: [tech-stack.md](./tech-stack.md)

## 1. Problem & Users
- **Problem**: Indian citizens struggle to file valid **RTI Act, 2005** applications—vague or *"why"* queries get rejected under Section 2(f), identifying the exact Central/State **Public Information Officer (PIO)** is hard, and portals are English-heavy.
- **Users**: Homeowners, pensioners, farmers, students, and small business owners across urban, semi-urban, and rural India who cannot afford ₹500–₹2,000 middleman/lawyer fees.
- **Trigger & Cadence**: 1–3×/year right after frustrating visits to ward offices, tehsils, district offices, or police stations (pending pensions, stuck land records, delayed passports, unpaid wages).
- **Why Voice First**: Citizens think in stories, not legal forms; bridges regional typing/literacy gaps; directly replaces outside-office agents.

## 2. Five-Stage Voice-First Pipeline
`Capture` → `Route` → `Draft` → `Confirm` (⇄ voice edit) → `File & Track`

1. **Capture**: Ingest unstructured native-language voice story; extract facts (subject, office/location, dates, receipt/acknowledgment #, applicant details); ask only **2–3 targeted voice follow-ups** for missing critical slots.
2. **Route**: Disambiguate Central vs. State vs. Municipal jurisdiction; resolve designated PIO using **LLM-assisted lookup + curated fallback directory**; flag `verified` vs. `needs_verification`; include **Section 6(3)** (5-day transfer) awareness.
3. **Draft**: Convert colloquial complaints into numbered, objective **Section 6(1) / Section 2(f)** record requests (e.g., daily progress report, movement register, officer names/designations, citizen charter SLA instead of *"why"*). Output in **English** or **official state language**. Enforce conciseness (<500 words / Central portal limits) and screen for **Section 8(1)(j)** third-party privacy overreach.
4. **Confirm**: Translate formal legal questions into plain spoken language and read aloud in the citizen's native tongue. Support voice edits before requiring **explicit approval**.
5. **File & Track**:
   - **Fee / BPL**: ₹10 statutory fee (UPI or Postal Order/Court Fee Stamp) + mandatory **Section 7(5) BPL ₹0 exemption**.
   - **Dual Filing Paths**: (a) **Ready-to-Mail Packet** (print-ready PDF + PIO address + Speed Post/fee checklist, works pan-India without portal APIs); (b) **Assisted Online Portal** workflow (respecting CAPTCHAs/anti-bot rules).
   - **Tracking**: **30-day** statutory clock (**Section 7(1)**) + **48-hour** *life & liberty* flag, native-language voice updates, plain-language PIO reply explainer, and **Section 19(1) First Appeal** escalation.

## 3. AI, Voice, Languages & Channels
- **AI/Voice Backbone**: Google **Gemini API** (Gemini Live real-time audio I/O + Gemini Flash structured reasoning & vision).
- **Languages (7 + code-mixing)**: Hindi (`hi`), Marathi (`mr`), Tamil (`ta`), Telugu (`te`), Bengali (`bn`), Kannada (`kn`), English (`en`), including Hinglish/Marathish/Tanglish.
- **Channel Vision**: Mobile-first web/app → WhatsApp Voice Notes → Toll-Free IVR call.
- **Accessibility**: Zero typing required; plain-language spoken read-back; resilient to noisy real-world environments; digit-by-digit echo of dates/receipt numbers.

## 4. Legal, Safety & Quality Guardrails
- **Positioning**: AI citizen drafting/filing assistant (not legal representation or a government portal).
- **Zero Hallucination**: Never fabricate dates, receipt numbers, officer names, or unverified PIO addresses; use explicit placeholders or `needs_verification` flags.
- **Privacy (PII)**: Minimize retention of applicant names, addresses, BPL proof, and audio; never log raw PII.
- **Admin Observability**: Separate `/admin/login` and Admin Dashboard tracking system request volume, stage drop-off, and per-user agent evaluation performance (`latency`, `tokens/cost`, `lint pass rate`, `PIO confidence`), with raw citizen PII/transcripts masked by default (+ explicit dev-only debug toggle).
- **Portal Compliance**: Never bypass government CAPTCHAs or anti-bot gates.
- **Success Targets**: High Section 6(1) compliance rate (0 *"why"* queries); <5 min story-to-confirmed-draft; cost drop from ₹500–₹2,000 to ₹10 (₹0 BPL).
