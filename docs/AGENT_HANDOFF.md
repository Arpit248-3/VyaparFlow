# Agent handoff

**Current checkpoint · local schema head `0013` (`18` app tables + `alembic_version`).** Revision `0013` enforces required public order and product numbers on SQLite. PostgreSQL already enforces both constraints at `0012`. The public demo and its dedicated Neon database are covered in the [evaluator audit](EVALUATOR_AUDIT.md).

## Local startup & tooling on Windows PowerShell

- Start backend + frontend together: `node scripts/start-local.mjs` (serves FastAPI on `http://127.0.0.1:8000` and Vite/React on `http://127.0.0.1:5173`), OR launch them in separate terminals via `.venv\Scripts\Activate.ps1` -> `uvicorn backend.main:app --host 127.0.0.1 --port 8000` and `npm run dev -- --host 127.0.0.1 --port 5173`.
- Because Windows Application Control may block `.venv\Scripts\*.exe` wrappers, invoke Python tools as module entrypoints: `.venv\Scripts\python.exe -m pytest`, `-m alembic`, `-m ruff`.
- For backend pytest runs, use the [isolated suite command](EVALUATOR_AUDIT.md#isolated-suite). An explicit test database prevents the local dotenv configuration from selecting Neon Preview.
- For isolated PostgreSQL 18.3 concurrency & deployment smoke verification: `.venv\Scripts\python.exe scripts/postgres_audit.py --deployment-smoke --psycopg`.

## Environment & security guardrails

- Read all secrets exclusively from `.env` (see `.env.example` for sanitized placeholders). Never commit `rzp_test_`, `rzp_live_`, `gsk_`, `AIza`, or `EAAG` tokens.
- **Hard local safety rule**: `backend/config.py` hard-rejects any `RAZORPAY_KEY_ID` starting with `rzp_live_`. Only `rzp_test_` keys or unset credentials (`LOCAL_SIMULATED_MOCK`) are permitted.
- `WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED` defaults to `false` (HTTP `403`). Keep personal or business numbers off unofficial QR scrapers due to Meta ban risk; offline `.txt`/`.zip` exports work locally without network tunneling.
- Stay strictly local (`127.0.0.1`); do not modify `VyaparFlow_Plan`.

## Pending manual & external handoff items

1. **R5 Regional Speech Evaluation**: Supply authorized fictional WAVs (`hi.wav`, `hinglish.wav`, `kn.wav`, `ta.wav`, `te.wav`) in `.cache/multilingual/` and run `.venv\Scripts\python.exe scripts\speech_evaluation.py .cache\multilingual --live`. Do not alter preserved `"Do Yatine"` / `"Duolingo"` historical evidence.
2. **Physical Microphone & Native-Speaker Trial**: Test desktop Chrome/Edge and Android USB-forwarded Chrome (`adb reverse tcp:5173 tcp:5173`) per [MANUAL_VERIFICATION.md](MANUAL_VERIFICATION.md).
3. **Meta Cloud API Webhook & Restricted Tunnel (Stopped at Release Freeze)**:
   - `cloudflared version 2026.12.2` is installed cleanly at `%LOCALAPPDATA%\Programs\cloudflared\cloudflared.exe` (SHA-256 `6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264`, `Valid` `Cloudflare, Inc.` signature).
   - **Per Section 23 permanent release freeze, the temporary `cloudflared` tunnel and `127.0.0.1:8001` proxy are STOPPED** so local execution stays strictly loopback (`127.0.0.1`). If re-enabling temporarily for live Meta sandbox webhook checks later, never point `cloudflared` at port `8000` or `5173`; launch `.\.venv\Scripts\python.exe .cache\wa_webhook_proxy.py 8001` first, run `cloudflared tunnel --url http://127.0.0.1:8001 --no-autoupdate`, and stop both immediately afterward. See [WHATSAPP_INTEGRATION.md](WHATSAPP_INTEGRATION.md) & [WHATSAPP_LIVE_AUDIT.md](WHATSAPP_LIVE_AUDIT.md).
4. **Live Razorpay Test Dashboard Probe**: Supply `rzp_test_` keys and a distinct `RAZORPAY_WEBHOOK_SECRET` in `.env` to verify hosted Checkout script (`checkout.razorpay.com/v1/checkout.js`) and signed webhooks end-to-end.
