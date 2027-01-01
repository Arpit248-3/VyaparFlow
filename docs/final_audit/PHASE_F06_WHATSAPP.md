# Phase F6 — WhatsApp Ingestion Reliability & Security Audit

**Status:** Verified Locally (`test_whatsapp.py` + `test_master_scenarios.py` + Playwright `whatsapp.spec.ts`); Live Phone Webhook Event Requires External Handset

---

## Security & Ingestion Guarantees (`backend/whatsapp.py`)

- **Callback & Signature Integrity**: `GET /api/integrations/whatsapp/meta/webhook` checks `hub.mode == "subscribe"` and constant-time verify token (`403` on mismatch). `POST` reads exact raw request bytes (`await request.body()`) BEFORE JSON parsing and verifies `X-Hub-Signature-256` with `hmac.compare_digest` (`401`/`403` rejection on missing/tampered HMAC).
- **Idempotency & Workspace Binding**: Strict uniqueness per `(workspace_id, provider, external_message_id)` (`wamid...`) ensures duplicate Meta retries never duplicate events or AI proposals. Resolves bound `meta_phone_number_id` -> `WHATSAPP_DEFAULT_WORKSPACE_ID` -> bound fallback cleanly.
- **Cross-Customer Isolation Fix (F6)**: `match_or_create_customer()` previously matched existing threads by `display_name` when creating a new customer record; hardened so distinct phones (`9198...001` vs `9198...002`) or BSUID/`external_id`s sharing `"Riya"` NEVER merge threads or leak prior orders (`test_group_j_security_and_whatsapp_isolation`).
- **Historical Timestamp Preservation (F6)**: `run_event_ai_extraction()` parses `event.received_at_ist` and injects `reference_override` internally so relative expressions in `.txt`/`.zip` exports resolve relative to the message's actual sent date rather than today's wall clock (`test_group_j_whatsapp_historical_timestamp_preserved`).
- **Enquiry & Claim Status Mapping (F6)**: Events cleanly linked to enquiries or claims transition to `proposal_ready` instead of false `clarification_needed`.
- **Upload & Parser Protections**: Android (`DD/MM/YY`) and iOS (`[DD/MM/YYYY]`) formats, Unicode directional marks, system notices, `.opus` audio attachments, Zip-Slip (`../`) traversal rejection (`400`/`422`), and `26 MiB` request ceiling (`413`).
- **Safe Operational Stance**: Unofficial WAHA bridge stays disabled by default (`WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED=false`, returning `HTTP 403`). Historical genuine handset event (`+91 79...` in local DB workspace `6551e436-a76f-4620-829e-5b32b77d6493`) remains preserved untouched; automated verification uses labeled `SIMULATED INBOUND EVENT` signed fixtures, and any temporary webhook tunnel is torn down at final release freeze (Section 23).
