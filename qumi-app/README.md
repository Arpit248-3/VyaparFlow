# Qumi

A local order desk for one shop. Paste an informal request, check the proposed dishes and date, then confirm the booking. Use **Orders** to prepare, fulfil or cancel. Copy a reply back to the customer’s existing chat. WhatsApp intake and sending are manual.

## Qumi development credit

[Himanshu Mankotia](https://github.com/HimanshuMankotia) built the Qumi bakery order desk and backend, including stock reservations, production scheduling, payment and refund records, supplier deliveries, owner-reviewed order changes, and the HTTP JSON handoff for the extraction service. Order changes preserve agreed terms for booked units and apply current menu terms to added units.

- [Order desk, scheduling, and stock reservations](https://github.com/Arpit248-3/VyaparFlow/commit/a54640f)
- [Booking model and database schema](https://github.com/Arpit248-3/VyaparFlow/commit/a5d2ec9)
- [Ollama removal and scheduling tests](https://github.com/Arpit248-3/VyaparFlow/commit/a447a76)
- [Payments, refunds, deliveries, and finishing slots](https://github.com/Arpit248-3/VyaparFlow/commit/dca1049)
- [Reviewed order changes and booked terms](https://github.com/Arpit248-3/VyaparFlow/commit/b679ce7)
- [JSON contract, examples, and inbox tests](https://github.com/Arpit248-3/VyaparFlow/commit/e2e76dc)

## Run on Windows

Open [start.cmd](start.cmd) and visit [the order desk](http://127.0.0.1:8765). The launcher uses uv and Python 3.12 or 3.13. It loads its own locked environment. The app binds to this computer on port 8765. Use `QUMI_PORT` to choose another port. It assumes one trusted local owner and one database per business.

The initial catalogue, stock levels and recipes are examples. To set up your shop, change **Whisk & Bloom** in the top right, enter physical counts through **Inventory → Adjust** and review **Recipes**. Stock adjustments use the difference from the displayed physical count. Set the default daily workload in shop settings and pick a date to override that day's limit. Set zero for a closed day.

**Read message** matches catalogue items, quantities and pickup dates in pasted text. Check the editable draft before booking. You can also enter dishes directly. Qumi stores confirmed orders and their notes, identity and retry metadata.

## Owner review and order changes

Open **Messages for review → Refresh** to review a WhatsApp or voice suggestion. Select the action and customer order, correct the draft, review availability and press **Done**. For manual changes, enter the phone and choose **Find orders by phone**. The original sender identity comes from the channel. An order stays editable until the first production task is recorded complete.

A quantity increase books the extra units at today's menu price, recipe and workload. Existing units keep their agreed terms. Reductions remove the newest units first. The desk shows each batch during review and recomputes the amount to collect or refund.

[Extraction prompt and JSON](docs/ai-handoff.md) · [Owner API and errors](docs/owner-api.md)

## How a booking works

1. The owner enters Mira’s number. The server normalizes it to E.164, assuming India for local numbers. It uses a shop-secret HMAC-SHA256 of the normalized number as `customers.id`. The same number with different spacing identifies Mira. A second Mira with another number receives another ID. A shared phone identifies one customer. Names remain display values. The desk displays a short reference and uses the complete ID internally.
2. Mira asks for a chocolate truffle cake tomorrow. The owner checks the draft. The example recipe costs ₹850 and 6 time units, and requires 250 g flour, 40 g cocoa, 2 eggs, 5 g baking powder, 120 mL milk and 150 g sugar.
3. For each ingredient, the server sums the recipe amount times the line quantity across all dishes. By default, available stock equals physical stock minus every active hold. Given 30 g of free cocoa, this order needs a 10 g restock. The desk blocks confirmation until enough stock is available.
4. Qumi assigns work by production date. By default each day has 24 units and each Monday–Sunday week has 120. The owner can override either limit in **Production capacity**. In **Recipes**, set booking notice, the advance prep window, minimum days between prep and finish, prep units, and each ingredient's stage. The order review shows the resulting work dates and suggests other eligible pickup dates if capacity prevents the selected date.
5. The owner confirms. The server takes a write lock, repeats the checks against current data and stores the customer, order, line snapshots and ingredient holds in one transaction. A price or recipe change invalidates the earlier quote. SQLite uses `BEGIN IMMEDIATE`. PostgreSQL locks the single shop row. This prevents two checkouts taking the last ingredient or time unit.
6. In **Orders**, record completion for the earliest outstanding production date once it is due. Qumi deducts that date’s ingredients once and only marks the order prepared after all work is complete. Cancellation before production releases capacity and holds. Completed work still counts against the production date and week.
7. For replay protection, the browser keeps a request UUID through preview and confirmation. Supply the original message ID where available. Matching retries return the saved order. Conflicting reuse returns HTTP 409. A new request for the same customer, pickup date and sorted dish quantities triggers a separate-order confirmation, even if the kitchen notes differ. The server checks the latest matching order ID when the owner confirms. Two real orders have distinct keys and source IDs. A cancelled order does not block a fresh request.

## Measurement and stock horizon

| Owner enters | Base unit in inventory, recipes and reservations | Example |
| --- | --- | --- |
| Grams | Integer milligrams (`mg`) | 4.5 g = 4500 mg |
| Millilitres | Integer microlitres (`ul`) | 120 mL = 120000 µL |
| Pieces | Integer pieces (`piece`) | 2 eggs = 2 pieces |

Use one unit per ingredient. Weigh a typical spoonful of each powder for your recipe. Different ingredients have different densities. Enter the measured grams for that ingredient. Whole-piece ingredients must be countable. For partial eggs, track a weighed egg mixture in grams. Money is integer paise.

The rolling window includes today and the next seven calendar dates in Asia/Kolkata. Tomorrow and the seventh day compete for the same stock. The stock table shows quantities held on each production date and overdue holds. Qumi projects ingredient balances through the booking window, subtracting existing dated holds and the proposed demand. Holds persist until their work is completed or the order is cancelled. Physical stock increases only on receipt. Future supply is excluded by default.

## Deliveries and finishing slots

Schedule each supplier shipment in **Inventory → Schedule delivery**. Enter the amounts expected for each ingredient. Record actual amounts once in **Receive stock**, including zero for missing items. Do not also post the delivery as a manual adjustment. A short shipment keeps the original holds and raises a dated shortage on the desk. Replenish or resolve the affected orders.

With **Count scheduled deliveries** enabled in Shop settings, bookings may rely on a scheduled shipment from its expected date. At each production date, add that day's incoming stock, then subtract unfinished work and the draft's dated materials. The starting balance deducts overdue holds. A missed delivery stops contributing after its expected date. Even on the expected date, physical ingredients must be received before recording consumption. Removing supply, reducing physical stock or turning off forecasts cannot strand confirmed work. Receiving actual amounts always replaces the forecast, even for a short shipment.

Use **Finishing slots** on a selected date for non-overlapping whole-hour windows in India time. Each order's finishing work fits in one chosen window or the earliest available window. Prep stays on the existing daily and weekly schedule. All work still counts toward both limits. Re-enter the same hours to edit a window. Zero closes that window. Previously booked work keeps its original dates and any assigned slot.

## Recording payments and refunds

**Orders** records money already exchanged. Qumi never transfers funds. Record a refund before any production work is marked complete. Cancelling an order releases its holds and leaves payment records intact. Record any actual refund separately. The order shows captured, pending and refunded amounts. The outstanding net balance is the order total less captures plus processed refunds, or zero for cancellations. The payment cap includes gross captures and pending payments. For amended orders, processed refunds reduce this amount so a later increase can be collected. The desk shows a separate refund due when the customer has overpaid.

- `POST /api/orders/{order_id}/payments` accepts a unique `request_key`, positive integer `amount_paise`, optional `provider`, `provider_txn_ref` and `status`. Manual entries default to captured and other providers default to pending.
- `POST /api/payments/{payment_id}/refunds` accepts a fresh key, amount, `reason`, optional `provider_refund_ref` and `status`. Manual refunds default to processed. Provider refunds default to pending. Retry the same operation with its original key.
- `POST /api/webhooks/payments/{provider}` accepts a Qumi event envelope. A provider adapter must sign the exact body with HMAC-SHA256, using `QUMI_WEBHOOK_SECRET` and sending lowercase hex in `X-Qumi-Signature`. Set a dedicated secret for integration. Local tests can fall back to the shop key. Never share the shop identity key. Only expose the webhook route through a trusted HTTPS adapter. The order desk remains local.

Example event body

```json
{"provider_event_id":"evt_47","account_id":"default","event_type":"payment.captured","request_key":"attempt-7","provider_txn_ref":"txn_81","amount_paise":85000}
```

Supported events are `payment.captured`, `payment.failed` and `refund.processed`. For refunds use the refund request key and `provider_refund_ref`. Existing provider references can identify records without a request key. Reference values must be globally unique within their respective tables. Repeated events are scoped by provider, account and event ID. Changed payloads conflict. A late failure cannot reverse a capture. Conflicting final states require reconciliation.

## Storage

The default SQLite database is `data/qumi.db`. The identity secret is `data/identity.key`. Keep a secure backup of both and restore the same key with this database. An optional `QUMI_KEY` of at least 32 random characters can supply the secret on the first run. A mismatched key stops startup. For PostgreSQL, set `QUMI_DATABASE_URL` to a dedicated database using a `postgresql+psycopg://` URL before starting. The app creates its own tables and seeds a new database. Choose one backend per shop. Switching the URL selects another database without migrating records.

| Table | Purpose |
| --- | --- |
| `shop` | Business name, default daily time units and an identity-key check |
| `customers` | Full phone-derived ID and initial display name |
| `ingredients` | Ingredient ID and name only |
| `inventory` | One physical count and base unit per ingredient |
| `dishes` | Name, unit price, time units and recipe version |
| `recipes` | Amount of each inventory ingredient per dish |
| `daily_capacity` | Date-specific overrides of the shop limit |
| `weekly_capacity` | Overrides for the Monday–Sunday workload limit |
| `prep_rules` | Booking notice, advance prep window, lag, prep workload and ingredient amounts assigned to prep |
| `production_work` | Exact production dates, workload, ingredient quantities and completion per order stage |
| `orders` | Customer, pickup date, status, revision, notes, retry keys and repeat linkage |
| `inbox_messages` | Pending suggestions, phone-derived customer ID, message digest and reviewed order link |
| `order_changes` | Previous order views, revisions and amendment retry keys |
| `order_lines` | Booked batches with quantity, unit price, recipe and time costs |
| `reservations` | Frozen order-wide ingredient totals. Incomplete production work carries the live holds |
| `stock_movements` | Manual adjustments, received quantities and ingredients consumed on preparation |
| `payments` | Attempts, integer amounts, request keys and provider references per order |
| `refunds` | Amounts and reasons linked to the original payment and order |
| `payment_events` | Signed callback payloads, digests, scoped event IDs and processing times |
| `stock_deliveries` | Expected supplier dates, lifecycle and receipt keys |
| `stock_delivery_lines` | Expected and actual base units per ingredient |
| `capacity_slots` | Optional finishing windows linked from production work |

Startup adds missing columns and tables. Existing work stays intact. Only orders without production work are backfilled on the pickup date. Existing recipes stay finish-only until the owner assigns prep work. Prep is scheduled per booked batch and finishing stays on the pickup date. The booking window and lag are measured in local calendar days. The weekly limit tracks the week in which the work is scheduled.

See [database definitions](qumi/db.py), [order checks](qumi/orders.py), [message processing](qumi/intake.py), [API](qumi/api.py) and [tests](tests/test_desk.py). Run `uv run --locked pytest -q` for isolated SQLite checks. Set `QUMI_TEST_POSTGRES_URL` to a disposable PostgreSQL database to run the same tests in a fresh schema per test. The test suite never uses the shop URL.
