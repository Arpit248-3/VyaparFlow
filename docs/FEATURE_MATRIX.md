# Feature matrix

Use the [feature status matrix](FEATURE_STATUS.md) for implementation and verification evidence. The [company alignment map](COMPANY_ALIGNMENT.md) covers the business benefit, planned phase and demonstration for each strategic focus. See the [product requirements](PRODUCT_REQUIREMENTS.md) for acceptance conditions.

The [OD-06 audit](FINAL_LOCAL_AUDIT.md) maps release requirements to evidence. The [Phase 6 report](phases/PHASE_06.md) records local exception navigation, reconciliation, keyboard review, reliability evaluation and production smoke results.

## Release classification matrix (`schema 0011`)

| Classification | Capabilities | Notes / Evidence Boundary |
|---|---|---|
| **1. Verified locally** | Core bakery intake -> deterministic IST clock (`aaj`/`kal`/`parso` + `baje`) -> AI Quality Guardian (`9` rules) -> human approval -> order lifecycle -> recipe BOM/reservations/consumption -> Razorpay Local Deterministic Simulator (HMAC-SHA256 Checkout & Webhook, refunds, `rzp_live_` block) -> 11-page React UI (`13` routes), `5` WCAG AA themes, collapsible sidebar, Product Detail Drawer, Customer CRM, Kitchen batch rollup, Daily/Weekly reports, Interactive Guided Tour, confirmation-gated Demo Reset, WhatsApp `.txt`/`.zip` offline parser, session/rate/security bounds, isolated PostgreSQL `8/8` concurrency + restart | Verified via `178` Python, `57` Chromium, `5` Vitest, `8` PostgreSQL, live Playwright audit, and SQLite integrity/FK checks. Simulated / test-only money. |
| **2. Implemented but partially verified** | Multilingual UI localization (`en`, `hi`, `kn`, `ta`, `te` — `359` keys), Groq Whisper (`temperature=0`, `<224`-token prompt) + Gemini speech fallback & post-transcription highlights | Automated key coverage (`language.test.ts`), Chromium locale switching, and synthetic English Whisper audio passed. Native-speaker UX copy review and regional speech WAV accuracy remain open. |
| **3. Optional integration** | Official Meta WhatsApp Cloud API sandbox webhooks (`GET`/`POST` HMAC-SHA256, `wamid` idempotency, `.ogg` voice notes), live `rzp_test_` Razorpay Test Mode Checkout, opt-in dev WAHA bridge (`WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED=false` default, HMAC-SHA512) | Coded and cryptographically tested locally with signed mock/unit payloads (`test_whatsapp.py`, `test_razorpay.py`); core acceptance does not require live external credentials or tunnels. |
| **4. Requires manual verification** | Regional-language WAV speech accuracy (`hi.wav`, `hinglish.wav`, `kn.wav`, `ta.wav`, `te.wav`), physical phone/desktop microphones, native-speaker review, independent home-baker trial, 2m45s recorded demo video | See [MANUAL_VERIFICATION.md](MANUAL_VERIFICATION.md), [MULTILINGUAL_SUPPORT.md](MULTILINGUAL_SUPPORT.md), and [DEMO_STORYBOARD.md](DEMO_STORYBOARD.md). |
| **5. Requires hosted verification** | Vercel Python ASGI preview, Neon pooled vs direct migrations, trusted ingress forwarding headers, WAF edge rate limits, expired demo scheduled cleanup, physical phone over public HTTPS | Local loopback ASGI deployment smoke passed against disposable PostgreSQL; live public deployment awaits explicit authorization ([DEPLOYMENT.md](DEPLOYMENT.md)). |
| **6. Future scope** | Multi-user baker/staff RBAC, live Indian banking/UPI bank settlement or GST tax invoicing, immutable accounting period close snapshots, delivery logistics tracking | Deliberately out of scope for the frozen single-owner pickup release candidate. |

## Local feature inventory

|Capability|Implementation and verification|Scope|
|---|---|---|
|Pending draft correction|[R1](recovery/PHASE_R01.md) and [R2](recovery/PHASE_R02.md) cover target selection and date resolution.|Owner approval remains required.|
|Message language|[R3](recovery/PHASE_R03.md) records five live regional examples and separate simulated API cases.|Selected wording and product aliases; deterministic IST resolver handles `aaj`/`kal`/`parso` + `subah`/`dopahar`/`shaam`/`raat`.|
|Interface language|[R4](recovery/PHASE_R04.md), `src/language.ts`, `src/regional.ts`, `src/language.test.ts` cover `en`, `hi`, `kn`, `ta`, `te` (`359` keys, `0` missing).|UI localization verified across all 5 locales in Vitest & Chromium. Native-speaker review pending.|
|Speech|[R5](recovery/PHASE_R05.md) records Groq Whisper (`temperature=0`, `<224`-token prompt), Gemini fallback and editable transcripts.|English synthetic checks passed. Hinglish quantity ambiguity safeguard (`CLARIFICATION_REQUIRED`) implemented; historical `"Do Yatine"` preserved; regional WAVs pending.|
|WhatsApp ingestion & Inbox|`backend/whatsapp.py`, `src/WhatsAppInbox.tsx`, migration `0008`: Meta Cloud API webhook (HMAC-SHA256 + `wamid` idempotency + BSUID/@lid + `.ogg` voice notes), native `.txt`/`.zip` Android/iOS parser (Zip-Slip & size-capped), opt-in dev WAHA bridge (HMAC-SHA512, disabled by default).|Inbox threads feed explicit `Analyze with AI` -> Guardian -> owner approval. Live phone delivery requires optional `cloudflared` + Meta credentials.|
|Conversation intake and context|Paste, edit voice transcripts, or ingest WhatsApp Inbox threads. View selected thread, evidence, clarification and proposed changes.|Multi-order ambiguity stays in review; unstarted edits require owner approval.|
|Human-supervised approval & AI Quality Guardian|`backend/guardian.py` (`evaluate_guardian`), `backend/orders.py`: catches uncatalogued items, DB price overrides, ambiguous qty/dates, unsupported allergen guarantees, shortages, capacity collisions, duplicates and post-prep edit blocks.|AI output is strictly advisory. Deterministic DB price & stock checks run before atomic commits.|
|Order, Kitchen & CRM workspaces|`src/WorkspaceViews.tsx`, `src/Inventory.tsx`, `backend/catalogue_crm.py`: searchable filterable orders, inline edits, Kitchen IST schedule + batch ingredient rollup + stage transitions (`reserved` -> `consumed`), and persistent Customer CRM (`/api/customers`).|Pickup-only. Catalogue items, recipes and CRM records persist dynamically in SQLite/PostgreSQL.|
|Interactive Catalogue & Product Detail Drawer|`src/Catalogue.tsx`, `src/ProductDrawer.tsx`, `backend/catalogue_crm.py`: clickable SKU cards with verified photography, live BOM table + bottleneck + makeable units + Allergen Matrix + order stats + add/edit modals.|Backed dynamically by `/api/catalogue/{sku}/details` and `POST`/`PATCH /api/catalogue`.|
|Payments & Razorpay Test Mode|`backend/razorpay_service.py`, `backend/finance.py`, `src/RazorpayModal.tsx`, `migration 0009`: server-side paise calc, `rzp_test_` validation (`rzp_live_` hard-blocked), Checkout/Webhook HMAC-SHA256, dual-layer idempotency, Test Links, refunds & Local Deterministic Simulator.|No real money moves locally; audit badges distinguish `RAZORPAY TEST MODE`, `LOCAL SIMULATED MOCK` and `MANUAL OWNER RECEIPT`.|
|Dashboard, collapsible sidebar & 5 themes|`src/WorkspaceNavigation.tsx`, `src/Dashboard.tsx`, `src/themes.css`, `src/themeDefinitions.ts`: persistent `240px`/`72px` collapsible sidebar + mobile drawer, adjusted Catalogue KPI card, layout switcher and 5 WCAG AA themes (`>= 4.5:1`).|All 5 themes and responsive viewports (`1440px`, `1024px`, `390px`, `320px`) verified in Vitest & Chromium.|
|Guided Demo Tour & Workspace Reset|`src/BusinessDay.tsx`, `src/WorkspaceViews.tsx`, `POST /api/demo/reset`: interactive 5-step tour and confirmation-gated `RESET` demo reseed (disabled in `production`).|Seeded bakery uses fictional data in local loopback mode.|
|Release engineering & scalability|Schema `0011` (`18` app tables + `alembic_version`), composite indexes, paginated `/api/history` & WhatsApp `/events`, isolated PostgreSQL `8/8` concurrency/smoke/restart, `scripts/release_audit.py`.|Hosted public deployment remains outside local loopback scope.|

## Independent traceability · 1 January 2027

The 18 blueprints are design inputs. The local requirement set comes from [product requirements](PRODUCT_REQUIREMENTS.md) and the [independent audit](FINAL_LOCAL_AUDIT.md). T numbers refer to the original test matrix. Each test file below is under tests/backend or tests/browser.

|Requirement|Implementation|Evidence and decision|
|---|---|---|
|Intake, rejection and approval T01–04|orders.py, App.tsx, Review.tsx|Verified. test_orders.py, test_restart.py, orders.spec.ts verify edits, price, replay and refresh.|
|Context and ambiguity T05–09|conversations.py, review.py, pickup.py, guardian.py|Verified on fixed & IST-clock inputs (`test_conversations.py`, `test_phase1_continuation.py`, `test_phase5_features.py`).|
|Repeated imports T10–11, T23|orders.prior_import, inventory.replay, whatsapp.py|Verified for same import key, `wamid` idempotency, separate booking and action-key conflicts.|
|Stock, Catalogue BOM & capacity T12–16, T33|inventory.py, finance.capacity, catalogue_crm.py|Verified (`test_inventory.py`, `test_finance.py`, `test_catalogue_crm.py`, `test_postgres.py`).|
|Kitchen batch rollup & cancellation T17, T36|orders.stage, Inventory.tsx, Handoffs.tsx, WorkspaceViews.tsx|Verified (`test_finance.py`, `test_postgres.py`, `test_phase5_features.py`, `workspace.spec.ts`).|
|Mock claims, Razorpay Test Mode & refunds T18–21|orders.py, finance.account, razorpay_service.py, RazorpayModal.tsx|Verified (`test_finance.py`, `test_razorpay.py`, `test_workflow_safety.py`, `test_postgres.py`, `razorpay.spec.ts`).|
|Atomic changes T22–25, T38|orders.decide, inventory.lock_workspace, session dependency|Verified (`test_postgres.py`, `test_orders.py`, `test_conversations.py`, `test_inventory.py`).|
|AI Quality Guardian, outages & WhatsApp ingestion T26–27|providers.py, interpretation.py, guardian.py, whatsapp.py|Verified (`test_live_provider.py`, `test_whatsapp.py`, `test_phase5_features.py`, `whatsapp.spec.ts`, `phase5-features.spec.ts`).|
|Interrupted writes T28|bakery.ts, App.run, request keys and decision receipts|Verified in Chromium (`finance.spec.ts`). Real-device outages remain pending.|
|Daily close and carry-over T29–30, T37|finance.reports, sample.py|Verified (`test_finance.py`, `test_workflow_safety.py`).|
|UI themes, collapsible nav, mobile layout & localization T31–32, T35|themes.css, themeDefinitions.ts, WorkspaceNavigation.tsx, language.ts, regional.ts|Verified (`themes.spec.ts`, `phase4-ui.spec.ts`, `phase5-features.spec.ts`, `connection.spec.ts`, Vitest). Physical phones pending.|
|Payment language and replies T34, T39|assistant.promise_issues, guardian.py, Replies.tsx|Verified (`test_assistant.py`, `test_phase5_features.py`, `voice.spec.ts`).|
|Public request & webhook safeguards|limits.py, orders.owner, whatsapp.py, razorpay_service.py|Verified locally (`test_security_limits.py`, `test_whatsapp.py`, `test_razorpay.py`, `test_postgres.py`). Live internet deployment out of scope.|
|Voice, questions and exceptions|Voice.tsx, Questions.tsx, BusinessDay.tsx, voice.py|Verified with synthetic audio (`voice.spec.ts`, `release.spec.ts`, `test_phase1_continuation.py`). Physical mic & regional WAVs pending.|
|Hosted phone workflow T40|backend/vercel.py, deployment_smoke.mjs|Local loopback smoke passed. External hosting remains out of scope for local-only mode.|

Editable catalogue items (`POST`/`PATCH /api/catalogue`), persistent Customer CRM (`GET`/`POST`/`PATCH /api/customers`), Kitchen batch ingredient rollups, and interactive demo tour/reset are now implemented on schema `0011`. Multi-user team roles, tax filing, real banking transfers, and live Meta/Razorpay hosted testing remain outside local verification.
