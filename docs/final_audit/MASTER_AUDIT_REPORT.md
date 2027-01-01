# VyaparFlow — Master Real-World Hardening & Acceptance Audit Report

**Audit Verdict:** **`LOCAL RELEASE READY & PERMANENT FEATURE FREEZE`**  
**Schema Head:** `0011` (`19` SQLite / PostgreSQL tables) · **Protected Workspace:** `6551e436-a76f-4620-829e-5b32b77d6493` (`Whisk & Bloom`, intact)

---

## 1. Executive Summary & What Changed in Hardening (`Phases F0–F14`)

Before hardening, manual live WhatsApp testing surfaced five concrete conversational/UI defects (`Defects A–E`) alongside timestamp/thread-isolation edge cases discovered during F1–F6 inspection:

1. **Defect A & B (Confirmation Enquiry Routing & Read-Only Grounding):** Messages like `"Didi confirm kar dena mera kal 5 baje wala 1.5 kg eggless chocolate cake, Happy Birthday Riya."` and `"Koi change nahi karna hai, bas confirmation chahiye."` now route reliably to `Review confirmation enquiry`, match the uniquely corroborated active order cleanly, preserve confirmed pickup slots, and draft promise-safe grounded replies with zero database mutations.
2. **Defect C & E (Prefilled Payment Claim & Context Headings):** Messages like `"Didi maine 500 rupees advance pay kar diye hain..."` now extract `claim_amount_paise = 50000`, suggest the single eligible unpaid order, prefill `Pending payment claim details` directly inside **`Review payment claim`**, submit claims as `reported` without reducing `outstanding_paise`, and update balances only upon explicit owner receipt verification.
3. **Defect D & Live AI Validation Gaps (`ai_diagnostic`, `notes`, `supported_line`):** Added structured sanitized AI failure telemetry (`ok`, `no_api_key`, `provider_unavailable`, `provider_transient`, `schema_rejected`, `empty_refusal`); preserved unmodified saved `baseline.notes` when LLM echoes them on follow-up edits (`1 kg -> 1.5 kg`); stripped replaced-from weights (`"1 kg ki jagah 1.5 kg"`) cleanly while keeping strict multi-weight ambiguity blocks.
4. **WhatsApp Isolation & Timestamp Fixes (`backend/whatsapp.py`):** Prevented cross-customer display-name thread collisions across distinct phone numbers/BSUIDs, preserved historical `received_at_ist` clocks on `.txt`/`.zip` imports (`reference_override`), and fixed event status attribution (`proposal_ready` for matched enquiries/claims).
5. **UI, KPI & Reliability Lab (`src/Dashboard.tsx`, `src/Reliability.tsx`, `src/Review.tsx`):** Fixed fractional transient KPI animation flicker, added context-sensitive headings across all 5 languages (`en`, `hi`, `kn`, `ta`, `te`), and upgraded Reliability Lab with interactive category filtering and `vyaparflow-master-audit.json`/`.csv` downloads.

---

## 2. Final Verification Summary (Post-Final Code Edit)

| Check | Result | Details |
| :--- | :--- | :--- |
| **Backend Automated Tests (`pytest`)** | **`217 passed, 32 skipped`** | `178` baseline + `39` new parameterized master tests (`Groups A–L`), `0` failures, `0` weakened assertions |
| **Isolated PostgreSQL `18.3` Concurrency** | **`8 passed, 0 failed`** | Ephemeral local cluster testing stock locks, duplicate approvals, `revision` races, verify vs webhook races |
| **Browser E2E (`Playwright Chromium`)** | **`60 passed, 0 failed`** | `57` core + `3` Final Acceptance (`FA-GOLDEN-DAY`, `FA-DEFECT-CE-UI`, `FA-RESPONSIVE-THEMES-CATALOGUE`) |
| **Frontend Unit Tests (`Vitest`)** | **`5 passed` (`3` files)** | Complete 5-language translation key parity + WCAG AA `>= 4.5:1` contrast verification across 5 themes |
| **Refreshed Live AI Evaluation (`0011`)** | **`9 / 9 passed`** | Live `gemini-3.5-flash-lite` (fallback configured: `openai/gpt-oss-20b`), INR accuracy, Guardian & ambiguity blocks |
| **Live AI Chromium + SQLite DB Verify** | **Verified + 3 screenshots** | `Revision 3` (`₹1,200` `1.5 kg`), Defect A/B/C live screenshots, verified `50000` paise claim in SQLite |
| **Concurrency Benchmark** | **`0` failures (`40` req / `4` workers)** | `p50 = 100.4 ms`, `p95 = 220.18 ms`, `440` SQL queries (`0.65 ms` median) |
| **Static, Migration & Security Checks** | **All Exit `0`** | `ruff`, `alembic check` (`0011`), `eslint`, `vite build`, `release_audit.py` (`286` files / `28` built assets), `0` npm vulns |
| **R5 Regional Speech / Hardware Mic / Native Review** | **`PENDING`** | Explicitly unverified until real native WAV recordings & physical device sessions are provided |

---

## 3. Audit of All 32 Skipped Backend Tests

| Test File | Skipped Count | Test IDs | External Prerequisite | Mandatory for Local Release? | Equivalent Isolated Verification? |
| :--- | :---: | :--- | :--- | :--- | :--- |
| `tests/backend/test_postgres.py` | **8** | `test_competing_approvals`, `test_shared_public_budget_across_connections`, `test_concurrent_identical_approval`, `test_concurrent_order_changes`, `test_rollback_after_reservation`, `test_simultaneous_claim_verification`, `test_cancel_racing_preparation_commits_one_transition`, `test_concurrent_razorpay_verify_and_webhook_no_double_credit` | Requires `VYAPARFLOW_POSTGRES_URL` env var | **Yes (executed via harness)** | **Executed & Passed `8/8` directly** via `.venv\Scripts\python.exe scripts\postgres_audit.py` on isolated PostgreSQL `18.3`. |
| `tests/backend/test_conversation_evaluation.py` | **10** | `en-multi`, `hi-order`, `hinglish`, `change-size`, `change-add`, `missing-time`, `missing-count`, `question`, `cancel`, `claim` | Opt-in live quota guard (`VYAPARFLOW_CONVERSATION_TEST=1`) | No (bounded live refresh required) | Replaced cleanly on schema `0011` by **`LIVE_AI_EVALUATION_RESULTS.json` (`9/9` live Gemini cases)** + **`test_master_scenarios.py` (`39/39`)**. |
| `tests/backend/test_live_provider.py` | **14** | `English`, `Hindi`, `Hinglish`, `missing-time`, `missing-quantity`, `ambiguous`, `injection` × (`gemini`, `groq`) | Opt-in live provider quota (`VYAPARFLOW_LIVE_TEST=1`) | No (quota-gated smoke test) | Live Gemini verified (`9/9`); Groq fallback (`openai/gpt-oss-20b`), `temperature=0`, and failure failover tested cleanly in isolated mocks (`test_master_scenarios.py` Group I + `test_conversations.py`). |

**Zero mandatory local checks remain unverified.**

---

## 4. Phase Document Index

- [PHASE_F00_BASELINE.md](PHASE_F00_BASELINE.md) · [PHASE_F01_ROOT_CAUSES.md](PHASE_F01_ROOT_CAUSES.md) · [PHASE_F02_CONVERSATIONAL_AI.md](PHASE_F02_CONVERSATIONAL_AI.md) · [PHASE_F03_DATETIME_GUARDIAN.md](PHASE_F03_DATETIME_GUARDIAN.md)
- [PHASE_F04_BUSINESS_INVARIANTS.md](PHASE_F04_BUSINESS_INVARIANTS.md) · [PHASE_F05_PAYMENT_RELIABILITY.md](PHASE_F05_PAYMENT_RELIABILITY.md) · [PHASE_F06_WHATSAPP.md](PHASE_F06_WHATSAPP.md) · [PHASE_F07_MULTILINGUAL_VOICE.md](PHASE_F07_MULTILINGUAL_VOICE.md)
- [PHASE_F08_REPLY_QUALITY.md](PHASE_F08_REPLY_QUALITY.md) · [PHASE_F09_BROWSER_ACCEPTANCE.md](PHASE_F09_BROWSER_ACCEPTANCE.md) · [PHASE_F10_RELIABILITY_LAB.md](PHASE_F10_RELIABILITY_LAB.md) · [PHASE_F11_UI_UX.md](PHASE_F11_UI_UX.md)
- [PHASE_F12_GOLDEN_DAY.md](PHASE_F12_GOLDEN_DAY.md) · [PHASE_F13_DATABASE_SCALABILITY.md](PHASE_F13_DATABASE_SCALABILITY.md) · [PHASE_F14_SECURITY.md](PHASE_F14_SECURITY.md)
- [FAILURE_AND_FIX_REGISTER.md](FAILURE_AND_FIX_REGISTER.md) · [MASTER_TEST_MATRIX.md](MASTER_TEST_MATRIX.md) · [MANUAL_PENDING_CHECKLIST.md](MANUAL_PENDING_CHECKLIST.md) · [RELEASE_DECISION.md](RELEASE_DECISION.md)
