# VyaparFlow

**Local-First AI Order, Kitchen, Inventory & Payment Workbench for Indian Home Bakeries**  
Bengaluru, India · INR (`₹`) · IST (`Asia/Kolkata`, UTC+05:30) · Schema Revision `0011`

> **Release Status:** **LOCAL RELEASE READY & PERMANENT FEATURE FREEZE (`127.0.0.1`).**  
> **Safety Notice:** All payment flows run strictly in `LOCAL_SIMULATED_MOCK` or `RAZORPAY_TEST_MODE` (`rzp_live_` credentials are hard-rejected by configuration). Temporary local webhook tunnels are stopped before handoff. Regional-language speech accuracy (`Hindi`, `Hinglish`, `Kannada`, `Tamil`, `Telugu`), physical microphone testing, native-speaker review, hosted deployment, independent baker interviews, and demo video recording remain **`PENDING`** (see [Known Limitations](#22-known-limitations)). Full hardening report: [MASTER_AUDIT_REPORT.md](docs/final_audit/MASTER_AUDIT_REPORT.md).

---

## 1. Project Introduction

VyaparFlow turns messy multilingual customer chats (English, Hindi, Hinglish, Kannada, Tamil, Telugu) and voice notes into structured, owner-approved bakery orders—without ever letting an LLM mutate inventory, prices, pickup schedules, or payment balances unguarded.

## Qumi development credits

**Himanshu Mankotia** built the Qumi bakery order desk and its backend, and developed the handoff from reviewed VyaparFlow intake to Qumi. [GitHub profile](https://github.com/HimanshuMankotia)

- **Order desk, inventory, and scheduling.** Built the owner workflow for reviewing, booking, preparing, fulfilling, and cancelling orders. Designed the booking data model, ingredient reservations, and production scheduling with daily and weekly capacity limits and separate prep and finishing work. Removed the Ollama integration and added scheduling checks. [Order desk implementation](https://github.com/Arpit248-3/VyaparFlow/commit/a54640f) · [Booking model](https://github.com/Arpit248-3/VyaparFlow/commit/a5d2ec9) · [Scheduling checks](https://github.com/Arpit248-3/VyaparFlow/commit/a447a76)
- **Payments, deliveries, and order changes.** Added payment and refund records, supplier delivery scheduling and receipt, and finishing slots. Built owner-reviewed amendments that preserve the agreed price and recipe for already booked units and apply current terms to added units. [Payments and deliveries](https://github.com/Arpit248-3/VyaparFlow/commit/dca1049) · [Order amendments](https://github.com/Arpit248-3/VyaparFlow/commit/b679ce7)
- **Extraction handoff and review inbox.** Defined the HTTP JSON contract, documented examples, and added integration tests. Built validation for reviewed voice and WhatsApp requests before they enter the Qumi inbox, and made retries safe so the same reviewed message does not create duplicate entries. [JSON contract](https://github.com/Arpit248-3/VyaparFlow/commit/e2e76dc) · [Proposal validation](https://github.com/Arpit248-3/VyaparFlow/commit/202f8d1) · [Retry handling](https://github.com/Arpit248-3/VyaparFlow/commit/aa5af86)
- **Voice intake and evaluation.** Added Wispr Flow streaming, live editable transcription, and checks for multilingual quantities and pickup times. Added the speech evaluation harness, starter labels, and reporting in the Reliability Lab. Live regional speech accuracy remains pending. [Streaming and language checks](https://github.com/Arpit248-3/VyaparFlow/commit/dabbc1f) · [Transcript review](https://github.com/Arpit248-3/VyaparFlow/commit/42704a9) · [Speech evaluation](https://github.com/Arpit248-3/VyaparFlow/commit/2026130)

## 2. Problem Statement

Indian home bakeries and micro-patisseries run almost entirely on WhatsApp chats, phone voice notes, manual UPI screenshots, and notebooks. Common daily failures include:
- Ambiguous quantities (`"do ya teen cupcakes"`, `"2-3"`), half-specified Indian timings (`"aaj evening 5 baje"`, `"kal shaam"`), and contradictory revisions buried in long chat threads.
- Unchecked stock promises (accepting cupcake orders when liner/flour stock is committed to earlier pickups) and overwritten customizations (`Happy Birthday Aarav` lost during weight edits).
- Mixed-up cash claims (`"Maine 500 advance bhej diya"`) treated as verified money before bank confirmation.

## 3. Proposed Solution

VyaparFlow pairs **advisory AI extraction** (`gemini-3.5-flash-lite` primary, optional `openai/gpt-oss-20b` fallback) and **speech transcription** (`whisper-large-v3-turbo` with Gemini fallback) with a **deterministic Python Business Validation & AI Quality Guardian engine** inside a strict human-in-the-loop approval boundary. AI proposes; deterministic Python checks catalogue prices, recipe BOMs, pickup capacity, and ambiguities in IST; **only explicit owner approval writes orders, stock reservations, and ledger movements**.

## 4. Target Users

- Solo cottage/home bakers and custom cake studios in India operating pre-order pickup slots in IST (`Asia/Kolkata`) with INR (`₹`) pricing and dietary/eggless constraints.

## 5. Major Implemented Features

- **11-Page Unified Operations Workspace (`13` navigation routes)** + collapsible sidebar (`240px` / `72px`, `[` shortcut, `localStorage` persistence, responsive mobile bottom dock & drawer): **Today**, **Intake**, **Inbox**, **Orders**, **Stock**, **Approvals**, **Catalogue**, **Kitchen**, **Customers**, **Payments**, **Reports**, **Reliability Lab**, and **Settings**.
- **Balanced Dashboard & 5 WCAG AA Themes**: Live DB-computed KPI strip (including **Catalogue Readiness** showing makeable SKUs from live BOM stock), 7-day charts, Workspace Layout Switcher, and 5 accessible themes (`Saffron Patisserie`, `Berry Velvet`, `Emerald Bazaar`, `Royal Peacock`, `Midnight Ganache` — `>= 4.5:1` contrast verified in Vitest).
- **Interactive Product Catalogue & Detail Drawer**: Search, category chips, `Available only` toggle, sort options, genuine bakery photos (`21/21` verified), live **Recipe Bill of Materials (BOM)** table with bottleneck highlight, **Allergen & Dietary Matrix**, order stats, and persistent CRUD.
- **Deterministic IST Date Resolver & AI Quality Guardian (`backend/pickup.py`, `backend/guardian.py`)**: Resolves `aaj`/`kal`/`parso` + `subah`/`dopahar`/`shaam`/`raat`/`baje` in `Asia/Kolkata`, and flags `AMBIGUOUS_QUANTITY`, `AMBIGUOUS_DATETIME`, `UNCATEGORIZED_ITEM`, `PRICE_AUTHORITATIVE_DB`, `UNSUPPORTED_ALLERGEN_GUARANTEE`, `STOCK_SHORTAGE`, `PICKUP_CAPACITY_EXCEEDED`, `DUPLICATE_SUSPECTED`, `AMBIGUOUS_TARGET_ORDER`, and `POST_PREP_EDIT_BLOCKED`.
- **Free WhatsApp Ingestion & Chat Export Parser (`backend/whatsapp.py`, `Inbox`)**:
  - Official **Meta Cloud API Sandbox Webhook** (`GET` challenge, `POST` raw-body `X-Hub-Signature-256` HMAC-SHA256, `wamid` idempotency, BSUID/`@lid` customer linking, `.ogg` voice note download & transcription).
  - Offline **WhatsApp `.txt`/`.zip` Archive Importer** (Android & iOS Indian date formats, multi-line continuations, `.opus` attachments, Zip-Slip protection).
  - Opt-in dev **WAHA Bridge** (`WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED=false` by default, HMAC-SHA512, unmistakable Terms-of-Service ban-risk warning).
- **Razorpay Test Mode & Local Deterministic Simulator (`backend/razorpay_service.py`)**: Server-side integer paise calculation, `rzp_test_` validation (`rzp_live_` hard-rejected), Checkout & raw-body Webhook HMAC-SHA256 verification (distinct webhook secret + dual idempotency), Test Payment Links, full/partial captured-payment refunds, and a **Local Deterministic Simulator** running the exact same cryptographic path.
- **Populated Demo Workspace & Guided Tour**: 21 SKUs across 20 distinct products, 40 fictional messages, 10 orders, 7 historical days, 5-step interactive tour, and confirmation-gated `POST /api/demo/reset` (disabled when `APP_ENV=production`).

## 6. Unique Differentiators

1. **Zero Autonomous Writes**: AI extraction cannot reserve stock, alter prices, cancel started prep, or credit verified cash; all state mutations happen atomically after owner decision.
2. **Evidence-Linked Proposals**: Follow-up changes preserve untouched fields (pickup, cake inscription) and anchor every quote back to exact customer message substrings.
3. **Honest Safety & Test Mode Framing**: Explicit separation of AI suggestions, unverified payment claims, simulated receipts, and `PENDING` regional WAV speech accuracy (historical `"Do Yatine"` failure preserved).

## 7. Technology Stack

- **Backend**: Python `3.12.10`, FastAPI (`>=0.135`), Uvicorn (`>=0.40`), SQLAlchemy `2.0`, Alembic (`>=1.18`, schema `0011`), Pydantic Settings `v2`, `httpx`, `psycopg[binary]`, SQLite (`vyaparflow.db`) & PostgreSQL `18.3` verified.
- **Frontend**: React `19`, TypeScript `~5.9.3`, Vite `8.4.6`, Tailwind CSS `v4`, `lucide-react`, `@fontsource-variable/dm-sans`.
- **Testing & Quality**: `pytest`, `hypothesis`, `@playwright/test` (Chromium), `vitest`, `ruff`, `eslint`, custom security/release scanner (`scripts/release_audit.py`).

## 8. System Architecture Diagram

```mermaid
flowchart LR
    UI["React 19 + TypeScript UI (11 Pages, 5 Themes)"] <-->|"JSON + HttpOnly Cookie + x-vyaparflow"| API["FastAPI Router Layer (127.0.0.1:8000)"]
    WA["WhatsApp Inputs: Meta Cloud API / .txt-.zip Export / Opt-in WAHA"] -->|"HMAC-SHA256 / Zip-Slip Guard"| API
    Voice["Browser Mic / Uploaded Audio / WA .ogg"] -->|"<= 1 MiB / <= 25 MiB"| STT["Whisper (temp=0, <224t prompt) + Gemini Fallback"]
    STT -->|"Editable Transcript"| UI
    API --> AI["Gemini / Groq Advisory Extraction"]
    AI --> Guard["Python Pickup Resolver (IST) + AI Quality Guardian + Catalogue/Stock Check"]
    Guard -->|"Draft Proposal + Flags"| Owner{"Explicit Owner Decision"}
    Owner -->|"Atomic Lock + Replay Key"| DB[("SQLite (19 tables, 0011) / PostgreSQL 18.3")]
    API --> RZP["Razorpay Test Mode / Local Simulator (HMAC-SHA256, rzp_live_ blocked)"]
    RZP -->|"Signed /verify & /webhook"| DB
```

## 9. AI Interpretation Workflow

1. **Server Clock Injection**: `backend/orders.py`, `backend/conversations.py`, and `backend/interpretation.py` share trusted `Asia/Kolkata` server reference timestamps via `finance.now()`.
2. **Thread Context & Deduplication**: Recent messages (`94%` fuzzy similarity check -> `duplicate=True`), confirmed orders, and pending drafts are inspected cleanly without cross-contaminating other threads.
3. **Structured Pydantic Extraction + Deterministic Validation**: Schema-validated output (`Extraction` / `Conversation`) passes through `backend/pickup.py` (`resolve_pickup`), `backend/review.py` (evidence & catalogue prices), and `backend/guardian.py` (9 safety rules) before reaching **Review** / **Approvals**.

## 10. Whisper and Gemini Transcription Architecture

- **Provider Routing (`SPEECH_PROVIDER=auto`)**: Groq `whisper-large-v3-turbo` (`temperature=0`) runs primary when configured; Gemini handles eligible transient failures (`GEMINI_SPEECH_FALLBACK=true`).
- **Dynamic Prompt & Language Strategy**: Single-language clips pass ISO-639-1 hints (`hi`, `kn`, `ta`, `te`, `en`); **Hinglish (`Auto-detect`)** omits the language field so mixed speech is not forced into a single script. Active catalogue names + bakery terms form a concise `<224`-token prompt.
- **Guardrails (`src/Voice.tsx`)**: Transcripts never auto-submit or mutate proposals; quantities, INR currency values, spoken alternatives (`do ya teen`, `2-3`, `Do Yatine`), customer names, and pickup timings highlight for explicit owner review. See [VOICE_ARCHITECTURE.md](docs/VOICE_ARCHITECTURE.md) and [PHASE_R05.md](docs/recovery/PHASE_R05.md).

## 11. Human Approval Workflow

Every intake path—typed text, edited voice transcript, Meta Cloud API message, or `.txt`/`.zip` archive row—lands as an editable `draft` proposal (`0` bookings, `0` reserved ingredients, `₹0` ledger effect). Only `POST /api/proposals/{id}/decision` with `{ action: "approve", version }` after passing price, stock, pickup notice/capacity, and ambiguity checks commits an `Order` + `Reservation` atomically. Post-preparation edits are rejected (`404`/`409`) and unstarted vs. consumed cancellations handle reservations and refund obligations separately.

## 12. Database Architecture (`schema 0011`)

SQLite (`vyaparflow.db`) and PostgreSQL share `19` tables (`alembic_version` + `18` application tables) managed strictly through Alembic migrations (`0001`–`0011`):
- Core workflow: `workspaces`, `owner_sessions`, `threads`, `proposals`, `turns`, `orders`, `actions`, `request_budgets`
- Catalogue, Stock & CRM: `products`, `ingredients`, `recipes`, `reservations`, `customers`
- Payments & Webhooks: `payments`, `refunds`, `payment_webhook_events`
- WhatsApp Ingestion: `workspace_channels`, `whatsapp_inbound_events`

## 13. Application Screenshots

| Overview — `Saffron Patisserie` (Expanded Sidebar) | Overview — `Emerald Bazaar` (Collapsed `72px` Rail) |
|---|---|
| ![Today Overview - Saffron Patisserie](docs/screenshots/today-saffron.png) | ![Today Overview - Emerald Bazaar](docs/screenshots/today-emerald.png) |

| Catalogue Grid — `Berry Velvet` | Product Detail Drawer (BOM & Allergens) — `Midnight Ganache` |
|---|---|
| ![Catalogue Grid - Berry Velvet](docs/screenshots/catalogue-berry.png) | ![Product Detail Drawer - Midnight Ganache](docs/screenshots/drawer-midnight.png) |

| WhatsApp Inbox & Uploader — `Royal Peacock` | Razorpay Test Simulator Modal | Mobile `390px` Responsive |
|---|---|---|
| ![WhatsApp Inbox - Royal Peacock](docs/screenshots/inbox-royal.png) | ![Razorpay Simulator Modal](docs/screenshots/razorpay-saffron.png) | ![Mobile 390px - Royal Peacock](docs/screenshots/mobile-royal.png) |

## 14. Multilingual Capabilities and Verification Status

| Capability | Status | Scope & Notes |
|---|---|---|
| **UI Localization** (`en`, `hi`, `kn`, `ta`, `te`) | **Verified automatically (`359` keys); native review pending** | Verified in `src/language.test.ts` (0 missing keys) and `tests/browser/phase5-features.spec.ts`. |
| **Multilingual Text & IST Pickup Extraction** | **Verified locally & in 10-case `0011` live check** | Covers English, Devanagari Hindi, Hinglish, and supported Kannada/Tamil/Telugu keywords in `backend/pickup.py`. |
| **Voice Provider Integration & English Synthetic Clip** | **Verified** | Groq Whisper + Gemini fallback + editable controls exercised on synthetic English audio & noisy variant. |
| **Hinglish Quantity Ambiguity Safeguard** | **Safeguard implemented** | Triggers `CLARIFICATION_REQUIRED`; historical `"Do Yatine"` / `"Duolingo"` failure preserved verbatim. |
| **Regional Speech Accuracy (`Hindi`, `Hinglish`, `Kannada`, `Tamil`, `Telugu`)** | **`PENDING`** | Requires authorized human WAV recordings run through `scripts/speech_evaluation.py .cache/multilingual --live`. |

## 15. Exact Local Installation Instructions (Windows PowerShell)

Prerequisites: Python `3.12`, [`uv`](https://docs.astral.sh/uv/), Node `>=24` (`v26.13.0` verified), npm (`11.20.0` verified).

```powershell
# From the repository root
npm.cmd ci
uv sync --locked --cache-dir .cache/uv --link-mode copy
npx.cmd playwright install chromium
Copy-Item .env.example .env
```

*(If running on Windows with Application Control restrictions on `.venv\Scripts\*.exe` wrappers, invoke Python modules directly via `.\.venv\Scripts\python.exe -m <module>`.)*

## 16. Environment Variable Documentation

Configure variables in `.env` (never commit `.env` or set server keys under `VITE_*` prefixes; see [`.env.example`](.env.example)):

| Variable | Default / Example | Purpose |
|---|---|---|
| `APP_ENV` | `local` | Runtime environment (`local`, `test`, `production`) |
| `DATABASE_URL` | `sqlite:///vyaparflow.db` | Primary DB connection (PostgreSQL required if `production`) |
| `MIGRATION_DATABASE_URL` | *(commented)* | Direct DB URL for Alembic migrations when runtime uses pooler |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | *(empty)* / `gemini-3.5-flash-lite` | Optional Gemini key for text extraction & speech fallback |
| `GROQ_FALLBACK_ENABLED`, `GROQ_API_KEY`, `GROQ_MODEL` | `false` / *(empty)* / `openai/gpt-oss-20b` | Groq text fallback and Whisper speech credentials |
| `SPEECH_PROVIDER`, `WHISPER_MODEL`, `GEMINI_SPEECH_FALLBACK` | `auto` / `whisper-large-v3-turbo` / `true` | Speech transcription routing |
| `MINIMUM_PICKUP_NOTICE_MINUTES` | `0` | Optional lead-time window enforced at pickup validation & approval |
| `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_DEFAULT_WORKSPACE_ID` | *(empty)* | Optional official Meta WhatsApp Cloud API Sandbox settings |
| `WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED`, `WAHA_WEBHOOK_SECRET` | `false` / *(empty)* | Opt-in local dev-only WAHA scraper (disabled by default; throwaway test SIMs only) |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | *(empty)* | Optional `rzp_test_` keys (`rzp_live_` rejected); falls back to Local Simulator when unset |

## 17. Application Startup Commands (Windows PowerShell)

**Option A — Unified launcher (migrations + FastAPI on `127.0.0.1:8000` + Vite on `127.0.0.1:5173`):**

```powershell
node scripts/start-local.mjs
# or: npm.cmd run local
```

**Option B — Separate terminals:**

```powershell
# Terminal 1 (Backend)
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log

# Terminal 2 (Frontend)
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Health & readiness endpoints: `http://127.0.0.1:8000/api/health` (`{"status":"ok"}`), `http://127.0.0.1:8000/api/ready` (`{"status":"ready"}`), UI: `http://127.0.0.1:5173`.

## 18. Sample Bakery Demonstration

Select **Explore a sample week** on launch to load **Whisk & Bloom** (`21` catalogue items, `40` messages across `10` threads, `7` days of activity), follow the step-by-step **Golden Day** walkthrough in [QUICK_START_DEMO.md](docs/QUICK_START_DEMO.md), or click **Workspace tour** inside **Today**. Follow the `2:45` recording sequence in [DEMO_STORYBOARD.md](docs/DEMO_STORYBOARD.md).

## 19. Latest Test Results (`schema 0011`)

- **Backend Python (`.\.venv\Scripts\python.exe -m pytest tests/backend -q -p no:cacheprovider`)**: **`217 passed, 32 skipped, 0 failed`** (`178` core + `39` parameterized master scenarios across Groups A–L; all `32` skipped tests are itemized with prerequisites & equivalent local coverage in [MASTER_AUDIT_REPORT.md](docs/final_audit/MASTER_AUDIT_REPORT.md#3-audit-of-all-32-skipped-backend-tests)).
- **Frontend Unit (`npx vitest run`)**: **`5 passed, 0 failed`** (`3` test files: connection recovery, 5 WCAG AA themes `>= 4.5:1`, 5-language key parity).
- **Playwright Chromium E2E (`npm.cmd run browser`)**: **`60 passed, 0 failed, 0 skipped`** (`57` core + `3` final acceptance scenarios `FA-GOLDEN-DAY`, `FA-DEFECT-CE-UI`, `FA-RESPONSIVE-THEMES-CATALOGUE` across `320px..1440px`, `5` themes, and `21` verified photos).
- **Isolated PostgreSQL `18.3` (`.\.venv\Scripts\python.exe scripts/postgres_audit.py`)**: **`8 passed, 0 failed`** concurrent locks, duplicate approvals, `revision` races, verify vs webhook races.
- **Concurrency Read Benchmark (`.\.venv\Scripts\python.exe scripts/workspace_benchmark.py`)**: **`40` requests / `4` workers / `0` failures**, `p50 = 100.4 ms`, `p95 = 220.18 ms`, `440` SQL queries (`0.65 ms` median).
- **Static & DB Integrity**: `ruff check backend tests` (`0`), `npm.cmd run lint` (`0`), `npm.cmd run build` (`0`), `alembic check` (`0` at `0011`), `scripts/release_audit.py` (`0` across `286` files + `28` built assets), SQLite `PRAGMA integrity_check` (`ok`), `PRAGMA foreign_key_check` (`[]`).

## 20. AI Evaluation Results

Refreshed post-hardening live check on `schema 0011` (`gemini-3.5-flash-lite` primary, fallback `openai/gpt-oss-20b`, fixed IST clock `2027-01-01T16:15:00+05:30`): **`9 / 9` representative live cases** passed cleanly in [`LIVE_AI_EVALUATION_RESULTS.json`](docs/final_audit/LIVE_AI_EVALUATION_RESULTS.json) — covering Hinglish (`"aaj evening 5 baje"` -> `2027-01-01T17:00`), Hindi Devanagari, follow-up weight upgrades (`1 kg -> 1.5 kg` preserving pickup & inscription), confirmation enquiries (`Defect A/B` routing cleanly as read-only `Review confirmation enquiry`), prefilled payment claims (`Defect C` -> `50000` paise), missing info (`AMBIGUOUS_QUANTITY`, `AMBIGUOUS_DATETIME`, `UNCATEGORIZED_ITEM`), and cupcake liner `STOCK_SHORTAGE` (`409` approval block), plus a full **Live AI Chromium + SQLite DB flow** ([`LIVE_BROWSER_EVIDENCE.json`](docs/final_audit/LIVE_BROWSER_EVIDENCE.json)). Full logs & preserved historical `24/24` + `21/21` runs: [AI_EVALUATION.md](docs/AI_EVALUATION.md).

## 21. Security Safeguards

Hashed SHA-256 `HttpOnly` / `SameSite=Strict` session cookies, `x-vyaparflow: 1` write CSRF guard, PostgreSQL/SQLite lock-based concurrency, webhook HMAC-SHA256 / SHA-512 raw-body signature verification, historical WhatsApp timestamp preservation & cross-customer thread isolation, Zip-Slip upload defense, `1 MiB` audio / `1.5 MiB` API / `26 MiB` import body limits, hard rejection of `rzp_live_` payment keys, `0` npm vulnerabilities (`npm audit`), `40` runtime/dev Python packages clean across `.venv` (`api.osv.dev` batch check; installer tool `pip 25.0.1` has `12` installer advisories unrelated to app runtime), and `0` secrets across Git history. Full review: [SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md) and [PHASE_F14_SECURITY.md](docs/final_audit/PHASE_F14_SECURITY.md).

## 22. Known Limitations

- **No Real Banking or Live Money Movement**: Razorpay supports `RAZORPAY_TEST_MODE` (`rzp_test_`) and `LOCAL_SIMULATED_MOCK` only; real settlements, UPI payouts, and GST tax filing are out of scope.
- **Pending Manual & External Gates**: Regional-language speech WAV accuracy (`hi`, `hinglish`, `kn`, `ta`, `te`), physical microphone testing, native-speaker review, independent baker interviews, demo video capture, live Meta WhatsApp phone webhook verification (`cloudflared`), and hosted Vercel + Neon deployment verification remain **`PENDING`** (see [KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) and [MANUAL_VERIFICATION.md](docs/MANUAL_VERIFICATION.md)).
- **Unofficial WhatsApp Scrapers**: WAHA dev bridge stays disabled by default (`WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED=false`) due to Meta Terms-of-Service ban risks.

## 23. Future Scope

Multi-user kitchen/staff roles and permissions, immutable end-of-day accounting snapshots, authorized hosted preview deployment ([DEPLOYMENT.md](docs/DEPLOYMENT.md)), physical phone field studies with native speakers, and verified delivery logistics integrations.
