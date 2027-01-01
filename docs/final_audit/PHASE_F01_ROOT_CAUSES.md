# Phase F1 — Root Cause Investigation (`Defects A–E` + Systemic Findings)

**Audit Date:** 2027-01-01 (IST reference `2027-01-01T16:15+05:30`)  
**Workspace Protected:** Local workspace `6551e436-a76f-4620-829e-5b32b77d6493` untouched; all reproductions ran against an isolated temporary SQLite database and captured verbatim in `.cache/f1-repro.json`.

---

## Executive Summary

Controlled reproduction and raw LLM output inspection revealed a crucial distinction:

1. **AI classification was NOT failing due to provider outage on Defects A–C.** When called directly with thread context (`backend/conversations.py:interpret_turn`), Gemini (`gemini-2.5-flash`) accurately classified Defect A (`enquiry`), Defect B (`enquiry`), and Defect C (`claim`).
2. **Backend post-processing (`backend/review.py`, `backend/orders.py`) and generic frontend presentation (`src/Review.tsx`) discarded valid AI outputs and saved order context**, causing `Manual entry`, wrong headings (`Review order`), cleared pickup times, `AMBIGUOUS_DATETIME`, and generic `"Would you like to place an order?"` questions.
3. **Single-message Intake without `thread_id` (`Defect D` / `DEFECT_D_NO_THREAD`) routed to the legacy 2-intent schema `Extraction(Literal["order", "unclear"])` in `backend/interpretation.py`**, discarding payment claims, confirmation enquiries, cancellations, and customer order lookup altogether.
4. **WhatsApp event extraction (`backend/whatsapp.py:324`) omitted `event.received_at_ist`**, causing historical or delayed imports to resolve `"aaj"` / `"kal"` relative to server processing clock instead of message timestamp.

---

## Defect-by-Defect Root Cause Register

### Defect A — Confirmation Enquiry Mishandled (`review change` / cleared pickup / generic order prompt)

- **Exact Input:** `"Didi confirm kar dena mera kal 5 baje wala 1.5 kg eggless chocolate cake, Happy Birthday Riya."` (existing active order in thread: `Eggless chocolate cake · 1.5 kg`, pickup `2027-01-02T17:00`, notes `"Happy Birthday Riya"`, `₹1,200`, `confirmed`).
- **Expected Output:**
  - Recognized as a read-only existing-order confirmation enquiry (`enquiry`).
  - Matched to the existing saved order (`target_id = 20a88e5a-...`) without modifying order fields, clearing `2027-01-02T17:00`, modifying stock, or mutating payment balances.
  - Contextual `reply_draft` confirming the saved `1.5 kg Eggless chocolate cake` for `2027-01-02 17:00 IST`.
  - If customer phrasing has ambiguity only in the reference (`"kal 5 baje wala"`) while uniquely matching the already-confirmed `17:00` order, resolve from saved context instead of clearing `pickup` or firing `AMBIGUOUS_DATETIME`.
- **Actual Reproduced Output (`.cache/f1-repro.json`):**
  - Raw `interpret_turn()` returned `{"intent": "enquiry", "lines": [], "pickup": null, ...}`.
  - Backend preview returned: `intent="enquiry"`, `mode="manual"`, `target_id=null`, `pickup=null`, `question="Would you like to place an order? Please confirm the item, quantity and pickup time."`, `reply_draft=null`.
  - **Alternate code path observed in manual history (`AMBIGUOUS_DATETIME` + cleared pickup):** When LLM or owner classifies `"confirm kar dena ... kal 5 baje wala"` as `change`, `backend/review.py:181-190` runs `resolve_pickup(source, reference)`. Because `"kal 5 baje"` lacks AM/PM, `resolved = Pickup(status="ambiguous", value=None, specified=True)`. Then line 187 (`elif baseline and not resolved.specified and not result.pickup:`) evaluates `False` because `resolved.specified == True`, falling into `else: evidence.pop("pickup", None)` and **wiping `baseline.pickup`** (`2027-01-02T17:00` → `None`), which triggers `guardian.py` `AMBIGUOUS_DATETIME` and shows `Review change` with blank pickup!
- **Root Causes:**
  1. `backend/review.py:91-98` returns `{}` immediately for `enquiry`, dropping `mode="ai"`, ignoring `active` saved orders, and emitting a hardcoded `"Would you like to place an order?"` prompt.
  2. `backend/review.py:187-190` clears `baseline.pickup` whenever `resolved.specified` is `True` even if the text is only referencing the existing confirmed order's slot (`"...wala"` / matching active order) rather than requesting a time change.
  3. `backend/conversations.py:37-56` prompt does not explicitly instruct that confirming an already-booked order (`"confirm kar dena mera ... wala cake"`) without new changes is a read-only `enquiry`, not a `change`.
- **Affected Components:** `backend/conversations.py`, `backend/review.py`, `backend/orders.py`, `backend/guardian.py`, `src/Review.tsx`.
- **Severity:** **High** (confuses owner into thinking an already-confirmed order needs re-entry or has lost its pickup slot).
- **Business Impact:** Owner must manually look up the customer order and retype confirmation details; risk of accidental duplicate booking or pickup time erasure.
- **Proposed Fix:** Add read-only confirmation/status enquiry matching against active workspace/customer orders, preserve `mode="ai"`, ground `reply_draft` in the matched saved order (or ask targeted clarification when multiple active orders match / state clearly when none exists), detect confirmation references vs genuine time modification requests so saved pickup slots are never wiped on read-only checks.
- **Regression Test:** New parameterized backend + Playwright browser acceptance cases checking exact input, preserved DB pickup `2027-01-02T17:00`, zero order revision bump, zero stock/payment change, and grounded reply text.

---

### Defect B — Explicit No-Change Confirmation Request Misclassified & Prompted as New Order

- **Exact Input:** `"Didi mera existing 1.5 kg eggless chocolate cake order 2 January ko evening 5 PM ke liye confirmed hai na? Koi change nahi karna hai, bas confirmation chahiye."`
- **Expected Output:**
  - Read-only existing-order confirmation enquiry (`enquiry`).
  - Saved order `20a88e5a-...` automatically linked (`target_id`) and displayed with saved product, `2027-01-02T17:00 IST`, inscription, payment status (`₹0 verified / ₹1,200 due`), and pre-drafted grounded customer confirmation reply.
  - Zero order revision, zero new booking, zero stock mutation, zero payment ledger mutation.
- **Actual Reproduced Output (`.cache/f1-repro.json`):**
  - Raw `interpret_turn()` returned `{"intent": "enquiry", "lines": [], "pickup": null, ...}`.
  - Backend preview returned: `mode="manual"`, `target_id=null`, `question="Would you like to place an order? Please confirm the item, quantity and pickup time."`, `reply_draft=null`.
  - UI `src/Review.tsx:64-72` rendered heading `Review order`, hint `Manual entry. Check the request and fill in the details.`, and prompt asking if the customer wants to place a new order.
- **Root Causes:**
  1. Same early exit in `backend/review.py:91-98` returning `{}` for `enquiry` without matching saved customer/thread orders or generating a read-only grounded reply.
  2. `src/Review.tsx:64` lacks an `enquiry` branch in heading rendering and has no read-only matched-order summary card for enquiries.
- **Affected Components:** `backend/review.py`, `backend/orders.py`, `backend/assistant.py`, `src/Review.tsx`.
- **Severity:** **High**.
- **Business Impact:** Direct contradiction of explicit `"Koi change nahi karna hai, bas confirmation chahiye"` creates confusion and forces manual lookup.
- **Proposed Fix:** Populate `target_id`, matched order summary, `mode="ai"`, zero `question` blocking when uniquely matched (or clear non-blocking read-only verification status), and contextual grounded `reply_draft`.
- **Regression Test:** Backend & browser Playwright test verifying heading `Review confirmation enquiry`, displayed saved order card, grounded confirmation reply, copyable reply check, and unchanged DB revision/stock/payments.

---

### Defect C — Payment Claim Amount Not Extracted & Eligible Order Not Suggested

- **Exact Input:** `"Didi maine 500 rupees advance pay kar diye hain, baaki pickup ke time dunga."`
- **Expected Output:**
  - `intent = "claim"`, `mode = "ai"` (when extracted cleanly by AI), explicit amount `₹500` (`50000` paise) extracted into proposal metadata (`claim_amount_paise`).
  - Uniquely matched active unpaid order (`20a88e5a-...`) preselected as `target_id` (or clarification requested if multiple eligible unpaid orders exist).
  - Pre-populated editable payment claim card directly inside the Review sheet allowing owner to enter/adjust simulated reference + submit a pending claim (`reported` status), strictly keeping `verified_paise` and `outstanding_paise` unchanged until separate owner verification.
- **Actual Reproduced Output (`.cache/f1-repro.json`):**
  - Raw `interpret_turn()` returned `{"intent": "claim", "lines": [], "pickup": null, ...}`.
  - Backend preview returned: `mode="manual"`, `target_id=null`, `total_paise=null`, `question="Which order is this payment for? Please share the payment reference."`, `reply_draft=null`.
  - No `claim_amount_paise` schema field or extractor existed; owner had to leave Review, expand `Mock payments` under Orders, select the source message manually, and manually type `500`.
- **Root Causes:**
  1. `backend/conversations.py:Conversation` model lacks monetary claim amount extraction; `backend/review.py:91-98` immediately returns `{}` for `claim` without extracting INR amounts or looking up eligible unpaid active orders for the customer/thread.
  2. `src/Review.tsx:73` only shows a static hint `"Record this claim in Mock payments..."` without an inline editable prefilled claim submission form.
- **Affected Components:** `backend/conversations.py`, `backend/review.py`, `backend/orders.py`, `src/Review.tsx`, `src/bakery.ts`.
- **Severity:** **High**.
- **Business Impact:** Unnecessary owner clicks and manual re-typing of spoken/messaged ₹ advance amounts.
- **Proposed Fix:** Deterministic INR amount extraction + schema field (`claim_amount_paise`) cross-checked against verbatim source spans (`₹500` / `500 rupees` / `500/-`), eligible-order matcher (unique vs ambiguous vs zero unpaid orders), inline editable claim card in `Review.tsx` linked to `POST /api/orders/{id}/claims`, preserving separate verification step.
- **Regression Test:** Backend & browser E2E test confirming `claim_amount_paise == 50000`, `target_id` pre-linked, claim recorded via Review UI as `reported` without reducing `outstanding_paise`, and subsequent owner verification reducing balance by ₹500.

---

### Defect D — Unexpected `Manual entry` Fallback on Meaningful Business Messages

- **Observed Symptoms:**
  1. Messages cleanly classified by Gemini (`enquiry`, `claim`, `cancel`) still showed `"Manual entry. Check the request and fill in the details."` (`mode = "manual"`).
  2. Messages sent through Intake without an existing `thread_id` / `language` (`DEFECT_D_NO_THREAD` in `.cache/f1-repro.json`) returned `intent="order"`, `mode="manual"`, `UNCATEGORIZED_ITEM` even for `"Didi maine 500 rupees advance pay kar diye hain..."`.
- **Root Causes Diagnosed Empirically (No Guessing):**
  1. **Conservative empty return in `backend/review.py:91-98`:** Returning `{}` skips setting `proposal.mode = "ai"` even though Gemini succeeded. `backend/orders.py:587` checks `if values or turn.question or turn.duplicate:` and only updates `Proposal.mode` if `mode` is in `values`.
  2. **Legacy 2-intent routing in `backend/orders.py:575-586`:** When `payload.thread_id`, `payload.import_key`, and `payload.language` are all omitted, `orders.message` bypasses `interpret_turn()` and customer context completely and calls `interpret()` (`Extraction(intent: Literal["order", "unclear"])`). When Gemini returns `"unclear"` with `sku=None`, `orders.py` still defaults `turn.intent = "order"`!
  3. **No fallback telemetry:** When a real provider quota (`429`), timeout (`Transient`), or schema refusal (`InvalidOutput`) occurs, no structured diagnostic reason is attached to the proposal preview (`ai_diagnostic`), making true provider failure indistinguishable from conservative rule routing.
- **Severity:** **High**.
- **Proposed Fix:**
  - Unify customer-context lookup across both thread-linked and single-message Intake (matching trusted verified customer/thread history safely—never solely by unverified display name when ambiguous), route through `interpret_turn()` consistently unless no context & explicit legacy needed, set `mode="ai"` whenever AI actually produced a valid structured classification, and record sanitized `ai_diagnostic` (`ok`, `provider_unavailable`, `provider_transient`, `schema_rejected`, `ambiguous_reference`, `manual_override`) without hiding failures or leaking secrets.

---

### Defect E — Misleading Generic Headings (`Review order`) Across Claims & Enquiries

- **Exact Code Defect (`src/Review.tsx:63-65`):**
  ```tsx
  <h2 id="proposal-heading" tabIndex={-1}>
    {draft.intent === 'cancel' ? t('Review cancellation request') : original ? t('Review change') : t('Review order')}
  </h2>
  ```
- **Actual Behaviour:** `claim`, `enquiry`, and `unclear` all display **`Review order`**!
- **Expected Behaviour:** Context-sensitive translated headings:
  - `claim` → **`Review payment claim`**
  - `enquiry` → **`Review confirmation enquiry`** (or **`Review customer enquiry`** for non-confirmation status/price enquiries)
  - `cancel` → **`Review cancellation request`**
  - `change` (matched `original`) → **`Review change`**
  - `unclear` → **`Review unclear message`**
  - `order` → **`Review order`**
- **Affected Components:** `src/Review.tsx`, `src/language.ts` (all 5 locales `en`, `hi`, `kn`, `ta`, `te`).

---

### Additional Systemic Defect Found During F1 Investigation

- **Defect F — Historical Message Timestamp Ignored in WhatsApp AI Extraction (`backend/whatsapp.py:324-337`):**
  - `run_event_ai_extraction` calls `orders.message(...)` without passing the inbound event's `received_at_ist` timestamp. Relative phrases like `"kal evening 5 baje"` on imported chats resolve against *today's wall clock* instead of the message's actual sent date!
  - Fix: Accept optional internal trusted `reference_time` / event timestamp parameter in event processing (while rejecting untrusted client-forged clocks on public APIs) so WhatsApp imports use `event.received_at_ist`.
- **Defect G — WhatsApp Auto-Status Marks Enquiries/Claims `clarification_needed` (`backend/whatsapp.py:338`):**
  - `not preview.get("total_paise")` forces valid `enquiry` / `claim` / `cancel` proposals to status `clarification_needed`. Should use explicit `proposal_ready` vs `clarification_needed` based on `clarification_required` / unresolved questions / claim validity.
- **Defect H — Multi-Intent Messages (`"Cake 1.5 kg kar dena aur maine 500 advance diya hai"`) Not Decomposed/Flagged (`Section 5`):**
  - Single-intent schema drops either the payment claim or the modification silently. Needs explicit multi-intent detection & owner review breakdown (e.g., detected secondary payment claim amount + order modification proposal, clearly flagged).

---

**Next:** Proceed cleanly to **Phase F2 & F3** implementation and write `PHASE_F02_CONVERSATIONAL_AI.md` + `PHASE_F03_DATETIME_GUARDIAN.md`.
