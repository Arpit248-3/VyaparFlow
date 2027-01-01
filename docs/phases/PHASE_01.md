# Phase 1 · First complete order workflow

**PASS · 31 December 2026 · Independent local project**

The original blocked decisions are retained below. See the final credentialed audit at the end.

## Scope and implementation

The goal is an editable proposal from an unseen message, explicit approval or rejection, and one durable order with server pricing. The sample workspace supports one product per pickup order and four catalogue variants. The owner enters a customer name, pastes a fictional message, reviews the source, saves edits and approves a versioned quote. The manual fallback is available when interpretation is unavailable. No optional features were selected.

Added backend/orders.py, backend/interpretation.py, migrations/versions/0002_order_workflow.py, src/bakery.ts, src/Review.tsx, tests/backend/test_orders.py, test_live_provider.py, test_restart.py and tests/browser/orders.spec.ts. Updated backend config, models, database and main, the app shell and CSS, browser runner, Python manifest and lock, documentation and changelog. See [tools](../TOOLS.md), [API](../API.md), [database](../DATABASE.md) and [AI](../AI.md).

## Original exit audit

|Mandatory criterion|Expected and observed evidence|Result|
|---|---|---|
|Onboarding and intake|New session with an empty ledger and a saved source message. Browser and API verified.|Pass|
|Live AI extraction|An independent fictional pickup message should yield exact product, quantity and time via a real model. No configured credentials or model. Zero calls.|Blocked|
|Edit, price and approval|One cake at ₹800, edited to two at ₹1,600. Approval disabled until the new quote is saved. No order before approval. Rejection leaves no order.|Pass|
|Persistence and repeat approval|A retry returns the same order. Reload shows exactly one. A separate Uvicorn process reopened a three-brownie order at ₹240.|Pass|
|Desktop, mobile and feedback|Playwright completed the order path at 320, 390 and 1440 px and connection checks at six widths. Keyboard retry, draft reload and escaped markup passed.|Pass|
|Security and data integrity|Unauthenticated reads denied, cross-session edits denied, cross-site writes rejected, stale version rejected, client-supplied total rejected. No secret markers in source or assets.|Pass|
|Build, regressions and migration|All local checks passed with one live test skipped. Revision 0002 matches ORM metadata.|Pass for local checks|

## Commands and actual results

- `.venv/Scripts/python.exe -m alembic upgrade head` succeeded. `.venv/Scripts/python.exe -m alembic check` found no pending changes.
- `.venv/Scripts/python.exe -m pytest -q -rs` returned 13 passed, one skipped, one Starlette httpx deprecation warning. The opt-in live test is excluded by default. `.venv/Scripts/python.exe -m pytest -q tests/backend/test_restart.py` passed independently.
- `npm.cmd test` passed 3/3. `npm.cmd run browser` passed 11/11 in 1.1 minutes using a fresh migrated SQLite database with provider access disabled. Browser checks used Chromium. No physical device or external user session was run.
- `npm.cmd run build`, `npm.cmd run lint` and `.venv/Scripts/python.exe -m ruff check backend migrations tests/backend` succeeded. The built JS was 226.32 kB before compression.
- Manual configuration inspection found only .env.example. The source and dist scan for server variable names and key patterns returned no matches. No external deployment or Git operation occurred.

## Defect and remediation

The first targeted run returned 7 passed and 1 failed. `pytest -q tests/backend/test_orders.py -k valid --showlocals` reproduced a null initial quote for a valid mocked extraction. The response used an in-memory proposal after a conditional SQL update. Explicitly reloading committed fields before serialization fixed the stale preview. The regression now compares the initial response with a fresh GET /api/bakery and checks the exact quote. The targeted retest and full suite passed. No confirmed order was created during extraction.

## Historical blocker · Superseded provider

High severity for the required AI workflow. The opt-in test below expected three classic brownies for 12 February 2030 at 16:15 IST. Actual result was one skipped test with the message “Set OPENAI_API_KEY and AI_MODEL privately to run the live check”. No provider call occurred. The adapter and five mocked transport cases establish local validation only. No measured live accuracy is available.

```powershell
$env:VYAPARFLOW_LIVE_TEST = '1'
.venv/Scripts/python.exe -m pytest -q -rs tests/backend/test_live_provider.py
```

Configure an authorized OpenAI API key and a structured-output-capable model in the private server .env using OPENAI_API_KEY and AI_MODEL. Confirm account quota. The test sends one fictional message and may incur provider charges. Rerun the command, inspect a fresh live proposal against the source, and repeat the full [local checks](../../README.md). Record actual results before reopening the gate.

The manual local workflow remains usable. No data loss was observed. The missing configuration prevents live interpretation and dependent conversation work. PostgreSQL concurrency, multi-product orders, inventory, payments and deployment remain outside this phase. Phase 2 is withheld.

## Gemini migration and repeat exit audit · 31 December 2026

**BLOCKED · High severity for the mandatory live workflow**

**PHASE EXIT GATE FAILED. NEXT PHASE HAS NOT STARTED.**

The user selected Gemini and optional Groq. The historical OpenAI setup above is retired. The new implementation retains the source-first proposal transaction, shared Pydantic model, backend quote, owner approval and unique order constraint. No new dependencies or schema changes. The local SQLite database remains at 0002.

Changed backend/config.py, backend/interpretation.py, new backend/providers.py, .env.example, src/App.tsx, src/Review.tsx, scripts/browser.mjs, tests/backend/test_orders.py, test_live_provider.py and test_restart.py. Updated the status, AI, prerequisite, incident, requirement and handoff documents. The [provider notes](../AI.md) detail model compatibility and failure policy. The [future requirements](../PRODUCT_REQUIREMENTS.md) remain planned.

|Mandatory check|Retest evidence|Decision|
|---|---|---|
|New bakery, source persistence and review|Three browser order runs and draft reload. Mocked extraction returned a saved, priced proposal.|Pass locally|
|Live English and Hinglish extraction|Two independent cases attempted. Both stopped at the missing Gemini key. No network calls or measured accuracy.|Blocked|
|Edit, reject and approve|Browser quantities changed the price from ₹800 to ₹1,600. Rejection produced no order. Incomplete and stale proposals could not be approved.|Pass|
|No premature or duplicate orders|16 new provider cases verified one draft per intake, no order during inference and a single order after repeated eligible approvals.|Pass|
|Persistence|Reload and independent Uvicorn restart preserved the approved order.|Pass|
|Mobile, desktop, loading and failure handling|Chromium at 320, 390 and 1440 px for order entry. Six widths for connectivity. Keyboard retry and manual fallback passed.|Pass locally|
|Security and integrity|Cross-session and cross-site checks passed. No key patterns in the frontend or bundle. Credentials excluded from the browser and restart tests.|Pass locally|

### Commands and evidence

- `.venv/Scripts/python.exe -m pytest -q tests/backend/test_orders.py` passed the eight existing order cases before expansion. The five original transport checks now exercise Gemini. No provider access was used in the mocks.
- `.venv/Scripts/python.exe -m pytest -q -rs` returned 29 passed, two opt-in skips and one existing Starlette httpx deprecation warning. `npm.cmd test` returned three passed. `npm.cmd run browser` returned 11 passed in 26.6 seconds. All 27 prior local checks and 16 additional cases passed.
- `npm.cmd run lint`, `npm.cmd run build` and `.venv/Scripts/python.exe -m ruff check backend migrations tests/backend` passed. Ruff corrected one import ordering issue during development. `.venv/Scripts/python.exe -m alembic current` reported 0002 head and `.venv/Scripts/python.exe -m alembic check` found no new operations.
- Inspected environment variable names and workspace configuration without printing credentials. Only .env.example existed. No Gemini or Groq keys were present. Source and dist scans found no key patterns or server variable names. No Git or deployment operations.

### Failure and recovery

Expected exact SKU, quantity and IST pickup time for each unseen message. Actual opt-in result was two skips with “English blocked: configure GEMINI_API_KEY privately” and “Hinglish blocked: configure GEMINI_API_KEY privately”. This is a confirmed configuration dependency. Account access, quota and provider responses remain unverified. No provider request or order was created by the live tests. Optional Groq has no authorized credentials and remains disabled. Local manual review remains usable.

```powershell
$env:VYAPARFLOW_LIVE_TEST = '1'
.venv/Scripts/python.exe -m pytest -q -rs tests/backend/test_live_provider.py
```

Add GEMINI_API_KEY privately to the root .env with permission to use gemini-3.1-flash-lite. Run the command above and review a fresh live proposal through POST /api/messages. Record actual outcomes in [AI evaluation](../AI_EVALUATION.md), repeat the [local suite](../../README.md) and reassess the gate. No dependent work until the live requirement passes.

## Credentialed exit audit · PASS

Both keys loaded through the root .env. The .gitignore contains a literal .env exclusion. No Git operation was performed. The authenticated catalogue and actual generation checks confirmed gemini-3.5-flash-lite and Groq openai/gpt-oss-20b. The model setting and Groq flag were updated locally after verification. The public example keeps fallback disabled by default.

The original provider blocker is resolved. Updated backend/config.py, backend/providers.py, backend/interpretation.py, .env.example, tests/backend/test_live_provider.py and tests/backend/test_orders.py. Added time evidence checks, ordinary wording filtering, a one-second retry delay and sanitized HTTP status diagnostics. No migration or dependency changes.

The [evaluation report](../AI_EVALUATION.md) preserves each failed run, the exact remediation and measured latencies. The final opt-in command below passed 14/14 in 62.06 seconds, seven cases per provider. All 14 final outputs passed schema checks. Three HTTP 503 responses recovered on Gemini's single retry. Incomplete and unclear cases could not be approved. No inference created an order.

```powershell
$env:VYAPARFLOW_LIVE_TEST = '1'
.venv/Scripts/python.exe -m pytest -q -s --tb=short tests/backend/test_live_provider.py
```

An additional disposable FastAPI intake check returned HTTP 201 for a live Gemini cupcake proposal at ₹160 in 2579 ms. A controlled local Gemini unavailable exception exercised the actual fallback branch and a real Groq call returned a ₹240 brownie proposal in 750 ms. Two saved drafts, zero orders. The simulated failure was local. No provider responses were mocked in this check.

Regression evidence includes 33 backend passes and 14 opt-in skips in the offline suite, 3 Vitest passes and 11 Playwright passes. All 43 prior tests and four new local regressions passed. The opt-in cases ran separately as above. Ruff, ESLint, TypeScript, production build, Alembic current and check passed. Revision 0002 head. No server keys or credential identifiers found in src or dist. The existing Starlette deprecation warning remains.

The browser, security, approval, rejection, duplicate, restart and reload checks in the original matrix passed again. Local sample sessions and one-product proposals remain the scope. Provider availability can vary. No billing or deployment action. Phase 2 authorized.
