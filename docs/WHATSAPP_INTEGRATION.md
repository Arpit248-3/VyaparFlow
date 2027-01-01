# WhatsApp Cloud API Integration & Restricted Webhook Tunnel Guide

**Current checkpoint · schema `0011` · Meta App remains unpublished (`dev/sandbox` only).**

## 1. Registered Webhook Endpoints & Workspace Routing

Defined on `whatsapp_webhook_router` in [`backend/whatsapp.py`](../backend/whatsapp.py):

- `GET /api/integrations/whatsapp/meta/webhook` — validates `hub.mode == "subscribe"` and constant-time match (`hmac.compare_digest`) of `hub.verify_token` against `WHATSAPP_VERIFY_TOKEN`; returns raw `hub.challenge` (`text/plain`) with HTTP `200`, or HTTP `403` on mismatch.
- `POST /api/integrations/whatsapp/meta/webhook` — reads exact raw bytes (`await request.body()`), requires `X-Hub-Signature-256` HMAC-SHA256 verified against `WHATSAPP_APP_SECRET` (fails closed with HTTP `503` if unset, `401` if missing header, `403` if tampered), deduplicates on `(workspace_id, provider, external_message_id)` (`wamid`) via database uniqueness, and queues inbound events (`text`, `button`, `interactive`, `audio` `.ogg` voice notes) for AI review and mandatory owner approval.

### Workspace Resolution Order (`resolve_webhook_workspace`)

1. Active `workspace_channels` row matching incoming `metadata.phone_number_id` (`webhook_active = True`).
2. Active `workspace_channels` row matching `session_name` (WAHA only when explicitly enabled).
3. Configured `WHATSAPP_DEFAULT_WORKSPACE_ID` in `.env` pointing to an existing `workspaces.id` (`6551e436-a76f-4620-829e-5b32b77d6493`, `'Whisk & Bloom'`, `Asia/Kolkata`, `INR`).
4. Fallback most recent active `workspace_channels` row (`webhook_active = True`), otherwise HTTP `404`.

> Clicking **Inbox → WhatsApp Connections & Import → Bind workspace** in any browser workspace overrides step 3 dynamically for `WHATSAPP_PHONE_NUMBER_ID`.

## 2. Cloudflared Installation Resolution on Windows

- **Observed Failure:** Standard `winget install Cloudflare.cloudflared`, `gh release download`, Python `httpx`, and default `curl.exe` hung or timed out during TLS handshake when DNS for `release-assets.githubusercontent.com` returned Fastly CDN IP `185.199.109.133` first (`TimeoutError` on both TLS 1.2 and TLS 1.3), whereas `github.com`, `api.github.com`, and the other three official CDN IPs (`185.199.108.133`, `185.199.110.133`, `185.199.111.133`) succeeded cleanly.
- **Resolution:** Downloaded Cloudflare's official standalone Windows AMD64 release `2026.12.2` directly from `https://github.com/cloudflare/cloudflared/releases/download/2026.12.2/cloudflared-windows-amd64.exe` over `185.199.110.133` with full TLS certificate verification enabled (`--resolve release-assets.githubusercontent.com:443:185.199.110.133`) into `%LOCALAPPDATA%\Programs\cloudflared\cloudflared.exe`.
- **Verification:** Confirmed exact byte size (`56,006,800`), official GitHub release SHA-256 checksum (`6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264`), Windows Authenticode signature (`Valid`, signed by `Cloudflare, Inc.`), and `cloudflared version 2026.12.2 (built 2026-12-17T05:15 UTC)`.

## 3. Webhook-Only Restricted Proxy (`.cache/wa_webhook_proxy.py`)

Rather than tunneling FastAPI port `8000` or Vite port `5173` directly, `cloudflared` targets a local loopback proxy on `127.0.0.1:8001` enforcing:

- Exact path allow-list: forwards **only** `/api/integrations/whatsapp/meta/webhook` (`GET`, `HEAD`, `POST`); rejects all other paths (`/`, `/api/ready`, `/api/health`, `/api/bakery`, `/api/orders`, `/api/customers`, `/api/payments/*`, `/api/docs`, `/api/integrations/whatsapp/status`, `/api/integrations/whatsapp/bridge/waha`) with `HTTP 404`.
- Method & framing guards: `HTTP 405` for `PUT`/`PATCH`/`DELETE`/`OPTIONS`; `HTTP 411` for `Transfer-Encoding` chunked smuggling or missing POST `Content-Length`; `HTTP 413` above `1 MiB` payload; `HTTP 414` above `2048`-byte query string.
- Abuse & slowloris controls: `10s` socket timeout, `15s` upstream timeout, sliding-window rate limits (`60 req/min` per client IP, `180 req/min` global -> `HTTP 429`), `daemon_threads = True`, `Connection: close`.

## 4. Public Verification & Tunnel Commands (Stopped at Permanent Release Freeze)

> **Release Freeze Security State:** Per Section 23 of the final release freeze, the temporary `cloudflared` tunnel and `127.0.0.1:8001` proxy are **shut down**, keeping VyaparFlow strictly on local loopback (`127.0.0.1`). Historical live handset and signed webhook evidence are documented in [WHATSAPP_LIVE_AUDIT.md](WHATSAPP_LIVE_AUDIT.md) & [PHASE_F06_WHATSAPP.md](final_audit/PHASE_F06_WHATSAPP.md).

- **Prior verified public test session Callback URL (now inactive/closed):** `https://innovative-plain-completing-general.trycloudflare.com/api/integrations/whatsapp/meta/webhook`
  - Public `GET` valid token -> `HTTP 200` (`exact_match=True`), wrong token -> `HTTP 403`, wrong `hub.mode` -> `HTTP 403`.
  - Public `POST` missing signature -> `HTTP 401`, tampered HMAC -> `HTTP 403`, valid signed status delivery (`statuses_logged=1`) -> `HTTP 200` (without altering business rows).
  - Public `POST >1 MiB` -> `HTTP 413`, `PUT` -> `HTTP 405`, unrelated routes (`/`, `/api/ready`, `/api/bakery`, `/api/docs`, `/api/payments/*`, `/api/customers`, `/api/integrations/whatsapp/*`) -> `HTTP 404`.
- **Status distinction:** Local signed webhook delivery (`SIMULATED INBOUND EVENT`), `.txt`/`.zip` offline import with `received_at_ist` preservation, cross-customer display-name thread isolation, and unit/Chromium simulations are **verified**. Historical manual phone event (`LIVE META EVENT`) in local workspace `6551e436-...` remains preserved untouched; any future live Meta handset testing requires restarting a temporary restricted tunnel explicitly and keeping `WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED=false`. Offline `.txt`/`.zip` chat export works locally without tunneling.

```powershell
# Start webhook-only proxy + temporary HTTPS tunnel (PowerShell)
.\.venv\Scripts\python.exe .cache\wa_webhook_proxy.py 8001
cloudflared tunnel --url http://127.0.0.1:8001 --no-autoupdate

# Stop tunnel and restricted proxy cleanly after testing
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force
Get-NetTCPConnection -LocalPort 8001 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
```
