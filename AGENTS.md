# VyaparFlow Workspace Constitution (Always Active)

## 1. Zero-Hallucination & Read-Before-Edit Law
- Read every file before referencing, editing, or citing it. Never invent file paths, API routes, DB columns, React components, env vars, or test counts.
- Never claim any test, build, lint, DB check, or browser check passed unless executed in this session with verbatim command, exit code, and raw summary output pasted in the audit report.
- Preserve all 197 baseline passing automated checks (137 Python, 50 Chromium, 3 Vitest, 7 isolated PostgreSQL) and all 14 existing database tables with zero data loss.

## 2. Zero-Hardcode & Zero-Fake-Logic Law
- Every KPI card, catalogue item, product detail drawer, stock bar, order lifecycle record, payment ledger row, calendar event, and chart MUST be computed dynamically from the real SQLite/PostgreSQL database through FastAPI endpoints.
- Never hardcode static mock datasets in React views, fake "Payment Succeeded" toggles that bypass HMAC verification, stubbed endpoints returning static 200 blobs, dead buttons, or placeholder screens.
- Never weaken, skip, xfail, delete, or loosen assertions in any existing test (`pytest.mark.skip`, `test.skip`, `.only`, inflated timeouts to hide broken rendering).
- Never hardcode or commit real or test credentials (`rzp_test_`, `rzp_live_`, Meta tokens, Groq/Gemini keys). Load secrets strictly from `.env` and keep `.env.example` sanitized.

## 3. Core Business Safety & R5 Honesty Invariants
- AI understands conversations; the deterministic Python backend validates catalogue prices, stock, dates, duplicates, and capacity; the human owner explicitly approves before orders, inventory reservations, or payment balances change.
- Ambiguous quantities (`"do ya teen"`, `"2-3"`, `"ek ya do"`, fused phonetic forms like `"Do Yatine"`) and ambiguous dates/times (`"kal evening"` without a clock hour) MUST trigger `CLARIFICATION_REQUIRED` and never silently confirm.
- Never label Razorpay Test Mode or Local Simulated Mock payments as real bank settlements. Hard-reject `rzp_live_` keys in local mode.
- Never claim R5 regional-language speech accuracy (Hindi, Hinglish, Kannada, Tamil, Telugu), physical microphone testing, or native-speaker validation passed without real authorized WAV recordings. Do NOT generate synthetic voices. Preserve prior failed `"Do Yatine"` evidence.
- Stay strictly local (`127.0.0.1`) for runtime execution (never deploy externally or purchase paid services); GitHub commits and pushes are permitted strictly for the explicitly authorized repository `https://github.com/Arpit248-3/VyaparFlow`.