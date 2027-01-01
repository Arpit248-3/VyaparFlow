# Phase 6 · Local release candidate and preview verification

**Current decision:** [local PASS; hosted PENDING](#revised-gate--1-january-2027-ist). The original combined-gate decision is preserved below.

**BLOCKED · 1 January 2027 IST.** The local release candidate has verification evidence. The original Phase 6 gate requires a smoke test on an authorized deployment. The owner confirmed that VyaparFlow has no configured GitHub repository or Vercel project and asked to keep resources local. Phase 7 has not started.

## Implementation

- The business exception list now opens the applicable proposal, order or mock payment panel. Focus moves to the active review, error or selected order control. Change review shows pickup, remaining balance and pickup-hour usage alongside the existing quote and ingredient impacts.
- The daily reconciliation includes order stages by pickup date and ingredient consumption recorded when preparation succeeds. Stock release, consumption, payment and reconciliation use the committed records. Older preparation events lack itemized consumption snapshots.
- The Reliability Lab presents a short owner-facing summary with an expandable technical report and a downloadable evidence file. The opt-in runner uses the two existing fixed synthetic datasets and records provider attempts, validated results, latency and unsafe-write assertions with file fingerprints.
- The one-origin Vercel configuration builds the frontend and serves it through the production FastAPI entrypoint after the API routes. The application uses the pooled runtime connection and migrations use a separate direct connection. The migration preflight validates the preview host, database, credentials and driver without making a connection.

## Local acceptance evidence

|Check|Result|
|---|---|
|Phase 5 handoff|The unchanged 67 backend and 24 browser baseline passed again. Phase 5’s live synthetic audio, native browser failure, approval boundaries and fallback evidence remain in its own report. Neither the roadmap nor Phase 5 exit criteria require a specific browser recognition engine.|
|Backend and frontend|68 Pytest cases, 3 Vitest cases, Ruff, ESLint, production build and lockfile validation passed. The 29 opt-in cases omitted by the ordinary Pytest invocation ran separately.|
|Browser|28 Playwright cases passed. Added keyboard review at 320 and 1440 px with 125% text scaling, focus after navigation and approval, downloadable reliability evidence, and a voice follow-up through revision and claim verification. The existing suite covers responsive layouts from 320 to 1440 px and the Hindi ordering flow.|
|Clean environment|A scratch copy with no private environment file or local SQLite data installed both locked dependency sets, applied migrations to revision 0005, reported no pending migrations and built the frontend.|
|Live interpretation|24/24 cases passed in 106.60 seconds. The two standalone providers blocked 8/8 invalid approval attempts. No unsafe writes were observed in 14 API-backed trials. The 10 conversation trials measured interpretation without a database.|
|PostgreSQL|Five tests passed on disposable PostgreSQL 18.3, including concurrent approval and payment decisions and rollback. The production ASGI smoke passed with both pg8000 and psycopg.|
|Live voice retest|Gemini returned HTTP 200 from a synthetic recording made through the app. The run transcribed the cupcake request with an extra trailing word. The app applied the transcript only after explicit review.|
|Production smoke|The built app served over loopback in production mode. The script verified readiness, secure session cookie attributes, replay, revision persistence, session isolation and ₹500 remaining after a ₹300 simulated receipt on an ₹800 order.|
|Neon preflight and release hygiene|The offline guard accepted the matching fictional pooled and direct URLs and rejected the wrong database. The release audit checked 118 candidate files and four built assets without staging the project. Configured fields matched the applicable published Vercel schema rules.|
|Deployed smoke, Neon and physical device|Pending. Hosting configuration has not been exercised by Vercel. No remote repository, app deployment, Neon resource or paid service was created or modified.|

## Commands and phase decision

```powershell
uv lock --check --offline --cache-dir .cache/uv
.venv/Scripts/python.exe -m ruff check backend tests/backend migrations scripts
.venv/Scripts/python.exe -m pytest -q -rs
.venv/Scripts/python.exe scripts/reliability_report.py .cache/phase6-reliability.json
npm.cmd run lint
npm.cmd run build
npm.cmd test
npm.cmd run browser
node scripts/voice_audit.mjs --gemini
.venv/Scripts/python.exe scripts/postgres_audit.py --deployment-smoke
.venv/Scripts/python.exe scripts/postgres_audit.py --deployment-smoke --psycopg
.venv/Scripts/python.exe scripts/release_audit.py
```

The local tests use fictional workspaces. The current TestClient warning concerns a Starlette dependency deprecation. See the [AI evaluation](../AI_EVALUATION.md), [deployment steps](../DEPLOYMENT.md), [manual device checklist](../MANUAL_VERIFICATION.md) and [demo storyboard](../DEMO_STORYBOARD.md). Resume by authorizing a dedicated GitHub repository, protected Vercel project and isolated Neon branch. Apply 0005 and run the hosted smoke before deciding whether Phase 6 can pass.

## Revised gate · 1 January 2027 IST

The owner explicitly authorized independent local completion and moved hosted deployment verification to its own mandatory release gate. The original blocked decision above records the earlier combined gate.

**Phase 6 local status: PASS.** Revalidation passed 68 backend, 28 browser, three frontend and five isolated PostgreSQL cases. The production ASGI smoke with psycopg passed, as did Ruff, ESLint, the production build and the release audit of 118 candidate files and four built assets. The existing 24 live interpretation cases still apply because the interpreter and datasets were unchanged during this gate. Phase 7 local development can proceed.

**Phase 6 hosted verification: PENDING — DEFERRED TO RELEASE TRACK.** Hosted smoke and physical deployment evidence remain outstanding.
