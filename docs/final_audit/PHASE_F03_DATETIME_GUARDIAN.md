# Phase F3 — Contextual IST Relative Dates, Ambiguity & Quality Guardian

**Status:** Verified Locally (`pytest` `test_pickup_resolution.py` + `test_master_scenarios.py` + Live AI + Chromium)

---

## Verified Time & Date Logic (`backend/pickup.py`, `backend/review.py`, `backend/guardian.py`)

- **Trusted Business Timezone**: `IST` via `ZoneInfo("Asia/Kolkata")` with explicit UTC+05:30 fallback (`timezone(timedelta(hours=5, minutes=30), name="IST")`) when OS `tzdata` is absent.
- **Relative Date & Period Coverage Tested**:
  - `aaj` / `today` / `आज` / `ಇಂದು` / `இன்று` / `ఈరోజు`
  - `kal` / `tomorrow` / `कल` / `ನಾಳೆ` / `நாளை` / `రేపు`
  - `parso` / `day after tomorrow` / `परसों`
  - `subah` / `morning` (`AM`), `dopahar` / `afternoon` (`PM`), `shaam` / `evening` (`PM`), `raat` / `night` (`PM`), `5 PM`, `17:00`, `5 baje`
  - Explicit ISO dates (`2027-01-05`), `DD Month YYYY`, and **yearless `DD[st|nd|rd|th] Month`** (e.g. `"2 January at 5 PM"`, resolving month/year boundary cleanly while preserving past-date detection when a date recently passed in the current year).
- **Historical Timestamp Preservation (`backend/whatsapp.py`)**:
  - `run_event_ai_extraction` parses `event.received_at_ist` and passes `reference_override` internally into `orders.message(...)`.
  - Proven in `test_group_j_whatsapp_historical_timestamp_preserved`: when server clock was pinned to `2030-06-15`, a chat message exported from `01/01/27, 10:15 am` asking for `"kal shaam 5 baje"` resolved accurately to **`2027-01-02T17:00`** instead of `2030-06-16`.
- **Distinction Between Confirmed Order Reference vs Genuine Time Modification**:
  - `"confirm kar dena mera kal 5 baje wala 1.5 kg ..."` referencing the saved `2027-01-02T17:00` order resolves cleanly as read-only confirmation `enquiry` without erasing saved pickup time or raising false `AMBIGUOUS_DATETIME`.
  - `"Move pickup to kal 5 baje"` (without `am`/`pm`/period on a genuine time-change request) continues to reject old slot reuse, trigger `AMBIGUOUS_DATETIME`, return `clarification_required = True`, and block approval (`HTTP 422`).
- **Lead-Time & Capacity Enforcement**:
  - Configured minimum notice (`minimum_pickup_notice_minutes`) checked in `resolve_pickup()` and revalidated inside `decide()` (`HTTP 422`).
  - Hourly pickup slot ceiling (`24` weighted units per hour; `cake = 6` units, cookie/cupcake/brownie `= 1` unit) checked in `preview()` (`PICKUP_CAPACITY_EXCEEDED`) and enforced atomically in `decide()` (`HTTP 409`).

---

## AI Quality Guardian Active Rules (`backend/guardian.py`)

| Guardian Code | Severity | Verified Trigger |
| :--- | :--- | :--- |
| `AMBIGUOUS_QUANTITY` | `block` | `"do ya teen"`, `"Do Yatine"`, `"2-3 cupcakes"`, missing count |
| `AMBIGUOUS_DATETIME` | `block` | `"kal evening"` (missing clock hour), `"kal 5 baje"` on order/change |
| `UNCATEGORIZED_ITEM` | `block` | Unmatched item or unknown SKU on `order` draft |
| `PRICE_AUTHORITATIVE_DB` | `warn` | Customer/AI price differs from authoritative DB total |
| `UNSUPPORTED_ALLERGEN_GUARANTEE` | `warn` | `"nut-free"`, `"gluten-free"`, `"allergy-free"`, `"vegan"`, `"sugar-free"` |
| `STOCK_SHORTAGE` | `block` | Ingredient requirement exceeds unreserved stock |
| `PICKUP_CAPACITY_EXCEEDED` | `block` | Hourly slot units exceed `PICKUP_LIMIT` (`24`) |
| `DUPLICATE_SUSPECTED` | `block` | Near-duplicate text within conversation without explicit `"ek aur"` |
| `AMBIGUOUS_TARGET_ORDER` | `block` | `change`/`unclear` without linked `target_id` |
| `MULTIPLE_MATCHING_ORDERS` | `warn` | Enquiry/claim when multiple candidate orders match |
| `MULTI_INTENT_DETECTED` | `warn` | Modification + advance payment claim detected in one message |
| `CONFIRMED_ORDER_NO_OP` | `warn` | Modification yields zero delta vs confirmed order |
| `POST_PREP_EDIT_BLOCKED` | `block` | Modification targeted at `preparing`/`ready` order |
