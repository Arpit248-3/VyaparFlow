# Independent local audit · 1 January 2027 IST

## Final release candidate acceptance & feature freeze · schema `0011` (`Phases F0–F14`)

**LOCAL RELEASE READY · PERMANENT FEATURE FREEZE · schema `0011` (`19` SQLite tables = `18` app tables + `alembic_version`).** Mandatory local acceptance gates verified after final `Phases F0–F14` hardening edits on loopback (`http://127.0.0.1:8000` & `http://127.0.0.1:5173`; temporary `cloudflared` tunnel & proxy shut down prior to freeze):

- **Automated checks**: **`217` Python backend tests passed** (`32` conditional external/PostgreSQL tests skipped; `178` core + `39` parameterized master scenarios Groups A–L), **`60` Playwright Chromium E2E tests passed** (`0` failed, `0` skipped, including `FA-GOLDEN-DAY`, `FA-DEFECT-CE-UI`, `FA-RESPONSIVE-THEMES-CATALOGUE`), **`5` Vitest unit tests passed** (`0` failed), **`8` isolated PostgreSQL `18.3` concurrency/transaction tests passed**, **`9/9` Live AI refreshed evaluations passed** (`gemini-3.5-flash-lite` + Live Chromium DB flow), and **`40`-request concurrency benchmark passed** (`0` failures, `p50=100.4ms`, `p95=220.18ms`, `440` queries). Full audit evidence & defect register: [`docs/final_audit/MASTER_AUDIT_REPORT.md`](final_audit/MASTER_AUDIT_REPORT.md) and [`docs/final_audit/RELEASE_DECISION.md`](final_audit/RELEASE_DECISION.md).
- **Static, dependency & DB gates**: `ruff check backend tests` (`0`), `npm run lint` (`0`), `vite build` (`0`), `alembic check` (`0` at `0011`), `scripts/release_audit.py` (`0` across `286` release files + `28` built assets), `npm audit` (`0` vulnerabilities), `api.osv.dev` batch check across `41` installed `.venv` Python packages (`40` runtime/dev clean; installer tool `pip 25.0.1` has `12` installer advisories), SQLite `PRAGMA integrity_check` (`ok`), `PRAGMA foreign_key_check` (`[]`), and preserved manually tested WhatsApp workspace `6551e436-a76f-4620-829e-5b32b77d6493` untouched (`orders=10`, `payments=11`).
- **Live UI, multi-viewport & accessibility audit**: Verified `13` sidebar navigation routes (`0` horizontal overflow at `1440px`, `1024px`, `390px`, `320px`), `21/21` WebP product images loaded (`naturalWidth > 0`), all `5` WCAG AA themes (`Saffron Patisserie`, `Berry Velvet`, `Emerald Bazaar`, `Royal Peacock`, `Midnight Ganache`) with `localStorage` reload persistence, keyboard `[` sidebar collapse & `Escape` dialog dismissal, `prefers-reduced-motion: reduce`, Catalogue/Orders filters, portaled `ProductDrawer` & `RazorpayModal`, context-sensitive headings (`Review confirmation enquiry`, `Review payment claim`), inline claim prefill, whole-rupee KPI count-up smoothing, interactive Reliability Lab verification matrix, and `0` uncaught JS errors.

### Retested prior failure scenarios (verified with DB assertions)

| Scenario | Verification & Assertion |
|---|---|
| Hinglish pickup `"aaj evening 5 baje"` | Verified in `test_pickup_resolution.py` (fixed IST clock + unified `finance.now()` in `backend/interpretation.py`) and live Gemini API evaluation (`2027-01-01T17:00`). |
| Follow-up modifications preserving fields | Verified in `test_conversations.py`, `test_golden_day` (`notes="Happy Birthday Aarav"` preserved), and live Gemini follow-up (`pickup="2030-09-15T16:00"`, `notes="Happy birthday Noor"`). |
| Ambiguous spoken qty `"do ya teen"` & fused forms | Verified in `test_pickup_resolution.py`, `test_phase5_features.py`, and live Guardian evaluation (`AMBIGUOUS_QUANTITY`, `clarification_required=True`, HTTP `422` pre-approval block). Historical `"Do Yatine"` / `"Duolingo"` transcripts preserved. |
| Numeric ranges & conflicting quantities | Verified in `test_assistant.py`, `test_conversations.py`, `test_pickup_resolution.py` (`"2-3 cupcakes"`, `"ek ya do"`). |
| Duplicate approvals | Verified via idempotent `decision` replay in `test_orders.py` and PostgreSQL race `test_concurrent_identical_approval`. |
| Interrupted network responses | Verified in `tests/browser/finance.spec.ts` (one automatic identical retry + `Check saved records` recovery). |
| Concurrent inventory reservations | Verified in `test_postgres.py` (`test_competing_approvals`, `test_cancel_racing_preparation_commits_one_transition`). |
| Concurrent payment confirmations | Verified in `test_finance.py::test_sqlite_competing_verifications` and `test_postgres.py::test_simultaneous_claim_verification`, `test_concurrent_razorpay_verify_and_webhook_no_double_credit`. |
| Provider quota races | Verified in `test_security_limits.py` and PostgreSQL `test_shared_public_budget_across_connections`. |
| Weekly reporting failures | Verified in `test_finance.py` (`test_midnight_and_carry_over`, `test_week_seed_reconciles_and_is_isolated`) and `tests/browser/finance.spec.ts`. |

### Review of all 32 skipped backend tests (standard SQLite `pytest` run)

| Group / Node ID(s) | Count | Exact Skip Reason | Mandatory Offline? | External Prerequisite | Equivalent Local Verification |
|---|---:|---|---|---|---|
| `tests/backend/test_live_provider.py::test_live_unseen_pickup[...]` (`English`, `Hindi`, `Hinglish`, `missing-time`, `missing-quantity`, `ambiguous`, `injection` x `gemini` & `groq`) | 14 | Requires `VYAPARFLOW_LIVE_TEST=1` | No (opt-in live quota) | Live `GEMINI_API_KEY` + `GROQ_API_KEY` | Mocked provider suites (`test_orders.py`, `test_pickup_resolution.py`, `test_master_scenarios.py` Group I) + bounded `9/9` `0011` live audit (`gemini-3.5-flash-lite` & fallback `openai/gpt-oss-20b`). |
| `tests/backend/test_conversation_evaluation.py::test_conversation_evaluation[...]` (`en-multi`, `hi-order`, `hinglish`, `change-size`, `change-add`, `missing-time`, `missing-count`, `question`, `cancel`, `claim`) | 10 | Requires `VYAPARFLOW_CONVERSATION_TEST=1` | No (opt-in live quota) | Live `GEMINI_API_KEY` | Deterministic conversation suite (`test_conversations.py`, `test_master_scenarios.py` Groups A–D) + bounded `9/9` `0011` live audit covering all intents & modification preservation. |
| `tests/backend/test_postgres.py::` `test_competing_approvals`, `test_shared_public_budget_across_connections`, `test_concurrent_identical_approval`, `test_concurrent_order_changes`, `test_rollback_after_reservation`, `test_simultaneous_claim_verification`, `test_cancel_racing_preparation_commits_one_transition`, `test_concurrent_razorpay_verify_and_webhook_no_double_credit` | 8 | Skips when `database.engine.dialect.name != "postgresql"` (`Run scripts/postgres_audit.py for isolated PostgreSQL tests`) | Yes — executed & passed `8/8` separately | Isolated PostgreSQL `18.3` instance (`scripts/postgres_audit.py`) | Executed & passed **8/8** cleanly via `.\.venv\Scripts\python.exe scripts/postgres_audit.py` on isolated PostgreSQL `18.3`! |

### OD-06 scope & populated demo verification (`schema 0011`)

- **Catalogue & Messages**: Verified `21` SKUs across `20` distinct product names, `40` distinct fictional customer messages in `10` threads, and `7` weekly transaction days (`₹650`, `₹840`, `₹1,100`, `₹350`, `₹1,400`, `₹1,050`, `₹0`) with Golden Day totals `₹2,480` pickup value / `₹1,520` verified / `₹960` unpaid / `₹300` refund obligation / `₹0` refunded (`302 g` cocoa, `950 g` flour, `4` liners consumed, `0` active reservations).
- **Isolation & Payments**: Demo workspaces isolate cleanly by hashed session cookie; `POST /api/demo/reset` requires explicit `"RESET_DEMO_WORKSPACE"` confirmation and is blocked when `APP_ENV=production`. Razorpay remains strictly in `LOCAL_SIMULATED_MOCK` / `RAZORPAY_TEST_MODE` (`rzp_live_` rejected); live phone Meta Cloud API webhooks and hosted Razorpay Test keys remain optional external steps.
- **GitHub Publication Record**: Synchronized cleanly atop existing repository history (`main`, preserving team `qumi-app/` work and branches `qumi-production-scheduling` & `docs/qumi-authorship`) to `https://github.com/Arpit248-3/VyaparFlow` with zero `.env`, DBs, audio, or build secrets.
- **Pending Manual/External Gates**: Regional-language WAV speech accuracy (`hi`, `hinglish`, `kn`, `ta`, `te`), physical microphone testing, native-speaker review, hosted Vercel/Neon deployment, independent baker interviews, and recorded video remain explicitly `PENDING`.

## Final demonstration and implementation freeze · historical `0006` milestone

**LOCAL RELEASE READY · schema 0006.** The final gate passed 138 automated checks across 82 Python, 46 Playwright, three Vitest and seven isolated PostgreSQL 18.3 tests. ESLint, Ruff, TypeScript, the Vite production build, Alembic migration and schema validation, the local production smoke and the PostgreSQL restart check passed. The release scan checked 142 candidate files and seven built assets. The regular Python run skipped 24 opt-in provider cases and seven PostgreSQL cases. The latter passed in the isolated run. The existing Starlette test transport warning remains.

The final [Golden Day walkthrough](QUICK_START_DEMO.md) ran in Chromium against the production ASGI entrypoint and a disposable local PostgreSQL database. Gemini interpreted Ananya’s order and modification and transcribed synthetic audio. The ambiguous first request required a date and time. The six-cupcake change displayed two missing liners and disabled approval. The four-cupcake revision kept the inscription and pickup. A ₹500 report left the balance unchanged until verification. Rahul’s intake received HTTP 429 and succeeded in the same workspace after the 14-second retry delay. An earlier rehearsal reached the expected UI totals and stopped at a scratch automation URL error. The final rehearsal completed the browser, API and direct database checks.

|Final result|Verified value|
|---|---|
|Pickup order value|₹2,480|
|Receipts verified on the business date|₹1,520|
|Outstanding on the day’s pickups|₹960|
|Refund obligation and actual refunds|₹300 to review and ₹0 refunded|
|Order stages|Ananya fulfilled, Rahul ready, Riya cancelled|
|Ingredients|302 g cocoa, 950 g flour and four liners consumed. Zero active reservations and zero liners on hand.|

PostgreSQL held 12 orders and 12 payments in the fictional rehearsal bakery, including the seeded history. The local Windows launcher was restarted on port 5173. Health, proxied readiness and the UI responded, and all 15 SQLite table fingerprints matched before and after restart. Five themes passed the 40-layout Chromium probe. Hosted deployment, physical-device checks, independent baker feedback and a playable recording remain pending. [UI evidence](UI_UX_AUDIT.md#demonstration-experience) · [Manual verification](MANUAL_VERIFICATION.md)

## Workspace refinement · 1 January 2027 IST

**LOCAL RELEASE READY · schema 0006.** The current workspace passed 81 application backend tests, one release-scanner regression, 43 Playwright tests, three Vitest tests and seven isolated PostgreSQL 18.3 tests. ESLint, Ruff, TypeScript, Vite production build and the Alembic schema check passed. The local production smoke passed, and PostgreSQL retained the committed order, payment and reservations after restart. The release scan covered 137 candidate files and seven built assets. [Security audit](SECURITY_AUDIT.md)

Added retry for a failed weekly report, corrected the Reliability Lab’s 320 px layout and fixed the scanner’s classification of the onboarding WebP. Chromium checked forty theme and width combinations and captured thirteen workflow views at mobile and desktop widths. A fresh synthetic recording passed live Gemini transcription. The earlier 24-case provider evaluation and the 21 repeated trials remain dated evidence. Physical devices, independent owner feedback, hosted verification and demo recording are pending. [UI audit](UI_UX_AUDIT.md#dashboard-charts-and-themes) · [AI evaluation](AI_EVALUATION.md) · [Demo storyboard](DEMO_STORYBOARD.md)

## Final acceptance and feature freeze · 1 January 2027 IST

**LOCAL RELEASE READY · schema 0006.** The documented `npm.cmd run local` launcher upgraded the configured SQLite file from 0005 to 0006. Its 13 business and session tables were empty before startup. All 13 matched their pre-migration fingerprints immediately afterward. The launcher returned API health `ok` on port 8000 and proxied readiness `ready` on 5173. Both provider configurations were present and Groq fallback was enabled.

The [targeted live check](AI_EVALUATION.md) passed four fresh messages and blocked the fifth at admission. The 125 automated checks listed below belong to the preceding hardening gate. The latest acceptance used the running app, a disposable API trial and local browser rehearsals. No product changes were required.

Chromium loaded ten sample orders, completed the [storyboard](DEMO_STORYBOARD.md) at 390 × 900 and rechecked the dashboard at 1440 × 900. The first rehearsal stopped when the automation matched both the ready badge and timeline. Selecting the stage badge resolved the script issue. Two isolated sample sessions remain in the local database. Both have twelve orders, twelve verified payments including their seeded history, matching line totals, no foreign-key errors and matching ingredient reservations. The first stopped at Ananya ready and Rahul confirmed. The completed session has Ananya fulfilled, Rahul ready and Riya cancelled.

|Screen|Observed next action|
|---|---|
|Today and Needs attention|The dashboard separates scheduled value, verified funds and unpaid pickups. Open payments reached Riya's ₹300 balance.|
|Intake and conversation|Ananya’s source and missing pickup question were visible. The selected conversation retained her name after reload.|
|Review and impact|The ₹800 approval was visible. The six-cupcake change displayed two missing liners, a four-unit alternative and disabled approval. The corrected preview showed ₹1,520 and changed quantities.|
|Stock and kitchen|Stock showed four available liners initially. The slip displayed the previous and current items, pickup and inscription.|
|Voice and settlement|The browser recorded synthetic speech through Gemini. Explicit transcript editing preceded review. The ₹500 claim stayed reported until verification reduced the balance to ₹1,020.|
|Day reconciliation|After reload the day showed ₹2,480 pickup value, ₹1,520 verified, ₹960 unpaid, ₹300 to review and ₹0 refunded. Consumption was 302 g cocoa, 950 g flour and four liners. No reservations remained.|
|AI Reliability Lab|The technical disclosure showed dated provider metrics and the earlier regression evidence.|

All inspected states fit the viewport horizontally. The local screenshots are in `.cache/freeze-ui`. The presentation sequence was exercised without measuring a timed recording. Physical microphone and independent owner comprehension remain pending. See [manual acceptance](MANUAL_VERIFICATION.md) and [public prerequisites](DEPLOYMENT.md).

## Targeted hardening · prior gate

**LOCAL RELEASE READY** for a fictional bakery at schema 0006. The independent audit below describes the earlier 0005 build. The updated local gate passed 125 automated checks across 81 backend, 34 Playwright, 3 Vitest and 7 isolated PostgreSQL cases. The regular backend invocation skipped the seven database cases and 24 opt-in live cases. The database cases passed separately. Starlette emitted the existing TestClient warning.

Ruff, ESLint, TypeScript, production build, Alembic migration and schema checks passed. PostgreSQL 18.3 passed the production smoke and preserved the committed order, receipt and reservations after restart. The scan covered 128 release files and five assets. See [security checks](SECURITY_AUDIT.md) and [failure history](FAILURE_AND_RESOLUTION_LOG.md).

|Area|Evidence|
|---|---|
|Lost responses|Chromium discarded successful responses for approval, claim reporting and verification. The exact requests replayed once. Reload showed one booking, one claim and ₹100 verified. Two lost responses produced a records check and the owner recovered the pending claim.|
|Kitchen|The revised slip highlights previous and current items, time and notes where changed. Acknowledgement stays visible. A pending edit after preparation was refused. The ledger retained both revisions, two consumed liners and zero reserved liners.|
|Reply checks|The API flags supported allergy, delivery, timing, discount, availability and payment wording. Full-payment claims use verified funds less refunds. Specific amounts in payment confirmations require owner review. The conditional draft remains editable.|
|Reports|Today shows current unpaid amounts for today’s pickups. The weekly table distinguishes current order values from payments verified on each date. Daily stages and refund obligations reflect current records. Historical balances can change.|

The measured 24/24 full and 21/21 repeated live results below belong to the independent audit. The recorded order-service hash changed with production admission and session checks. Prompts, model schemas, extraction, provider routing and review logic retained their measured versions. The targeted checks used local fixtures and the existing live measurements. See [manual handoff](MANUAL_VERIFICATION.md).

## Earlier independent audit · revision 0005

**LOCAL RELEASE READY** for the fictional, single-owner pickup workflow at schema 0005. Hosted verification, physical devices, independent owner feedback and recording remain pending. The [feature matrix](FEATURE_MATRIX.md) maps the original plans and revised requirements to code, tests and gaps. The [Phase 8 audit](FINAL_AUDIT.md) is historical.

## Results from the current workspace

|Check|Result and evidence|
|---|---|
|Backend|78 passed, 30 skipped in the ordinary invocation. The 24 live and six PostgreSQL cases ran separately. One Starlette TestClient deprecation warning.|
|Frontend|3 Vitest and 32 Playwright passes. TypeScript, Vite production build, ESLint and Ruff passed. [Browser audit](UI_UX_AUDIT.md)|
|AI|24/24 fixed cases and 21/21 overlapping challenges. Each run recovered from one Gemini 503. Gemini returned the three-cupcake request from a synthetic Chromium recording. [Cases and latency](AI_EVALUATION.md)|
|PostgreSQL 18.3|6/6 with psycopg. Concurrent last-stock bookings, identical approvals, changes, claim verification, preparation versus cancellation and injected rollback. The local production entrypoint passed readiness, secure session, approval replay, revision, mock receipt, reconciliation and isolation. A stop/start preserved the order, payment and reservation totals. [Security audit](SECURITY_AUDIT.md)|
|Release scan|126 candidate files and five built assets checked. No configured secrets, local profile paths, SQLite contents or supported audio files detected. The original administrative preflight stays local.|
|Reproducibility|A copied project without .env or a database installed 167 npm and 40 Python packages from lockfiles. The launcher migrated SQLite. API health and proxied readiness passed on 18234 and 15234. Chromium seeded ten orders and reloaded all ten. Existing 8000 and 5173 listeners were occupied. See [setup](../README.md) and [incident record](FAILURE_AND_RESOLUTION_LOG.md).|

## Business-day replay

The earlier finance test booked the final basket directly. The enhanced `test_golden_day` runs on an isolated ledger with 5 May 2030 as the report date. The owner enters the first cake manually. Fixed interpretation responses drive the follow-ups through the real HTTP API. The separate live evaluation measures provider behavior.

1. Approve one ₹800 cake. Request a 1.5 kg cake and six cupcakes for ₹1,680. Two missing liners block the change with HTTP 409. The original stays confirmed.
2. Agree on four cupcakes. Replaying approval returns the same ₹1,520 order, retaining the inscription. An enquiry cannot create another booking. The verified ₹500 advance leaves ₹1,020.
3. Book Rahul’s twelve brownies, cancel Riya’s unstarted order, consume reserved ingredients, verify the final ₹1,020 and complete Ananya’s pickup. Rahul remains ready. Both his pickup and Riya’s refund appear tomorrow.
4. The report matched ₹2,480 scheduled order value, ₹1,520 verified today, ₹960 outstanding, ₹300 refund obligation and ₹0 refunded. SQLAlchemy reads confirmed the three stages, ₹1,520 in verified cake payments, zero reservations and zero liners on hand. A separate seven-to-three variation returned ₹1,440, ₹940 outstanding and one available liner.

## OD-06 evidence

|Requirement|Decision|Evidence|
|---|---|---|
|One painful job through day close|Verified locally|Approved pickup changes, kitchen preparation and simulated settlement above.|
|Mobile-first usability|Browser verified, owner validation pending|Six widths plus 320 px keyboard tests. [Manual protocol](MANUAL_VERIFICATION.md)|
|20 products|Verified|20 distinct base names across 21 variants after grouping cake sizes.|
|30 customer examples|Verified|Fresh sample week contains 40 distinct fictional message texts in ten threads.|
|Week of transactions|Verified|Ten orders, six historical days and today. Verified receipts in rupees were 650, 840, 1100, 350, 1400, 1050, 0. [Seed assertions](../tests/backend/test_finance.py)|
|README and startup|Verified locally|Locked install, migrations, isolated seed and reload.|
|Public repository|Prepared, publication pending|Local candidate scan only. [Deployment prerequisites](DEPLOYMENT.md)|
|Two-to-three-minute demonstration|Prepared, recording pending|[2 minute 45 second storyboard](DEMO_STORYBOARD.md). Capture real actions and label time jumps.|
|Owner feedback|Pending|Zero external participants. [Usability script](STAKEHOLDER_IMPACT.md)|
|Simulated money only|Verified in scope|Internal claims, receipt verification and refunds. No real banking, payment or accounting integration.|

## Reproduce

Use [README checks](../README.md), including the disposable PostgreSQL production smoke and release scanner. Run the [opt-in AI commands](AI_EVALUATION.md) separately. The initial setup failure and earlier measurements are recorded in the [resolution log](FAILURE_AND_RESOLUTION_LOG.md). [Remaining risks](KNOWN_LIMITATIONS.md) and [Velqumi alignment](COMPANY_ALIGNMENT.md) delimit the local decision.
