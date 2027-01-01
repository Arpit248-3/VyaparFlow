# Phase F12 — Golden Day Full Business Workflow Audit

**Status:** Passed (`FA-GOLDEN-DAY` Chromium E2E + `Live Gemini Browser Flow` + `test_group_hk_cancellations_kitchen_and_reporting`)  
**Isolation Guarantee:** Verified cleanly against fresh isolated workspaces without altering local manual workspace `6551e436-a76f-4620-829e-5b32b77d6493`.

---

## End-to-End Business Day Walkthrough Verified

1. **Workspace & Catalogue Readiness**
   - Clean workspace seeded with 21 bakery SKUs across weight variants (`0.5 kg`, `1 kg`, `1.5 kg`, packs), linked BOM recipes, initial raw ingredient balances, and `24` hourly capacity units.
2. **Primary Order Intake & Deterministic Stock Reservation**
   - Hinglish order for `1 kg eggless chocolate cake` (`₹800`) approved -> order moves to `confirmed` (`Revision 1`); ingredient reservations lock exact BOM quantities without deducting `on_hand`.
3. **Mid-Day Weight Upgrade & Delta BOM Reconciliation**
   - Follow-up `"1 kg ki jagah 1.5 kg eggless chocolate cake kar dena, baaki sab same."` preserves customer link, pickup date/time, and inscription (`Happy Birthday Riya`), updates total to **`₹1,200`** (`Revision 2`), and adjusts reserved cocoa (`60 g -> 90 g`) and flour (`300 g -> 450 g`) cleanly without creating a second order.
4. **Contextual Confirmation Enquiry (Read-Only)**
   - Confirmation queries (`Defect A` & `Defect B`) route as `Review confirmation enquiry`, link the saved `₹1,200` order cleanly, generate a promise-safe reply, and trigger **zero** order/stock/payment mutations.
5. **Advance Payment Claim & Two-Step Verification (`Defect C` -> `Verify`)**
   - Customer claim (`"500 rupees advance"`) pre-populates `500` against the matched order in `Review payment claim`; submitting creates a `reported` claim leaving outstanding balance **`₹1,200`** until explicit owner verification (`50000` paise verified -> **`₹700`** remaining balance + updated reminder copy).
6. **Balance Settlement via Mock Checkout**
   - Remaining `₹700` collected through the local Razorpay simulator (`LOCAL_SIMULATED_MOCK`, Checkout HMAC-SHA256 verified) -> total verified receipts = **`₹1,200`**, outstanding balance = **`₹0`**.
7. **Kitchen Preparation & Secondary Cancellation / Refund Flow**
   - Kitchen stage transitions (`confirmed -> preparing`) convert reserved ingredients into consumed stock and protect against unsafe post-prep silent edits.
   - Pre-prep cancellation on secondary orders releases reservations & pickup slot units and accurately computes `refund_due_paise` when verified receipts exist.
8. **Reports Reconciliation & Browser Reload Persistence**
   - `Today` reconciliation, `7-day` weekly rollup charts, Customers spend/balance ledger, and Payments split (`LOCAL_SIMULATED_MOCK` vs `OWNER_MANUAL_RECEIPT`) match SQLite tables 1:1 across full page reload.
