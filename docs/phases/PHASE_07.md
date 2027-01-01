# Phase 7 · Workflow safety and AI challenge verification

**Local status: PASS · 1 January 2027 IST.** Hosted release verification is pending in its separate track.

## Changes and decisions

- `backend/conversations.py` and `backend/review.py` keep two expressly requested cake sizes on a new order, retain an existing size when another is added, and route ambiguous quantities and negated cancellations to review. Named sample catalogue items can use exact source-backed labels. Prices and operational writes still come from the server and owner approval.
- `backend/finance.py`, `backend/inventory.py` and `backend/orders.py` account for all cake products in pickup capacity and record preparation against the business clock. The generated ledger checks in `tests/backend/test_workflow_safety.py` independently reconcile stock, receipts, refunds and midnight totals. The conversation regressions cover the three corrected review behaviors.
- `scripts/postgres_audit.py` compares committed order, receipt and reservation records before and after restarting its disposable cluster. The live evaluation runner adds three repetitions of seven fixed challenges, with provider observations stored in [the challenge file](../../src/reliability-challenge.json). Existing Python, Hypothesis, PostgreSQL and Playwright dependencies were reused.

## Evidence and failures

|Check|Observed outcome|
|---|---|
|Unit and API regression|72 passed. The workflow invariant exercised 16 generated examples and checked replay, invalid revisions, refunds, balances and preparation.|
|Browser and frontend|28 browser and 3 Vitest checks passed. Ruff, ESLint, type checks and production build passed.|
|PostgreSQL 18.3|Five isolated tests passed, including competing reservations and revisions. The production smoke passed, and restarting PostgreSQL preserved the committed order, verified receipt and reservations.|
|Live challenges|21/21 cases passed across three runs. The 12 API-backed trials blocked 12/12 invalid approvals and observed 0/12 unsafe writes. The nine conversation trials verified interpretation.|
|Provider fault|Gemini returned HTTP 503 on one injection case. The bounded retry recovered. There were 22 provider calls for 21 cases. Provider token counts were recorded when available. Billing cost was unobserved.|
|Dependency checks|npm production audit reported zero known vulnerabilities. OSV returned no advisories for 26 locked Python runtime packages. `uv pip check --cache-dir .cache/uv` found compatible installed dependencies.|

Local tooling initially attempted to lock the global uv cache and was denied. Using the workspace cache resolved the check. A Starlette TestClient deprecation warning remains. The evidence is bounded to the local workflows, fictional datasets and observed provider calls. No genuine owner or physical device participated.

```powershell
.venv/Scripts/python.exe -m ruff check backend tests/backend migrations scripts
.venv/Scripts/python.exe -m pytest -q -rs
npm.cmd run lint
npm.cmd run build
npm.cmd test
npm.cmd run browser
.venv/Scripts/python.exe scripts/postgres_audit.py --deployment-smoke --psycopg
.venv/Scripts/python.exe scripts/reliability_report.py .cache/phase7-challenge.json --challenge
npm.cmd audit --omit=dev
uv pip check --cache-dir .cache/uv
```

These changes protect bakers from incomplete orders and keep kitchen preparation and mocked settlement consistent. They provide concrete evidence for AI quality checks and reliable workflow automation. Phase 8 proceeds with owner-facing refinement and the independent final local audit.
