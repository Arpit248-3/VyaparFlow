# Phase 2 · Conversation intelligence

**PASS · 31 December 2026**

Phase 1 passed its credentialed audit. Phase 2 adds isolated customer threads, multi-product drafts, versioned changes to confirmed orders, clarification, duplicate review, field evidence and independent live measurement. The owner must select a conversation explicitly. Existing orders remain readable after migration.

Mandatory exit checks cover T05–T11, review and approval boundaries, exact retries, distinct second orders, ambiguous targets, unchanged preferences, multilingual extraction, malformed responses, independent evaluation, browser usability and all prior regressions. A single order can change through a reviewed proposal. Inventory, cancellation execution and payment verification remain in their respective phases.

Plan an additive migration and isolated SQLite tests. Use the existing provider interface with a separate conversation schema and preserve the original single-item adapter for the Phase 1 contracts. Verify the complete workflow with live fictional inputs and record exact misses. No external deployment.

## Implementation and retest

Added backend/conversations.py and review.py, migration 0003_conversations.py, new conversation tests and the browser inbox test. Updated backend/models.py, main.py, orders.py, interpretation.py and src/App.tsx, Review.tsx, bakery.ts and style.css. No new dependencies. The [API](../API.md) and [database](../DATABASE.md) describe the new contract.

The inbox groups explicitly selected customers, retains the source and unresolved questions, and supports manual follow-ups. Exact import keys are unique per workspace. Similar text within the recent thread requires owner review. Separate orders require explicit confirmation. Multi-line changes retain the original order until approval, preserve unchanged fields, and reject stale versions. Ambiguous changes need a selected target. Unclear requests, enquiries, cancellations and claims cannot directly create orders. Source quotes must be present and support the product, quantity or pickup. Unsupported evidence requires clarification.

## Exit audit

- `.venv/Scripts/python.exe -m pytest -q -rs` returned 49 passed and 24 opt-in skips, with the existing Starlette deprecation warning. The 16 new conversation cases tested exact retries, altered keys, distinct orders, multiple targets, rejected evidence, date and time mismatch, partial removal, last-item protection, superseded approval and receipt replay. The original 33 backend checks passed.
- `npm.cmd run browser` passed 12/12, including a 390 px multi-item order and follow-up removal. The first run failed on a selector matching two elements. The narrowed inbox assertion passed on retest. `npm.cmd test` passed 3/3. `npm.cmd run lint`, `npm.cmd run build` and `.venv/Scripts/python.exe -m ruff check backend migrations tests/backend` passed.
- `.venv/Scripts/python.exe -m alembic upgrade head` ran on the local database. `alembic current` returned 0003 head and `alembic check` found no pending changes. A stale approval initially returned 422. Moving the version check before completeness validation returned the intended 409.
- The live checks below passed separately. Phase 1 regression returned 14/14 in 55.75 s. Phase 2 returned 10/10 in 55.07 s. See [evaluation](../AI_EVALUATION.md). The independent cases did not use simulated provider responses.

```powershell
$env:VYAPARFLOW_LIVE_TEST = '1'
.venv/Scripts/python.exe -m pytest -q -s --tb=short tests/backend/test_live_provider.py
$env:VYAPARFLOW_CONVERSATION_TEST = '1'
.venv/Scripts/python.exe -m pytest -q -s --tb=short tests/backend/test_conversation_evaluation.py
```

The live intake smoke created one ₹800 order, proposed ₹1,680 after a size change and six cupcakes, then proposed ₹1,520 with four cupcakes. The final approval preserved the original inscription and pickup and returned revision 2 with exactly one order. The three intake latencies were 2109, 5875 and 1156 ms. No stock or payment operation was attempted.

The supported catalogue remains four variants. Relative dates without a reliable timestamp require clarification. The evaluation is small and the fallback is subject to service availability. Physical device and release checks remain pending. Phase 3 authorized.
