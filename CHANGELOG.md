# Changelog

## 1 January 2027 · Final release candidate acceptance & permanent feature freeze (`schema 0011`, Phases F0–F14)

- **Hardened Conversational AI, Defect A–E Fixes & WhatsApp Isolation (`Phases F1–F14`)**:
  - **Defects A & B**: Fixed confirmation enquiry routing so `"confirm kar dena ... wala"` and `"koi change nahi karna hai, bas confirmation chahiye"` match existing orders read-only (`Review confirmation enquiry`), preserve saved pickup timestamps and inscriptions, and draft promise-safe replies without accidental `Review change` or `Review order` fallback.
  - **Defects C, D & E**: Added Unicode/Latin INR claim extraction (`claim_amount_paise`), matched unpaid order candidates, inline editable `Pending payment claim details` directly in `src/Review.tsx`, sanitized `ai_diagnostic` provider telemetry (`backend/interpretation.py`), replaced-from cake weight stripping (`"1 kg ki jagah 1.5 kg"`), preserved baseline `notes` when echoed by LLM on follow-ups, and context-sensitive headings across all `5` UI languages.
  - **WhatsApp Hardening & Reliability Lab**: Preserved historical `received_at_ist` clocks on `.txt`/`.zip` imports (`reference_override`), eliminated cross-customer display-name thread merge collisions across distinct phone numbers/BSUIDs, fixed KPI whole-rupee transition rendering (`src/Dashboard.tsx`), and upgraded `src/Reliability.tsx` with interactive category filters + `vyaparflow-master-audit.json`/`.csv` downloads.
- **Final Release Acceptance & Freeze Verified (`0011`, `19` SQLite tables)**: Verified **`217` Python tests passed** (`32` skipped itemized individually), **`60` Playwright Chromium tests passed** (`0` failed, `0` skipped, including `FA-GOLDEN-DAY`, `FA-DEFECT-CE-UI`, `FA-RESPONSIVE-THEMES-CATALOGUE`), **`5` Vitest tests passed**, **`8` isolated PostgreSQL `18.3` concurrency tests passed**, **`9/9` refreshed Live AI cases** (`gemini-3.5-flash-lite` / `openai/gpt-oss-20b`) + Live Chromium DB verification, `40`-request benchmark (`0` failures, `p50=100.4ms`), `scripts/release_audit.py` (`286` release files, `28` built assets), and clean tunnel teardown leaving strictly local loopback runtime (`127.0.0.1`). Regional WAV speech accuracy, physical microphone testing, native-speaker review, and external hosting remain `PENDING`.

## 1 January 2027 · Recovery in progress

Fixed draft target selection and India pickup resolution. Added message-language overrides, selected regional source checks, interface dictionaries, speech language hints and an editable Whisper transcription path with Gemini fallback. The new schema revision is 0007. [Current findings](docs/PROJECT_STATUS.md)

## 1 January 2027 · Demonstration freeze

Clarified populated and fresh workspace entry. Added nine editable intake examples, direct report and catalogue navigation, and read-only catalogue search with recipe-based availability. Added a beginner guide for the Golden Day rehearsal. [Demo guide](docs/QUICK_START_DEMO.md)

## 1 January 2027 · Workspace refinement

Refined the dashboard, intake, voice recording and navigation. Added five persistent themes, accessible weekly and order-stage charts, and stock and payment breakdowns. Added recovery for a failed weekly report request and fixed narrow-screen labels in the Reliability Lab. [UI audit](docs/UI_UX_AUDIT.md#dashboard-charts-and-themes)

## 1 January 2027 · Targeted hardening

Added shared production request budgets and migration 0006. Recovered interrupted approvals and payment operations with one identical retry and a records check. Expanded unsupported promise checks, highlighted kitchen changes and clarified reporting dates. Verified 125 automated cases and the local production smoke. [Handoff](docs/AGENT_HANDOFF.md)

## 1 January 2027 · Independent audit

Serialized SQLite decisions, preserved pending pickup and inscription changes, constrained stock suggestions by pickup capacity and refreshed open weekly totals. Aligned manual item limits, clarified approval and pickup values, and hardened local file exclusions. Verified both live AI datasets, the full Golden Day, desktop and phone-width flows, and PostgreSQL races and restart. [Local audit](docs/FINAL_LOCAL_AUDIT.md)

## 1 January 2027

Added actionable exception navigation, review impacts, itemized preparation consumption and a Reliability Lab with measured live evidence. Verified keyboard flows and the local production ASGI entrypoint. Prepared the protected Vercel preview, Neon migration preflight and deployment smoke. Completed local Phases 6–8 with workflow safety checks, connection recovery, order filters, mock receipt export and repeated AI challenge evidence. Hosted verification awaits an authorized preview.

## 31 December 2026

Initialized the independent local project with a migrated workspace schema, health and readiness endpoints, frontend connectivity and automated checks.

Added sample onboarding, a four-item catalogue, editable proposals, owner decisions and durable orders. Fixed stale preview values after interpretation. Live provider verification awaits configuration.

Replaced the original adapter with Gemini and optional Groq. Added bounded retries, 16 regression cases and two independent live fixtures. Updated future requirements. Live verification remains blocked by missing Gemini credentials.

Verified both providers, enabled authorized fallback and fixed time and notes handling. Phase 1 passed with 47 local checks and 14 live cases. Started Phase 2.

Added conversation threads, source evidence, multi-item proposals, versioned order changes and duplicate review. Phase 2 passed with 64 local checks and 24 live cases. Started Phase 3.

Added recipe stock and reservations, revalidation, preparation and cancellation, action history and isolated PostgreSQL tests. Phase 3 passed. Started Phase 4.

Added mock payment verification, refunds, pickup capacity, fulfilment and daily and weekly reports. The isolated seven-day sample and independent Golden Day calculations passed. Started Phase 5.

Verified editable voice intake, owner-confirmed cancellation and mock claims, read-only business questions, reply checks and bilingual controls. Phase 5 passed locally with a live Gemini recording sourced from synthetic audio.
