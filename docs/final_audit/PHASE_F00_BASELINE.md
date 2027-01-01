# Phase F0 — Safe Preflight, Backup & Baseline Verification

**Executed:** `2027-01-01 23:46 IST` · **Schema:** `0011` (`19` SQLite tables) · **Git:** `main` (`376bcda` pushed; `6` local WhatsApp doc updates from prior tunnel setup).

## 1. Non-Destructive Backup & Data Preservation

- Online SQLite hot backup created at `.cache/backups/vyaparflow-f0-baseline.db` (`864,256` bytes).
- SQLite verification: `PRAGMA integrity_check` = `[('ok',)]`, `PRAGMA foreign_key_check` = `[]`, `alembic check` = `0`.
- Active manually tested WhatsApp workspace `6551e436-a76f-4620-829e-5b32b77d6493` (`'Whisk & Bloom'`, `orders=10`, `wa_events=1`, `payments=11`) confirmed present and untouched.
- **Safety invariant:** All automated Python, Chromium, PostgreSQL, and browser-acceptance runs target isolated temporary SQLite databases or disposable PostgreSQL clusters; zero destructive operations ever run against `vyaparflow.db`.

## 2. Running Processes & Environment Readiness (Presence-Only Check)

- **Frontend:** `http://127.0.0.1:5173` listening (PID `27076`, Vite dev server).
- **Backend:** `http://127.0.0.1:8000` listening (PID `23708`, Uvicorn ASGI).
- **Webhook-only proxy:** `127.0.0.1:8001` listening (PID `13460`).
- **Configured `.env` flags (values redacted):**
  - `APP_ENV` (`local`), `DATABASE_URL` (`sqlite`), `GEMINI_API_KEY` (`set=True`), `GEMINI_MODEL` (`gemini-3.5-flash-lite`), `GROQ_FALLBACK_ENABLED` (`true`), `GROQ_API_KEY` (`set=True`), `GROQ_MODEL` (`openai/gpt-oss-20b`).
  - `WHATSAPP_ACCESS_TOKEN` (`set=True`), `WHATSAPP_PHONE_NUMBER_ID` (`set=True`), `WHATSAPP_VERIFY_TOKEN` (`set=True`), `WHATSAPP_APP_SECRET` (`set=True`), `WHATSAPP_DEFAULT_WORKSPACE_ID` (`6551e436-...`), `WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED` (`false`).

## 3. Baseline Automated State (Before F1–F14 Hardening)

| Gate | Outcome | Reference |
|---|---|---|
| `ruff check .` | `0` | Live run `23:46 IST` |
| `alembic check` | `0` (`0011` head) | Live run `23:46 IST` |
| `scripts/release_audit.py` | `0` (`254` release files, `28` built assets) | Live run `23:46 IST` |
| `npx vitest run` | `5 passed` (`3` files) | Live run `23:46 IST` |
| Prior latest full backend / Chromium / Postgres | `178 passed, 32 skipped` Python; `57 passed` Chromium; `8 passed` PostgreSQL | `task-1448` baseline before hardening |
| Prior manual WhatsApp verification | End-to-end cake order (`₹800`) -> `1.5 kg` update (`₹1,200`, `90 g` cocoa, `450 g` flour) -> `₹500` manual claim verified -> `₹700` simulated Razorpay checkout (`₹0` outstanding) | Recorded by owner in Section 1 |

## 4. Open Defects & Gaps to Fix in F1–F14

1. **Defect A:** Confirmation enquiries (`"Didi confirm kar dena mera kal 5 baje wala 1.5 kg..."`) misclassified as modifications (`change`), clearing pickup and triggering `AMBIGUOUS_DATETIME`.
2. **Defect B:** Explicit no-change confirmation enquiries (`"...confirmed hai na? Koi change nahi karna hai, bas confirmation chahiye."`) falling through to generic `Review order` manual form asking whether customer wants to place an order.
3. **Defect C:** Payment claims (`"Didi maine 500 rupees advance pay kar diye hain..."`) showing manual form without pre-extracting `₹500`, pre-selecting the single eligible active order, or populating a pending claim workflow.
4. **Defect D:** Unexpected manual-entry fallbacks without surface-level diagnostics distinguishing provider error, schema rejection, context omission, or conservative routing.
5. **Defect E:** Misleading `Review order` heading shown for enquiries and payment claims.
6. **F10 Interactive Reliability Lab:** Missing consolidated interactive category-filterable evidence matrix and sanitized JSON/CSV downloads across all verification categories.

**F0 Exit Gate Verdict:** **PASS** — Hot backup verified, live processes healthy, workspace `6551e436-...` intact, ready for Phase F1.
