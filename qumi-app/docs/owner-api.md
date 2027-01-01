# Owner HTTP API

The FastAPI desk runs on http://127.0.0.1:8765 by default. Owner operations assume a trusted local machine. The X-Qumi header with value 1 and same-origin browser check are browser safeguards. A production channel adapter must authenticate the sender and keep the desk private. See [the extraction prompt](ai-handoff.md).

## Operations

Every path below begins with /api. Use application/json and X-Qumi set to 1 for desk writes.

| REST method and path | Purpose |
|---|---|
| GET /catalog | Local date, dish IDs and names, finishing slots |
| POST /inbox | Queue a proposal once using trusted sender metadata |
| GET /inbox | Pending suggestions |
| POST /inbox/{inbox_id}/draft | Resolve the requested operations against the selected revision without writing |
| POST /inbox/{inbox_id}/dismiss | Close a pending suggestion |
| GET /desk | Orders, payment summaries, menu, stock, deliveries, dates and slots |
| POST /orders/lookup | Phone or inbox_id, optional order_id. Lists active orders for the sender. An explicit ID can retrieve a closed order |
| GET /orders/{order_id} | Current order, work, payment summary and previous revisions |
| POST /preview | Validate a complete new basket and issue a quote |
| POST /orders | Commit a reviewed basket with its quote |
| POST /orders/{order_id}/preview | Recalculate a complete replacement basket |
| PUT /orders/{order_id} | Apply the reviewed revision and quote atomically |
| POST /orders/{order_id}/stage | Prepare a dated stage, fulfil, or cancel |
| POST /orders/{order_id}/payments | Record a payment attempt |
| POST /payments/{payment_id}/refunds | Record a refund against a capture |
| GET /deliveries | Expected and actual shipments |
| POST /deliveries | Schedule supplier delivery |
| POST /deliveries/{delivery_id}/receive | Reconcile received quantities |
| POST /deliveries/{delivery_id}/cancel | Cancel a shipment after checking existing commitments |
| PUT /capacity-slots | Manage finishing windows |
| PUT /capacity/{day} | Daily override |
| PUT /weekly-capacity/{week} | Monday-based weekly quota |
| PUT /shop | Shop name, default daily limit and forecast option |
| POST /ingredients | Create an ingredient and its stock count |
| POST /inventory/adjust | Record a physical adjustment |
| POST /dishes | Create recipe and prep rules |
| PUT /dishes/{dish_id} | Version-checked menu update |
| POST /interpret | Existing text helper |
| POST /webhooks/payments/{provider} | Verify signature and reconcile provider events |

## Review and approval

1. Read the pending proposal. Supply its inbox_id to /orders/lookup, or use a verified phone for manual entry. The full HMAC of the normalized number matches the order. The short customer_ref is for display. Explicitly choose the correct order, especially with multiple matches.
2. Build a draft with POST /inbox/7/draft. Send {} for creation or {"order_id":42,"revision":1} for a change or cancellation. The response applies relative quantities once to the selected order. Edit the fields and send the complete desired basket to /orders/42/preview. Include all retained items. Unlike the incoming message, this is a full replacement. Use the current revision from lookup. A manual request can use phone and optional source_id in place of inbox_id. Use a fresh UUID for each action.
3. Inspect available, reason, other_dates, items, work, price_change_paise, collect_paise and refund_due_paise. After approval PUT the same basket to /orders/42 with the returned quote. If duplicate is present, review the matching order and supply repeat_of with its ID to acknowledge it. Reuse the same request_key on retry. For a new order omit revision and use /preview followed by /orders.
4. To cancel a matched message send action "cancel", inbox_id and the current revision to /orders/42/stage. Existing manual stage calls also accept revision to prevent stale changes. Cancel and change are available only for confirmed orders with zero completed production tasks. Prep rules schedule work. Completing the first task locks the order.
5. Record actual collections or refunds separately. The desk suggests amounts and provides a reply to copy. A cancellation leaves earlier captures available for refund. A pending payment or refund blocks amendments until resolved. Production waits for outstanding refunds. For amended orders, processed refunds reduce the payment amount counted toward the cap.

Example change preview body

```json
{
  "inbox_id": 7,
  "revision": 1,
  "request_key": "3affc3c5-3b71-40ae-80da-fb3f3213557c",
  "name": "Mira",
  "pickup_date": "2027-02-04",
  "slot_id": null,
  "items": [{"dish_id": 1, "quantity": 1}],
  "notes": "Happy birthday"
}
```

Use a pickup date within the current booking window. Retained units keep the accepted prices, recipes, workloads and prep intervals. Added units use the current offer, even for the same dish. The newest units are removed first. Each line's batches array lists the price and workload for each quantity. Use total_paise for the order and subtotal_paise for a saved line. The legacy line price and workload fields refer to the first batch. A pickup change rechecks current booking notice and the saved prep windows. Legacy orders with ambiguous ingredient splits require manual resolution.

## Errors and consistency

| Code | Meaning and handling |
|---|---|
| 200 | Read, saved action or matching replay. A preview can return available=false with a reason |
| 401 | Invalid payment webhook signature |
| 403 | Invalid desk origin or missing X-Qumi header |
| 404 | Unknown record or sender/order mismatch |
| 409 | Conflict, locked order, failed availability recheck, stale revision or quote, duplicate or changed replay. Read detail and review again |
| 422 | Correct the indicated input, phone, quantity or date |

The desk excludes only the order being replaced from existing stock, daily, weekly and slot commitments. Confirmation repeats the checks under BEGIN IMMEDIATE on SQLite or a shop-row lock on PostgreSQL. A single transaction records the prior view in order_changes, replaces lines, reservations and work, increments orders.revision and links the inbox_messages row. Exceptions roll back those writes. The original order ID and payment links survive. The database transaction covers local records. External transfers and messaging require separate provider confirmation.
