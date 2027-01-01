# Phase 3 · Business safety

**PASS · 31 December 2026**

Implement recipe stock, reservation and approval revalidation, safe alternative quantities, partial and full cancellation, release, action history and isolated transactions. A confirmed quantity must never exceed available stock after other reservations. Versioned retries must return a single receipt. Verify cross-session isolation, competing approvals, rollback, cancellation before and after preparation, and unchanged price snapshots on PostgreSQL. Run stateful generated sequences in the Workflow Safety Lab. No optional features selected.

Plan an additive migration for ingredient rows, recipes, reservation records and preparation state. Keep inference outside transactions. Use the existing owner decision endpoint and add scoped stock, cancellation and preparation review flows. PostgreSQL is mandatory for the concurrency gate. Use a disposable cluster and keep the existing server installations separate.

## Implementation

Revision 0004 adds ingredients, recipes, reservations, actions and an order stage. Existing sample orders are migrated to active reservations. New workspaces receive three tracked ingredients and four variant recipes. Approval locks the workspace, checks the proposal and order revision, revalidates catalogue pricing and replaces only that order's reservations in a transaction. The database constrains reserved stock to the on-hand balance. Preparing consumes once. Cancellation releases unused stock or requires acknowledgement after preparation begins. Adjustments and stage actions use workspace-scoped request keys.

Added backend/inventory.py, migration 0004_inventory.py, scripts/postgres_audit.py, src/Inventory.tsx, inventory and PostgreSQL tests and a phone browser test. Updated backend/models.py, config.py, main.py, review.py and orders.py, frontend app, review and types, development dependencies and lockfile. Added Hypothesis and pg8000 for local verification. No real payments, external messages or deployment.

## Evidence and corrections

- Isolated PostgreSQL 18.3 ran through `.venv/Scripts/python.exe scripts/postgres_audit.py`. The bundled psycopg DLL was blocked by Windows policy. The pure-Python pg8000 driver worked. The first initdb attempt failed with restricted-token errors 87 and 3. The authorized isolated local run outside the sandbox succeeded. The script generates a password, binds only to loopback, migrates a fresh cluster, runs the checks, stops it and removes its temporary directory.
- Four PostgreSQL tests passed. Competing approvals returned 200 and 409 for four available liners. Repeated concurrent approval returned the same receipt. Competing edits produced one revision 2. Injected failure after reservation rolled back all writes. The local PostgreSQL audit did not use existing server databases.
- Seven inventory cases passed with `.venv/Scripts/python.exe -m pytest -q -rs tests/backend/test_inventory.py`. Six cupcakes require two extra liners and the proposed alternative is four. A competing one-cupcake order blocked a stale approval. Reducing four to three released one liner. Repeated cancellation, preparation and adjustment calls did not duplicate operations. A changed price or missing recipe blocked approval. Cross-workspace cancellation was rejected.
- The first generated test failed a Hypothesis fixture isolation check. A separate temporary database per example resolved it. Ten generated sequences checked available and reserved counts against independent expectations after each approval, retry and cancellation.
- `npm.cmd run browser` initially passed 8/13. The adjustment label collided with the order quantity label. Renaming the control to Stock change resolved all five failures. The retest passed 13/13, including the 320 px shortage, reservation, cancellation and reload workflow. `npm.cmd run build`, `npm.cmd run lint`, `npm.cmd test` with 3 passes, and Ruff passed. Alembic reported 0004 head with no pending operations. No key patterns were found in the frontend bundle.

The current sample tracks flour, cocoa and liners. It does not model all ingredients or real allergen safety. The availability proposal does not record customer consent. The owner must check the source and enter any accepted changes. No physical device or owner testing was performed.

## Final decision

`.venv/Scripts/python.exe -m pytest -q -rs` returned 56 passes and 28 opt-in skips. The four PostgreSQL tests passed separately. With VYAPARFLOW_LIVE_TEST and VYAPARFLOW_CONVERSATION_TEST set to 1, `.venv/Scripts/python.exe -m pytest -q -s --tb=short tests/backend/test_live_provider.py tests/backend/test_conversation_evaluation.py` returned 24/24 in 114.11 s. One Gemini 503 recovered on retry. The Starlette deprecation warning persists.

The 13 browser, 3 frontend, 56 backend, 4 PostgreSQL and 24 live results total 100 passing cases. The gate authorizes Phase 4. The [alignment map](../COMPANY_ALIGNMENT.md) and [owner study](../STAKEHOLDER_IMPACT.md) record the expected benefits and remaining validation.
