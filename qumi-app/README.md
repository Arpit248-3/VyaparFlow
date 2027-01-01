# Qumi

A local order desk for one shop. Paste an informal request, check the proposed dishes and date, then confirm the booking. Use **Orders** to prepare, fulfil or cancel. Copy a reply back to the customer’s existing chat. WhatsApp intake and sending are manual.

## Run on Windows

Open [start.cmd](start.cmd) and visit [the order desk](http://127.0.0.1:8765). The launcher uses uv and Python 3.12 or 3.13. It loads its own locked environment. The app binds to this computer on port 8765. Use `QUMI_PORT` to choose another port. It assumes one trusted local owner and one database per business.

The initial catalogue, stock levels and recipes are examples. To set up your shop, change **Whisk & Bloom** in the top right, enter physical counts through **Inventory → Adjust** and review **Recipes**. Stock adjustments use the difference from the displayed physical count. Set the default daily workload in shop settings and pick a date to override that day's limit. Set zero for a closed day.

**Try example** uses quick local matching. For AI extraction, check **Use local AI**, run Ollama with the local model `qwen3:14b` available and click **Read message**. `QUMI_MODEL` selects a different installed model. The model receives the menu, local date and message with phone-like sequences masked. It can suggest lines and a pickup date or ask a question. Always check the draft. When the service is offline the app falls back to simple text matching. You can also enter dishes directly. The pasted message is held in the form. Only the confirmed order, its notes and the identity and retry metadata are persisted.

## How a booking works

1. The owner enters Mira’s number. The server normalizes it to E.164, assuming India for local numbers. It uses a shop-secret HMAC-SHA256 of the normalized number as `customers.id`. The same number with different spacing identifies Mira. A second Mira with another number receives another ID. A shared phone identifies one customer. Names remain display values. The desk displays a short reference and uses the complete ID internally.
2. Mira asks for a chocolate truffle cake tomorrow. The owner checks the draft. The example recipe costs ₹850 and 6 time units, and requires 250 g flour, 40 g cocoa, 2 eggs, 5 g baking powder, 120 mL milk and 150 g sugar.
3. For each ingredient, the server sums the recipe amount times the line quantity across all dishes. Available stock equals physical stock minus every active hold. Given 30 g of free cocoa, this order needs a 10 g restock. The desk blocks confirmation until enough stock is available.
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

The rolling window includes today and the next seven calendar dates in Asia/Kolkata. Tomorrow and the seventh day compete for the same stock. The stock table shows quantities held on each production date and overdue holds. Qumi projects ingredient balances through the booking window, subtracting existing dated holds and the proposed demand. Holds persist until their work is completed or the order is cancelled. Restocks become available on receipt. No stock is assumed for a future delivery.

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
| `orders` | Customer, pickup date, status, notes, retry keys and repeat linkage |
| `order_lines` | Frozen dish names, prices, quantities and time costs |
| `reservations` | Frozen order-wide ingredient totals. Incomplete production work carries the live holds |
| `stock_movements` | Manual adjustments and ingredients consumed on preparation |

Existing orders are assigned to their original pickup date on the next startup. Existing recipes stay finish-only until the owner assigns prep work. Prep is scheduled as one batch per dish line and finishing stays on the pickup date. The booking window and lag are measured in local calendar days. The weekly limit tracks the week in which the work is scheduled.

See [database definitions](qumi/db.py), [order checks](qumi/orders.py), [message processing](qumi/intake.py), [API](qumi/api.py) and [tests](tests/test_desk.py). Run `uv run --locked pytest -q` for isolated SQLite checks.
