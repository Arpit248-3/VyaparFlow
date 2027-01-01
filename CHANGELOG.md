# Changelog

## 1 January 2027 · Final release candidate acceptance & permanent feature freeze (`schema 0011`)

- **Final release acceptance & freeze**: Verified schema `0011` (`19` SQLite tables = `18` app tables + `alembic_version`), `178` Python tests passed (`32` conditional/opt-in/PostgreSQL tests documented individually), `57` Playwright Chromium tests, `5` Vitest unit tests, `8` isolated PostgreSQL `18.3` concurrency + loopback deployment smoke + cluster restart tests, OSV PyPI (`41` packages, `0` advisories) + npm production (`0` advisories) audits, and a bounded live `0011` AI refresh (`gemini-3.5-flash-lite` + `openai/gpt-oss-20b`).
- **UI/UX portal & clock reliability fixes**: Portaled `ProductDrawer` and `RazorpayModal` cleanly to `document.body` so modals never clip inside collapsed `<details>` or scrollable containers; unified `backend/interpretation.py` clock reference via `finance.now().astimezone(IST)` so single-message `POST /api/messages` resolves `"aaj evening 5 baje"` consistently with the business clock.
- **Full Phases 1–5 capabilities frozen in candidate**: Added free WhatsApp ingestion (Meta Cloud API webhook HMAC-SHA256 + `wamid` idempotency, `.txt`/`.zip` offline parser w/ Zip-Slip guard, default-disabled opt-in dev WAHA bridge HMAC-SHA512), Razorpay Test Mode & Local Deterministic Simulator (`rzp_live_` hard-rejected), 11-page responsive UI (`13` routes, `5` WCAG AA themes, collapsible `240px`/`72px` sidebar, clickable Catalogue Detail Drawer BOM + Allergen Matrix, Customer CRM, Kitchen batch rollup), AI Quality Guardian (`9` rules), full `en`/`hi`/`kn`/`ta`/`te` UI localization (`359` keys), Interactive Guided Tour, confirmation-gated Demo Reset, composite indexes, and API pagination. Regional WAV speech accuracy, physical microphone testing, native-speaker review, and external hosting remain `PENDING`.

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
