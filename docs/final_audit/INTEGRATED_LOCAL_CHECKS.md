# VyaparFlow integrated local audit · 2 January 2027

**PHASE VERDICT: BLOCKED (FAIL)**

The final local run recorded **405 passing checks** and zero failures. The 24 opt-in provider cases remained skipped. This count excludes repeat runs, smoke steps and visual checks. The local-only requirement was breached during an earlier smoke run.

## Database incident

I ran the PostgreSQL smoke command against a loopback server. When the script switched to production settings, the app read the project’s `.env` and selected the configured Neon preview instead of the disposable cluster. The smoke script created two fictional workspaces, a sample order named **Preview smoke sample**, a revision and a mock receipt for ₹300. The local cluster did not contain the expected smoke record. The failure message referred to restart persistence. It was a database selection error.

I confirmed the configuration locally without querying the remote database again. The preview records may remain. I made no remote cleanup attempt and no deployment. No real money moved.

The corrected runner removes inherited database overrides, starts the production process outside the project dotenv directory and rejects a resolved database URL unless it matches the generated loopback target. It now checks for the sample record before restarting PostgreSQL. The final smoke run exercised these changes and used the configured response headers on loopback.

## Feature and phase evidence

| Feature / Check | Exact Command or Route | Exit Code / HTTP Status | Raw Metric | Verdict |
| --- | --- | --- | --- | --- |
| Local-only execution | First production smoke attempt below | 1 | Preview selected by dotenv | FAIL |
| Diff and release checks | `git diff --check`, release scan below | 0 | 311 files, 30 built assets before this report | PASS |
| SQLite preservation | `PRAGMA integrity_check`, `PRAGMA foreign_key_check` | 0 | 18 application tables plus Alembic, unchanged SHA-256 | PASS |
| PostgreSQL concurrency, smoke and restart | `.venv\Scripts\python.exe scripts/postgres_audit.py --deployment-smoke --psycopg` | 0 | 8 passed, restart preserved records | PASS |
| Python and SQLite | Final pytest command below | 0 | 329 passed, 24 skipped | PASS for local cases |
| Browser regression | `npm.cmd run browser` | 0 | 63 passed | PASS |
| Frontend units | `npm.cmd test` | 0 | 5 passed | PASS |
| Build | `npm.cmd run build` | 0 | 586.32 kB JavaScript chunk | PASS with size warning |
| Lint | Ruff and ESLint commands below | 0 | No errors | PASS |
| Walkthrough | `http://127.0.0.1:5173` | 200 | 39 views, 0 issues | PASS |
| Intake and Orders contrast | `node .cache/resume-contrast.mjs` | 0 | 5 themes, 0 reported violations | PASS |
| Live provider interpretation | `/api/qumi/messages` | — | Hinglish and Tamil live results unverified | PENDING |
| R5 human speech evidence | Speech status command below | 0 | 3 pending categories | PENDING |

### Pickup and owner review

“Kal evening 2 brownies” now retains the quantity and requests a pickup time. The tests also cover spoken and Tamil quantities and explicit times. Qumi receives the backend’s resolved IST timestamp when available. The six-language integration checks use a controlled provider response and a real disposable catalogue. They verify the request context, draft fields and refusal of premature approval. They cannot establish live model accuracy.

Regional-language speech accuracy (Hindi, Hinglish, Kannada, Tamil and Telugu), physical microphone testing and native-speaker validation remain **PENDING**. The historical “Do Yatine” failure remains documented.

### Browser walkthrough

The built frontend used port 5173. The local Playwright helpers directed API traffic to a new FastAPI process with a disposable SQLite database. The routes covered Today, Intake, Inbox, Orders, Stock, Approvals, Catalogue, Kitchen, Customers, Payments, Reports, Reliability Lab and Settings. The helpers are session-local files in the ignored cache.

The first walkthrough waited for a hidden workspace on the Lab route. The corrected helper checked the visible Lab footer. Earlier image checks ran before offscreen lazy images had loaded. The final check scrolled them into view, waited for load and decode, and checked all 21 catalogue images. It also checked horizontal overflow, clipped button text, overlapping sibling cards, console errors, unexpected HTTP errors and language persistence on reload. The separate axe check covered the Intake and Orders panels on desktop.

[Desktop Intake and Orders, 1440 × 900](integrated-local/intake-1440.png) · [Compact laptop, 1024 × 768](integrated-local/intake-1024.png) · [Mobile Settings, 390 × 844](integrated-local/settings-390.png)

## Commands and raw summary excerpts

The PostgreSQL test module ran separately against the disposable cluster. Both pytest runs emitted a Starlette TestClient deprecation warning.

### Diff and changed-source scan

PowerShell returned exit code 0.

```powershell
git diff --check; if ($LASTEXITCODE) {exit $LASTEXITCODE}; git diff --stat; $files=@(git diff --name-only) + 'public/favicon.svg'; $finds=Select-String -LiteralPath $files -Pattern 'rzp_(test|live)_|gsk_|AIza|EAAG|[Bb]earer\s+\S+|pytest\.mark\.skip|xfail|test\.skip|it\.skip|\.only\(|TODO|FIXME|Coming soon|Lorem|onClick=\{\(\) => \{\}\}'; if($finds){$finds | Select-Object Path,LineNumber; exit 1}; 'No flagged patterns in changed sources'
```

```text
12 files changed, 197 insertions(+), 18 deletions(-)
No flagged patterns in changed sources
```

### Release scan before writing this report

PowerShell returned exit code 0.

```powershell
.venv\Scripts\python.exe scripts/release_audit.py
```

```text
Checked 311 release files and 30 built assets.
No configured secrets, profile paths, SQLite data or supported audio detected.
```

### SQLite before the regression runs

PowerShell returned exit code 0.

```powershell
.venv\Scripts\python.exe -c "import sqlite3, hashlib; db=sqlite3.connect('file:vyaparflow.db?mode=ro', uri=True); print('integrity_check',db.execute('PRAGMA integrity_check').fetchall()); print('foreign_key_check',db.execute('PRAGMA foreign_key_check').fetchall()); names=sorted(t[1] for t in db.execute('PRAGMA table_list') if t[2]=='table' and not t[1].startswith('sqlite_')); print(len(names), {n: db.execute('select count(*) from ['+n+']').fetchone()[0] for n in names}); print('sha256',hashlib.file_digest(open('vyaparflow.db','rb'),'sha256').hexdigest())"
```

```text
integrity_check [('ok',)]
foreign_key_check []
19 {'actions': 198, 'alembic_version': 1, 'customers': 2, 'ingredients': 36, 'orders': 95, 'owner_sessions': 12, 'payment_webhook_events': 0, 'payments': 97, 'products': 252, 'proposals': 375, 'recipes': 456, 'refunds': 0, 'request_budgets': 0, 'reservations': 18, 'threads': 97, 'turns': 375, 'whatsapp_inbound_events': 6, 'workspace_channels': 1, 'workspaces': 12}
sha256 5d54af59261002e3aa56017aba2ec416be31320112fb3afa943e97a528eacebc
```

### SQLite after the regression runs

PowerShell returned exit code 0.

```powershell
.venv\Scripts\python.exe -c "import sqlite3, hashlib; db=sqlite3.connect('file:vyaparflow.db?mode=ro', uri=True); print('integrity_check',db.execute('PRAGMA integrity_check').fetchall()); print('foreign_key_check',db.execute('PRAGMA foreign_key_check').fetchall()); names=sorted(t[1] for t in db.execute('PRAGMA table_list') if t[2]=='table' and not t[1].startswith('sqlite_')); print(len(names), {n: db.execute('select count(*) from ['+n+']').fetchone()[0] for n in names}); print('sha256',hashlib.file_digest(open('vyaparflow.db','rb'),'sha256').hexdigest())"
```

```text
integrity_check [('ok',)]
foreign_key_check []
19 {'actions': 198, 'alembic_version': 1, 'customers': 2, 'ingredients': 36, 'orders': 95, 'owner_sessions': 12, 'payment_webhook_events': 0, 'payments': 97, 'products': 252, 'proposals': 375, 'recipes': 456, 'refunds': 0, 'request_budgets': 0, 'reservations': 18, 'threads': 97, 'turns': 375, 'whatsapp_inbound_events': 6, 'workspace_channels': 1, 'workspaces': 12}
sha256 5d54af59261002e3aa56017aba2ec416be31320112fb3afa943e97a528eacebc
```

### Initial sandbox restriction

PowerShell returned exit code 1.

```powershell
.venv\Scripts\python.exe scripts/postgres_audit.py --deployment-smoke --psycopg
```

```text
initdb: error: could not create restricted token: error code 87
initdb: error: could not re-execute with restricted token: error code 3
```

### First production-mode smoke attempt before isolation fix

PowerShell returned exit code 1.

```powershell
.venv\Scripts\python.exe scripts/postgres_audit.py --deployment-smoke --psycopg
```

```text
Committed smoke records did not survive PostgreSQL restart.
```

### Isolated PostgreSQL and production smoke after isolation fix

PowerShell returned exit code 0.

```powershell
.venv\Scripts\python.exe scripts/postgres_audit.py --deployment-smoke --psycopg
```

```text
18.3
No new upgrade operations detected.
8 passed, 1 warning in 13.63s
Same-origin favicon loaded under CSP and production reset disabled.
Smoke passed: readiness, secure session, approval replay, revision, mock receipt, reconciliation and isolation.
PostgreSQL restart preserved the committed order, payment and reservations.
```

### Python regression suite

PowerShell returned exit code 0.

```powershell
$env:APP_ENV='test'; $env:DATABASE_URL='sqlite:///.cache/resume-test.db'; $env:MIGRATION_DATABASE_URL=$env:DATABASE_URL; $env:PYTHONUTF8='1'; .venv\Scripts\python.exe -m pytest tests/backend --ignore=tests/backend/test_postgres.py -q -rs -p no:cacheprovider --basetemp=.cache/resume-suite-final
```

```text
SKIPPED [10] tests\backend\test_conversation_evaluation.py:48: Conversation evaluation requires explicit opt-in
SKIPPED [14] tests\backend\test_live_provider.py:85: Live provider calls require explicit opt-in
329 passed, 24 skipped, 1 warning in 463.93s (0:07:43)
```

### Vitest

PowerShell returned exit code 0.

```powershell
npm.cmd test
```

```text
Test Files  3 passed (3)
      Tests  5 passed (5)
   Duration  3.89s (transform 613ms, setup 0ms, import 928ms, tests 324ms, environment 1ms)
```

### Production build

PowerShell returned exit code 0.

```powershell
npm.cmd run build
```

```text
✓ 1779 modules transformed.
dist/assets/index-DHwwoV0H.css                         50.89 kB │ gzip:  11.41 kB
dist/assets/index-BlgLqxXR.js                         586.32 kB │ gzip: 160.64 kB
(!) Some chunks are larger than 500 kB after minification. Consider:
✓ built in 1.78s
```

### Ruff

PowerShell returned exit code 0.

```powershell
.venv\Scripts\python.exe -m ruff check backend tests/backend scripts
```

```text
All checks passed!
```

### ESLint

PowerShell returned exit code 0.

```powershell
npm.cmd run lint
```

```text
> lint
> eslint src tests/browser
```

### Chromium

PowerShell returned exit code 0.

```powershell
npm.cmd run browser 2>&1 | Out-File -Encoding utf8 .cache/resume-browser-final.log; $code=$LASTEXITCODE; Get-Content -Encoding utf8 .cache/resume-browser-final.log -Tail 12; exit $code
```

```text
63 passed (7.0m)
```

### Selected results from the Chromium log

PowerShell returned exit code 0.

```powershell
Get-Content -Encoding utf8 .cache/resume-browser-final.log | Select-String 'intake and orders share|AI Quality Guardian, Interactive Tour|FA-RESPONSIVE-THEMES' | ForEach-Object { $_.Line }
```

```text
ok 14 tests\browser\demo.spec.ts:4:1 › intake and orders share a row on desktop and stack on phones (4.0s)
  ok 20 tests\browser\final-acceptance\acceptance.spec.ts:169:3 › Final Acceptance Browser Suite (Isolated Ephemeral Workspace) › FA-RESPONSIVE-THEMES-CATALOGUE: all 5 themes, viewports, routes and catalogue drawer pass cleanly (24.8s)
  ok 32 tests\browser\phase5-features.spec.ts:3:1 › AI Quality Guardian, Interactive Tour, Demo Reset and multilingual switching without leaks (8.5s)
```

### Browser walkthrough

PowerShell returned exit code 0.

```powershell
node .cache/resume-views.mjs
```

```text
GET / 200 POST /api/demo/sessions 201
1440 900 views 13 issues []
1024 768 views 26 issues []
390 844 views 39 issues []
Reload preserved Tamil and 10 orders. Browser issues: []
```

### Desktop contrast

PowerShell returned exit code 0.

```powershell
node .cache/resume-contrast.mjs
```

```text
GET / 200 POST /api/demo/sessions 201
Saffron Patisserie contrast findings []
Berry Velvet contrast findings []
Emerald Bazaar contrast findings []
Royal Peacock contrast findings []
Midnight Ganache contrast findings []
```

### Speech status and retained evidence

PowerShell returned exit code 0.

```powershell
$env:APP_ENV='test'; $env:DATABASE_URL='sqlite:///.cache/resume-test.db'; $env:MIGRATION_DATABASE_URL=$env:DATABASE_URL; $env:PYTHONUTF8='1'; .venv\Scripts\python.exe -c "from backend.voice import r5_status; rows=r5_status(); print(rows[2]['detail']); print([(r['key'],r['status']) for r in rows[3:]]); assert len(rows[3:])==3 and all(r['status']=='PENDING' for r in rows[3:]); assert 'Do Yatine' in rows[2]['detail']"; if($LASTEXITCODE){exit $LASTEXITCODE}; git grep -l 'Do Yatine' -- docs/VOICE_EVALUATION.md tests/backend/test_master_scenarios.py
```

```text
Triggers CLARIFICATION_REQUIRED; historical 'Do Yatine' transcription failure preserved.
[('regional_language_speech_accuracy', 'PENDING'), ('physical_microphone_testing', 'PENDING'), ('native_speaker_validation', 'PENDING')]
docs/VOICE_EVALUATION.md
tests/backend/test_master_scenarios.py
```
