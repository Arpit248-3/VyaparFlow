# Local security and integrity review · 1 January 2027 IST (`schema 0011`)

## Release Candidate Security Summary

Every security boundary was re-verified on `schema 0011` (`Phases F0–F14`) across FastAPI route tests, isolated PostgreSQL `18.3` transaction suites, release scans, and live dependency vulnerability audits (`npm audit`: `0` vulnerabilities; `api.osv.dev` query across `41` installed `.venv` Python packages: `40` runtime/dev clean with `0` advisories, while developer installer tool `pip 25.0.1` has `12` installer-tool advisories unrelated to application execution; `pip check`: `0` broken dependencies).

| Security Domain | Implemented Controls & Observed Verification |
|---|---|
| **Session & Workspace Isolation** | Random opaque session tokens stored strictly as SHA-256 digests (`owner_sessions`); `HttpOnly`, `SameSite=Strict`, `Secure` (production) cookies; `x-vyaparflow: 1` write header + cross-site `sec-fetch-site` rejection; workspace scoping derived server-side; cross-customer WhatsApp display-name thread collision eliminated (`test_group_j_security_and_whatsapp_isolation`, `test_orders.py`, `test_security_limits.py`). |
| **Safe Demo Reset & Public Caps** | `POST /api/demo/reset` requires explicit `"RESET_DEMO_WORKSPACE"` confirmation string and is disabled (`404`) when `APP_ENV=production`. Production DB counters (`request_budgets`) cap client traffic (`120/min`, `10` demo creations/hr), workspace provider units (`12/min`), and shared global units (`600/day`); verified via `test_security_limits.py` and PostgreSQL race `test_shared_public_budget_across_connections`. |
| **Approval Replay & Transaction Atomicity** | Proposal `approve`, payment `verify`, and order `stage` transitions use optimistic revision/version checks, SQLite/PostgreSQL workspace/row locks, idempotency replay keys (`actions`), and rollback guarantees (`test_orders.py`, `test_finance.py`, `test_postgres.py`). |
| **WhatsApp Webhook & Import Validation** | Official Meta Cloud API (`POST /api/integrations/whatsapp/meta/webhook`) validates `X-Hub-Signature-256` HMAC-SHA256 over raw bytes (`await request.body()`), fails closed with `HTTP 503` if `WHATSAPP_APP_SECRET` is unset, deduplicates on `wamid`, and routes exclusively via `WHATSAPP_DEFAULT_WORKSPACE_ID` or explicit `WorkspaceChannel` binding. Restricted webhook-only proxy (`.cache/wa_webhook_proxy.py`: `404` on non-webhook routes) & temporary `cloudflared` tunnel were verified earlier and are **shut down cleanly prior to final release freeze**. Offline `.txt`/`.zip` imports (`26 MiB` limit) enforce Zip-Slip rejection (`test_whatsapp.py`). Dev WAHA bridge remains `WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED=false`. |
| **Audio Upload Safeguards** | `/api/voice/transcribe` enforces strict base64 decoding, `1 MiB` decoded cap, PCM WAV/WebM/Ogg signature checks, and `15s` WAV duration validation; browser audio stays in request memory (`test_assistant.py`, `test_security_limits.py`). |
| **Razorpay Test-Only Hard Block** | `backend/config.py` explicitly rejects any `RAZORPAY_KEY_ID` starting with `rzp_live_`. Checkout verification (`HMAC-SHA256(key_secret, order_id\|payment_id)`), distinct webhook verification (`HMAC-SHA256(webhook_secret, raw_body)`), server-side integer paise calculation, forward-only status progression, and dual idempotency (`event_id` + `payment_id`) execute identically in `RAZORPAY_TEST_MODE` and `LOCAL_SIMULATED_MOCK` (`test_razorpay.py`, `test_postgres.py`). |
| **Secret & Hygiene Protection** | Secrets read exclusively from `.env` (`.env.example` contains empty placeholders only; zero `VITE_` server secrets). Vite `server.fs.deny` blocks local `.db`/`.sqlite`/audio reads. `scripts/release_audit.py` checked **`286` release files** and **`28` built assets** with `0` secret, profile-path, SQLite, or audio hits (`PHASE_F14_SECURITY.md`). |

## Required External / Public-Release Controls (Not Active on Loopback)

1. Trusted reverse proxy / WAF enforcing verified client IP identity and ingress rate limits before body parsing (Vercel Firewall / Edge).
2. Scheduled maintenance cleanup job for expired 7-day workspaces using a least-privilege database role.
3. Cloud provider spending caps and log retention agreements before real customer transcripts or `.ogg` audio leave localhost.
4. Authorized HTTPS origin + protected Vercel/Neon environment ([DEPLOYMENT.md](DEPLOYMENT.md)).
