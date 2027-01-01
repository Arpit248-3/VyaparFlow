# Phase F8 — Customer Reply Quality & Promise Safety

**Status:** Verified Locally (`pytest` `test_assistant.py` & `test_master_scenarios.py` Group L + Live Chromium Copy Check)

---

## Implemented Safeguards (`backend/assistant.py`, `backend/review.py`, `src/Replies.tsx`)

- **Grounded Enquiry & Payment Claim Drafts**:
  - Matched confirmation/status enquiries compose replies strictly from saved database order & balance records (`quantity × product`, `pickup IST`, `notes`, `stage`, `Order total`, `Recorded receipts`, `Balance due`).
  - General price enquiries quote authoritative DB catalogue prices (`₹80` for Classic brownie) rather than guessing or promising availability.
  - Payment claim replies acknowledge note-taking without confirming receipt or payment settlement before owner verification.
- **Deterministic Promise Checker (`POST /api/replies/check`)**:
  - Independently validates every owner-edited reply before clipboard copy, blocking (`issues`) unsupported claims across 8 guardrails:
    1. `allergy` (e.g., `"nut-free"`, `"peanut-free"`, `"allergen-safe"`, zero cross-contact)
    2. `delivery` (e.g., `"doorstep delivery"`)
    3. `guarantee` (e.g., `"definitely ready"`, `"for sure"`, `"pakka"`)
    4. `discount` (e.g., `"10% discount"`, `"off on"`)
    5. `stock` (e.g., `"availability guaranteed"`, `"plenty of stock"`)
    6. `payment` (claiming payment verified/paid in full when ledger is unverified/unpaid)
    7. `refund` (claiming refund completed when `refunded == 0`)
    8. `confirmation` (claiming confirmed when no order exists or stage is `cancelled`)
- **UI Offer & Honesty**: Every reply stays owner-editable, never auto-sent to real customers, clearly labeled `Copy reply`, and provides one-click conditional fallback (`Use conditional reply`) when flagged. Verified live on Defect B Chromium run (`Copied. Send it in your chat when ready.`).
