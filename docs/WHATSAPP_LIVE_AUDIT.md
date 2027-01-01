# WhatsApp Cloud API & Offline Import Audit Log

This document distinguishes cleanly between **historical manual live-handset evidence**, **automated `SIMULATED INBOUND EVENT` webhook tests**, **offline archive imports**, and **release-freeze tunnel shutdown state**.

---

## 1. Historical Manual Live-Phone Evidence (`LIVE META EVENT`)

- **Preserved Workspace:** `6551e436-a76f-4620-829e-5b32b77d6493` (`Whisk & Bloom`, stored in local `vyaparflow.db`, completely untouched during `F0–F14` automated testing).
- **Verified Sequence Recorded Prior to Hardening:**
  1. Genuine inbound Meta Cloud API webhook message ingested cleanly into Inbox (`whatsapp_inbound_events = 1` in preserved DB).
  2. Owner reviewed Hinglish `1 kg Eggless chocolate cake` proposal (`₹800`), approved (`confirmed`), upgraded to `1.5 kg` (`₹1,200`, `90 g` cocoa, `450 g` flour), verified `₹500` advance payment claim -> `₹700` due -> collected `₹700` via Razorpay Local Simulator (`₹0` outstanding).
- **Meta App Boundary:** Meta app remained unpublished (`dev/sandbox`); genuine external handset events beyond sandbox test recipients require external Meta Business App Review / published configuration.

---

## 2. Post-Hardening Automated Verification (`SIMULATED INBOUND EVENT`)

Verified cleanly in `pytest` (`test_whatsapp.py`, `test_master_scenarios.py` Groups E/J) and Playwright Chromium (`whatsapp.spec.ts`):

- **Signature & Challenge Verification:** `GET /api/integrations/whatsapp/meta/webhook` constant-time verify token check; `POST` raw-body `HMAC-SHA256` verification via `X-Hub-Signature-256` rejecting unsigned (`401`) or tampered (`403`) payloads; fails closed (`503`) if `WHATSAPP_APP_SECRET` is unset.
- **Deduplication & Delivery Receipts:** Duplicate `wamid` retries return `200` idempotently without creating duplicate Inbox events or AI proposals; `statuses[]` delivery events log cleanly without spawning drafts.
- **Historical Timestamp & Tenant Isolation Fixes (Phase F6):**
  - `run_event_ai_extraction()` parses `event.received_at_ist` so imported `.txt`/`.zip` relative dates resolve against the customer's actual message timestamp instead of the later server processing clock (`test_group_j_whatsapp_historical_timestamp_preserved`).
  - `match_or_create_customer()` no longer merges distinct phone numbers (`9198...001` vs `9198...002`) or Meta BSUIDs sharing a display name (`"Riya"`), preventing cross-customer thread leaks (`test_group_j_security_and_whatsapp_isolation`).
- **Archive Safety & WAHA Bridge Status:** Zip-Slip traversal (`../`) and `> 26 MiB` imports rejected; unofficial WAHA bridge remains **`WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED=false`** (`HTTP 403`).

---

## 3. Release Freeze Tunnel Shutdown (`Section 23`)

Prior to permanent release freeze, the temporary `cloudflared` Quick Tunnel and local port `8001` webhook proxy are **explicitly terminated** so only loopback `127.0.0.1:8000` and `127.0.0.1:5173` remain active.
