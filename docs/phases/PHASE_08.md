# Phase 8 · Final local verification

**Local PASS · 1 January 2027 IST · Schema 0005.** The [OD-06 audit](../FINAL_AUDIT.md) maps each requirement to evidence. The [demo storyboard](../DEMO_STORYBOARD.md) covers a Hinglish request, clarification, owner approval, a voice revision, a conflict, simulated payment and day close.

## Owner workflow

The workspace now shows connection recovery, order filters, exception shortcuts and a downloadable mock receipt. The Reliability Lab shows the owner a brief result and offers the underlying reports. The [UI audit](../UI_UX_AUDIT.md) records the narrow navigation and voice control adjustments.

The first browser run timed out waiting for review controls. The runner now reserves loopback ports for the API and Vite, uses a fresh SQLite database and isolates the Vite cache. All 30 tests passed on the next run, including the voice change and payment claim. The initial failure's cause remains unconfirmed.

## Local checks

Use the [locked setup](../../README.md) and run these commands from the project root in PowerShell.

```powershell
.venv/Scripts/python.exe -m alembic check
.venv/Scripts/python.exe -m ruff check backend tests/backend migrations scripts
.venv/Scripts/python.exe -m pytest -q -rs
npm.cmd run lint
npm.cmd test
npm.cmd run build
npm.cmd run browser
.venv/Scripts/python.exe scripts/postgres_audit.py --deployment-smoke --psycopg
.venv/Scripts/python.exe scripts/release_audit.py
```

- Alembic found no new upgrade operations. Ruff, ESLint, TypeScript and the production build passed. Vitest passed 3 tests and Playwright passed 30.
- Pytest passed 73 tests with one Starlette TestClient deprecation warning. The 29 skips comprise 24 opt-in live cases and five PostgreSQL cases.
- Windows blocked sandboxed cluster initialization. Running the disposable PostgreSQL 18.3 audit outside the sandbox passed all five cases. The production ASGI smoke verified readiness, secure sessions, approval replay, revision, mock receipt, reconciliation and isolation. Restart preserved the committed order, payment and reservations.
- The release audit checked candidate files and five built assets for configured secrets and local SQLite contents. It used a temporary Git directory under the workspace.

## AI evidence

The [full report](../../src/reliability-evidence.json) recorded 24/24 in Phase 6. The [challenge report](../../src/reliability-challenge.json) recorded 21/21 in Phase 7, with 12/12 invalid approvals blocked and zero unsafe writes in 12 API-backed trials. Phase 8 checked the SHA-256 fingerprints in both reports. All five challenge fingerprints match the current files. The full report predates the Phase 7 change to `backend/conversations.py`.

Both reports identify the same fixed datasets by SHA-256.

|Dataset|SHA-256|
|---|---|
|tests/backend/test_live_provider.py|ae541f3505379d0fc57b046ef96ab5526c5cacc796930a515d0b988f1767aed0|
|tests/backend/test_conversation_evaluation.py|537ab5d111101271fa54c41579ca7d7f434301f586077b0b40df1f621c91bc76|

The recorded runs used Gemini `gemini-3.5-flash-lite` and Groq `openai/gpt-oss-20b` with fallback enabled. The following opt-in commands send fictional cases to the configured providers. Phase 8 used the existing measurements. See [AI evaluation](../AI_EVALUATION.md) for latency, retries, token counts and limitations.

```powershell
.venv/Scripts/python.exe scripts/reliability_report.py .cache/phase8-full.json
.venv/Scripts/python.exe scripts/reliability_report.py .cache/phase8-challenge.json --challenge
```

## Release requirements

The [hosted gate](../DEPLOYMENT.md) requires authorized GitHub, Vercel and Neon targets, migrations and a protected preview smoke. [Physical device and owner checks](../MANUAL_VERIFICATION.md), a playable demo recording and publication approval remain pending. [Known limitations](../KNOWN_LIMITATIONS.md) cover the boundaries of local verification.
