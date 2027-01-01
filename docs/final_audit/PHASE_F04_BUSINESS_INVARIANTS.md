# Phase F4 — Deterministic Business Rules & State Invariants

**Status:** Verified Locally (`pytest` `test_inventory.py`, `test_finance.py`, `test_workflow_safety.py`, `test_master_scenarios.py`, `test_postgres.py`)

---

## Audited Domain Invariants

### Order Rules
- **Human-in-the-Loop Gate**: AI interpretation (`POST /api/messages`) creates `Proposal(status='draft')` only and NEVER inserts `Order`, mutates `Reservation`, or alters `Payment` balances.
- **Incomplete/Non-Order Guard**: `decide()` blocks `approve` with `HTTP 422` whenever `turn.duplicate`, `turn.question`, missing SKU/quantity/pickup, or `turn.intent not in ('order', 'change')`.
- **Authoritative Catalogue Pricing & Constraints**: Prices stored as exact integer paise (`price_paise > 0`), Pydantic `quantity` bounded `1..100` (`CheckConstraint`), multi-item basket pricing summed cleanly in minor units.
- **Idempotency & Stale Protection**: `Order.revision` and `Proposal.version` strictly enforce optimistic concurrency (`409` on stale mutation); duplicate approval with matching version replays stored `turn.receipt` without duplicate reservation.
- **No-Op Protection**: Identical modifications are flagged (`no_op = True`, `CONFIRMED_ORDER_NO_OP`) without inflating order revision or churning stock.

### Inventory & Recipe BOM Rules
- **Reservation Only After Approval**: Ingredient `reserved` increments ONLY inside `decide(..., 'approve')` using workspace row locks (`UPDATE ... WHERE reserved + delta <= on_hand` on SQLite / `FOR UPDATE` on PostgreSQL).
- **Order Upgrades & Rollback Safety**: Upgrading `1 kg` -> `1.5 kg` computes exact `delta` (`flour: +150g`, `cocoa: +30g`), rejecting insufficient stock atomically (`409`) without leaving partial reservations.
- **Stage Transition Consumption & Cancellation**:
  - `confirmed -> cancelled`: executes `settle(consume=False)`, releasing 100% of `reserved` stock cleanly.
  - `confirmed -> preparing`: executes `settle(consume=True)`, decrementing both `reserved` and `on_hand` and recording audit `Action(kind='prepare')`.
  - `preparing/ready -> cancelled`: requires explicit `acknowledge_consumption=True` (`409` otherwise) and NEVER restores consumed raw ingredients.

### Pickup Capacity & Customer Rules
- Weighted hourly capacity (`6` per cake, `1` per small item, cap `24` units/hour) enforced both during preview and inside `decide()`, releasing slots on cancellation and adjusting slots on time/qty modifications.
- Customer associations strict per `workspace_id`; cross-workspace IDs return `404`; customer preferences require explicit owner action (`POST /api/threads/{id}/preference`) and never mutate silently from unverified messages.
