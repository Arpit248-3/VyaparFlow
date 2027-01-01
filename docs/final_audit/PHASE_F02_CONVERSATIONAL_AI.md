# Phase F2 — Conversational Intelligence & Context-Aware Routing

**Status:** Verified Locally (`pytest` + `LIVE_AI_EVALUATION_RESULTS.json` + Live Chromium `LIVE_BROWSER_EVIDENCE.json`)

---

## Implemented Architectural Hardening

1. **Intent Taxonomy & Confirmation Protection (`backend/conversations.py`, `backend/review.py`)**:
   - Explicitly separates **new order**, **additional separate order** (`"ek aur same cake"` via `is_separate_order_request`), **order modification** (`change`), **no-op modification** (`no_op` flag + warning without duplicate revisions), **read-only confirmation/status/price/availability enquiries** (`enquiry`), **payment claims** (`claim`), **cancellations** (`cancel`), and **multi-intent** combinations (`MULTI_INTENT_DETECTED` warning alongside `claim_amount_paise`).
   - Added deterministic Hinglish/Hindi confirmation detection (`is_confirmation_enquiry`, `_NO_CHANGE_EXPLICIT`, `_CONFIRMATION_QUERY`) paired with baseline comparison so messages like `"Didi confirm kar dena mera kal 5 baje wala 1.5 kg eggless chocolate cake, Happy Birthday Riya."` (Defect A) and `"Didi mera existing ... confirmed hai na? Koi change nahi karna hai"` (Defect B) never degrade into destructive `Review change` flows or wipe confirmed pickup timestamps.

2. **Context-Aware Customer & Order Matching (`backend/review.py:find_context_orders`, `backend/whatsapp.py`)**:
   - Priority 1: Trusted `turn.thread_id` active non-cancelled orders.
   - Priority 2: Verified `Customer` association (`linked_customer_id` via normalized phone `91XXXXXXXXXX` or Meta BSUID / external ID).
   - Priority 3: Workspace customer lookup ONLY when **corroborated by source details** (`order_corroborated_by_source`: order ID prefix, SKU/cake weight, inscription note, pickup date/hour). Display-name-only matches without thread/ID corroboration NEVER auto-bind `target_id`; instead they surface `claim_candidates` and ask a focused owner clarification (`MULTIPLE_MATCHING_ORDERS`).
   - Eliminated cross-customer thread collisions in `backend/whatsapp.py:match_or_create_customer` when distinct WhatsApp phone/external IDs share a display name (verified in `test_group_j_security_and_whatsapp_isolation`).

3. **Baseline Preservation Across Follow-Up Edits (`backend/review.py` & `backend/conversations.py`)**:
   - Weight-replacement upgrades such as `"1 kg ki jagah 1.5 kg eggless chocolate cake kar dena, baaki sab same."` strip the replaced-from weight (`"1 kg ki jagah"`) cleanly before weight consistency checks, while preserving customer association, `pickup`, `notes` (even when LLM repeats baseline notes without echoing verbatim quotes in follow-up text), other items, and confirmed payment history.

4. **Diagnostic Transparency (`backend/interpretation.py`, `backend/orders.py`, `src/Review.tsx`)**:
   - Captures sanitized `ai_diagnostic` (`status`, `provider`, `detail`) across `ok`, `no_api_key`, `provider_unavailable`, `provider_transient`, `schema_rejected`, and `empty_refusal` without exposing credentials or masking provider outages.

---

## Refreshed Live AI Evaluation Evidence (`docs/final_audit/LIVE_AI_EVALUATION_RESULTS.json`)

Evaluated cleanly via `gemini-3.5-flash-lite` (fallback configured: `openai/gpt-oss-20b`) against fixed IST clock `2027-01-01T16:15:00+05:30`:

| Case ID | Scenario Category | Expected Intent | Actual Intent | Mode | Outcome Summary |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `L01_order_creation` | Multi-item English + Hinglish | `order` | `order` | `ai` | Resolved `2027-01-02T18:00`, `total_paise = 32000` (`₹320`) |
| `L02_multilingual_hi` | Hindi Devanagari | `order` | `order` | `ai` | Resolved `2027-01-02T10:00`, `total_paise = 24000` (`₹240`) |
| `L03_datetime_hinglish` | Hinglish IST relative clock | `order` | `order` | `ai` | Resolved `"aaj evening 5 baje"` -> `2027-01-01T17:00`, `₹800` |
| `L04_modification` | Weight upgrade `"baaki sab same"` | `change` | `change` | `ai` | Preserved `2027-01-02T17:00` + inscription, `₹1,200` |
| `L05_confirmation_defect_a` | Defect A `"confirm kar dena ... wala"` | `enquiry` | `enquiry` | `ai` | Matched `target_id`, grounded reply, `approve -> 422` |
| `L06_payment_claim_defect_c` | Defect C `"500 rupees advance"` | `claim` | `claim` | `ai` | Extracted `50000` paise, matched order, `approve -> 422` |
| `L07_cancellation` | Cancellation request | `cancel` | `cancel` | `ai` | Routed to cancellation confirmation, `approve -> 422` |
| `L08_missing_info` | Incomplete quantity & time | `order` | `manual` | `manual` | Flagged `AMBIGUOUS_QUANTITY`, `AMBIGUOUS_DATETIME`, `UNCATEGORIZED_ITEM`, `approve -> 422` |
| `L09_inventory_conflict` | Exceeds available cupcake liners | `order` | `order` | `ai` | Flagged `STOCK_SHORTAGE`, `approve -> 409` |
