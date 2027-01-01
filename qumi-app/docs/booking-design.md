# Qumi booking and inventory baseline

This guide and ER diagram describe the schema before production scheduling. See the [current scheduling guide](../README.md) for weekly limits, prep rules and dated production work.

[Full ER diagram](qumi-erd.svg) · [Application setup](../README.md)

## How the stock check works

`ingredients` stores the ingredient ID and name. `inventory` stores one physical quantity and one base unit per ingredient. `recipes` joins dishes to inventory ingredients and says how many base units one dish takes. `reservations` records the combined requirements of each confirmed order. The recipe and inventory use the same unit for a given ingredient.

| Ingredient | Recipe for one truffle cake | Stored amount | Required for two cakes |
| --- | ---: | ---: | ---: |
| Flour | 250 g | 250,000 mg | 500 g |
| Cocoa powder | 40 g | 40,000 mg | 80 g |
| Eggs | 2 pieces | 2 pieces | 4 pieces |
| Baking powder | 5 g | 5,000 mg | 10 g |
| Milk | 120 mL | 120,000 µL | 240 mL |
| Sugar | 150 g | 150,000 mg | 300 g |

The UI converts decimal grams or millilitres into whole milligrams or microlitres. Pieces are whole numbers. For a recipe written in teaspoons, weigh one level spoonful of that specific powder and record its weight in grams, or use volume consistently for an ingredient measured by volume. Keep flour in grams and eggs in pieces so changing a recipe quantity does not redefine the measurement.

```text
required[ingredient] = sum(recipe amount per dish × order quantity)
free[ingredient]     = physical on hand − all active holds
shortage[ingredient] = max(0, required − free)
```

If physical cocoa is 100 g and other orders hold 60 g, then 40 g is free. The two-cake order requires 80 g, so Qumi blocks confirmation and shows a 40 g shortage. At 80 g free, it passes the cocoa check. Every ingredient must pass, and the selected date must also have enough time.

Confirmation rechecks availability under a database write lock and saves the ingredient holds with the order in one transaction. Preparation subtracts the stored hold from the physical count and records a stock movement. Once prepared, the hold stops counting as active. If the owner cancels before preparation, the hold and daily capacity are released. Changes to a recipe apply to later bookings. Already-confirmed orders use their saved requirements. [Order checks](../qumi/orders.py#L253) · [Schema](../qumi/db.py)

## Shared stock and daily work

The booking window includes today and the next seven dates in Asia/Kolkata. The warehouse is a single pool across every date. Tomorrow’s reservation can reduce what is free for a booking seven days out. Inventory shows reservations by pickup date and overdue holdings. The balance does not reset at midnight or at the start of a week.

Weekly deliveries increase physical stock when the owner records the actual received amount. Qumi can only promise stock it currently has. If future bookings should count a confirmed delivery that has yet to arrive, record expected delivery dates and quantities and calculate projected stock by date. At that point, check future commitments as well as the new order’s day so an earlier booking cannot consume stock already needed for a later one.

Capacity is a separate budget per pickup date. Its default is 24 workload units and the owner can override any date in the window. A six-unit cake can fit with six units free. With three free, Qumi blocks the date and suggests other eligible dates if stock allows. A 24-unit budget is an allocation of kitchen effort. A shop that budgets six productive hours can define one unit as 15 minutes, which makes a six-unit cake 90 minutes of effort.

`orders.pickup_date` and `daily_capacity.pickup_date` are SQL DATE fields. The backend derives the current local date from the clock and adds calendar days. `orders.created_at` and `stock_movements.created_at` are event timestamps for when records were created. The current model does not schedule exact pickup hours or split preparation across multiple days. [Capacity and inventory calculations](../qumi/orders.py#L122)

## How duplicate requests are handled

| Situation | What Qumi does |
| --- | --- |
| Same checkout UUID or same source message ID with the same request | Returns the existing order, even after the booking window advances |
| Same key reused for changed request data | Rejects the conflict with HTTP 409 |
| Fresh request with the same customer, date and sorted list of dish IDs and quantities | Requires explicit confirmation of a separate order |
| Customer intentionally orders the same things again | Uses a fresh request key and source ID if supplied, and links the order to the matching one with `repeat_of` |
| Two confirmations compete for the same stock or time | Serializes the checks and commits only feasible bookings |

The customer ID comes from the normalized phone number using shop-keyed HMAC-SHA256. Names can repeat. The order fingerprint compares the customer, date and items. Kitchen notes are excluded from the fingerprint so an accidental duplicate with edited notes still gets flagged. The exact request digest includes notes, name and source ID to detect conflicting key reuse. [Checkout and duplicate checks](../qumi/orders.py#L253)

## Tables for a later phase

| Feature | Table or schema change | When it becomes necessary |
| --- | --- | --- |
| Payments | `payments` with order ID, amount in paise, currency, status, provider or source, transaction reference and event times | To record collections, including partial or multiple payments per order |
| Payment retries | Unique submission key and unique provider transaction reference scoped by provider account on `payments` | To replay a payment request safely and prevent counting a provider transaction twice. A transaction ID may only become available after initiation. |
| Refunds | `refunds` linked to `payments`, with its own amount, status and unique refund reference | To record partial or multiple refunds independently |
| Provider callbacks | `payment_events` with a unique provider event ID | If webhooks are added and the provider can resend the same event or send several events for one transaction |
| Expected deliveries | `stock_deliveries` and `stock_delivery_lines` with expected dates, ingredient quantities and receipt status | If the shop promises orders against incoming stock. Actual receipt can use the existing `stock_movements` ledger. |
| Per-hour pickups or preparation spread across dates | `capacity_slots` or `production_allocations` | If the shop needs finer scheduling than one workload budget per pickup date |

The current flow already has the tables it needs for manual weekly restocking, ingredient counts and holds, daily capacity and order idempotency. Keep payment references separate from order request keys. An order can have several payments, while a payment transaction should be recorded once.

## Intake handoff for the AI teammate

The assistant should suggest catalogue dish IDs, whole-number quantities and a pickup date from the customer’s message. If details are missing or the customer is changing or cancelling an order, surface that to the owner. The owner reviews the draft and provides the phone number and original message ID when available. The existing backend owns inventory, capacity, pricing and duplicate decisions.

## Verification

The eight existing automated tests passed on separate SQLite databases. They cover phone identity, duplicate confirmation, order retries, competing orders, capacity limits, stock shortages, recipe snapshots, cancellation and stock consumption. A separate scenario confirmed that day +7 is accepted, day +8 is rejected, overdue holds survive rollover, a manual restock increases free stock, and replays do not consume ingredients again. The diagrams reflect the existing 11 tables, 49 columns and 11 foreign keys. Payments and expected deliveries are designs for later work.
