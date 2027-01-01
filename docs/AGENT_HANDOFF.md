# Agent handoff

**Current checkpoint · schema `0011` (`18` app tables + `alembic_version`), local-only (`127.0.0.1`).**

## Local startup & tooling on Windows PowerShell

- Start backend + frontend together: `node scripts/start-local.mjs` (serves FastAPI on `http://127.0.0.1:8000` and Vite/React on `http://127.0.0.1:5173`), OR launch them in separate terminals via `.venv\Scripts\Activate.ps1` -> `uvicorn backend.main:app --host 127.0.0.1 --port 8000` and `npm run dev -- --host 127.0.0.1 --port 5173`.
- Because Windows Application Control may block `.venv\Scripts\*.exe` wrappers, invoke Python tools as module entrypoints: `.venv\Scripts\python.exe -m pytest`, `-m alembic`, `-m ruff`.
- For pytest runs on Windows, isolate cache safely: `.venv\Scripts\python.exe -m pytest tests/backend -q -p no:cacheprovider --basetemp .cache\pytest-run`.
- For isolated PostgreSQL 18.3 concurrency & deployment smoke verification: `.venv\Scripts\python.exe scripts/postgres_audit.py --deployment-smoke --psycopg`.

## Environment & security guardrails

- Read all secrets exclusively from `.env` (see `.env.example` for sanitized placeholders). Never commit `rzp_test_`, `rzp_live_`, `gsk_`, `AIza`, or `EAAG` tokens.
- **Hard local safety rule**: `backend/config.py` hard-rejects any `RAZORPAY_KEY_ID` starting with `rzp_live_`. Only `rzp_test_` keys or unset credentials (`LOCAL_SIMULATED_MOCK`) are permitted.
- `WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED` defaults to `false` (HTTP `403`). Keep personal or business numbers off unofficial QR scrapers due to Meta ban risk; use the Meta Cloud API sandbox via `cloudflared tunnel --url http://127.0.0.1:8000` or offline `.txt`/`.zip` exports.
- Stay strictly local (`127.0.0.1`); do not push to remote Git hosts or modify `VyaparFlow_Plan`.

## Pending manual & external handoff items

1. **R5 Regional Speech Evaluation**: Supply authorized fictional WAVs (`hi.wav`, `hinglish.wav`, `kn.wav`, `ta.wav`, `te.wav`) in `.cache/multilingual/` and run `.venv\Scripts\python.exe scripts\speech_evaluation.py .cache\multilingual --live`. Do not alter preserved `"Do Yatine"` / `"Duolingo"` historical evidence.
2. **Physical Microphone & Native-Speaker Trial**: Test desktop Chrome/Edge and Android USB-forwarded Chrome (`adb reverse tcp:5173 tcp:5173`) per [MANUAL_VERIFICATION.md](MANUAL_VERIFICATION.md).
3. **Live Meta Cloud API Phone Probe**: Configure `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, and `WHATSAPP_ACCESS_TOKEN` in `.env`, expose loopback via `cloudflared tunnel --url http://127.0.0.1:8000`, and verify live text + `.ogg` voice note arrival in Inbox.
4. **Live Razorpay Test Dashboard Probe**: Supply `rzp_test_` keys and a distinct `RAZORPAY_WEBHOOK_SECRET` in `.env` to verify hosted Checkout script (`checkout.razorpay.com/v1/checkout.js`) and signed webhooks end-to-end.
