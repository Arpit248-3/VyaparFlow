# R1 · Business workflow recovery

The first full backend run returned 114 passes, one failure and 31 opt-in skips. A 1.5 kg correction to a pending 1 kg cake returned HTTP 500. The review function indexed the confirmed-order list even when the only target was a pending proposal. It now uses that pending snapshot, retains its notes and pickup, supersedes the original proposal and requires explicit approval of the replacement.

The confirmed-order path previously ignored pending drafts in the same thread. A correction with both possible targets now requires clarification. The API tests cover this case, two pending drafts, a single draft, a concurrent approval while the model is running and a replay of the original approval. The single-draft correction books one ₹1,200 order only after owner approval. [Conversation tests](../../tests/backend/test_conversations.py)

Inventory and financial checks cover recipe quantities, exact stock, shortage, release, consumption, cancellation, reports, partial receipts, duplicate claims, refunds and the seeded business day. [Stock](../../tests/backend/test_inventory.py) · [Payments and reports](../../tests/backend/test_finance.py) · [Workflow safety](../../tests/backend/test_workflow_safety.py)

The disposable PostgreSQL 18.3 run passed seven tests including competing reservations, concurrent approvals, rollback, claims and racing cancellation. Production smoke and a database restart preserved the committed order, payment and reservations. The same checks passed after the language migration. [PostgreSQL checks](../../tests/backend/test_postgres.py)
