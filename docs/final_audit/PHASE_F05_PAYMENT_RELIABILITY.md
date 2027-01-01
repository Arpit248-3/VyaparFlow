# Phase F5 — Payment Claims, Mock Checkout & Refund Reliability

**Status:** Verified Locally (`pytest` `test_finance.py`, `test_razorpay.py`, `test_master_scenarios.py`, `test_postgres.py`, Playwright `razorpay.spec.ts` & `acceptance.spec.ts`)

---

## Mode & Safety Guarantees

- **Strict Mock/Test Boundary**: `backend/config.py` and `backend/razorpay_service.py` hard-block any `RAZORPAY_KEY_ID` starting with `rzp_live_`. All transactions operate strictly in **`LOCAL_SIMULATED_MOCK`**, **`RAZORPAY_TEST_MODE`** (`rzp_test_` only when explicitly configured), or **`OWNER_MANUAL_RECEIPT`**. Real bank settlement is outside project scope.

---

## Payment Claim UX & Workflow Improvements (Defect C Resolution)

1. **Deterministic Extraction & Pre-selection (`backend/conversations.py`, `backend/review.py`)**:
   - Normalized Unicode/Latin currency extraction (`extract_claim_amount_paise`) converts expressions like `"500 rupees advance"`, `"₹1,200"`, `"আমি ৫০০ টাকা"` -> integer paise (`50000`, `120000`) while ignoring clock times (`5 baje`), cake weights (`1.5 kg`), and multi-amount ambiguity.
   - Single uniquely eligible unpaid active order in trusted scope is automatically linked as `target_id` and surfaced in `claim_candidates`.
2. **Inline Claim Entry Inside Review (`src/Review.tsx`)**:
   - Renders `Pending payment claim details` with prefilled editable rupee input (`500`) and order dropdown directly inside `Review payment claim`.
   - Submitting calls `POST /api/orders/{order_id}/claims` with `message_id: draft.id`, marking the draft proposal `approved` (`turn.intent = 'reported'`) and clearing it from Inbox awaiting review while keeping **`Payment.status = 'reported'`**.
   - `verified_paise` and `outstanding_paise` remain **unchanged** until the owner separately clicks `Verify receipt` -> `Confirm`.

---

## Verified Payment & Refund Scenarios

- Advance, full, multiple partial payments (`reported -> verified`), and automatic dynamic balance + `Payment reminder` recalculation after order modifications.
- Rejection of `<= 0` amounts (`422`), overpayments (`409`), duplicate case-insensitive payment references (`409`), claims against `cancelled` orders (`409`), and cross-verification manipulation of Razorpay records via manual endpoints (`409`).
- Checkout HMAC-SHA256 verification (`order_id|payment_id`), Raw-Body Webhook HMAC-SHA256 verification (`X-Razorpay-Signature`), tampered signature rejection (`400`/`401`/`403`) with zero balance mutation, dual-layer webhook idempotency (`x-razorpay-event-id` + `razorpay_payment_id`), forward-only payment state transitions (`created < authorized < captured < partially_refunded < refunded`), pending/failed UPI simulator flows leaving order unpaid, and concurrent verification race safety verified in PostgreSQL `18.3`.
- Full & partial refunds, duplicate refund rejection (`409`), over-refund blocking, cancellation refund obligation (`refund_due_paise`), and reconciliation in `GET /api/day` and `GET /api/week`.
