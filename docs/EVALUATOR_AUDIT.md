# VyaparFlow evaluator verification · 2 January 2027 IST

[Open the evaluator](https://vyaparflow-evaluator.vercel.app). A fresh Chromium context opened the homepage without a Vercel account, bypass token or imported cookies. Choose **Explore a sample week** for fictional records or **Start a fresh workspace** for an empty order book. Use fictional data only. Gemini processes order text. Payments and refunds are simulated.

The separate `vyaparflow-evaluator` project serves the integrated working tree based on `2068acc`. The public URL is an alias on that project. The owner environment and existing Preview were outside this rollout. The current deployment is `dpl_DN5WWX3PXDnMxHcZEd8UJiZht6x4`. The stable alias can be reassigned to the prior evaluator deployment `dpl_CmNuB9Ex3jtVYQGQ6e87eUZqLVQJ` without changing the database. The evaluator has its own database and role on the Neon branch that also hosts the owner database.

## Access and data

The read-only preflight returned `vf_evaluator`, `vf_evaluator_app`, `br-mute-sound-br5qazcw`, and `on` for transaction read-only. All 19 tables were present with zero workspaces and Alembic revision `0012`. No additional migration was needed. Both cross-database CONNECT checks and the evaluator role's schema CREATE check returned false. The evaluator role lacked write access to the revision, webhook and WhatsApp tables. The post-test check still returned `0012`. Before the final standalone browser audit it counted 14 evaluator workspaces, zero WhatsApp inbound events and zero webhook events.

The browser received a Secure, HttpOnly, SameSite Strict session cookie. Unauthenticated bakery reads returned 401. A new session could neither see the earlier draft nor approve it. Direct requests without the write header returned 403. The evaluator blocks reset, voice upload, Qumi voice transfer and voice streaming. WhatsApp import and status routes are unavailable. Text questions, conversation history, Qumi review, order changes and mock payments are available.

The evaluator allows 10 new sessions per client per hour and 80 per day globally. The audit reached the hourly limit. The server returned 429. A separate per-workspace limit allowed four message requests per minute. The test client respected the server's Retry-After header.

## Evidence

| Check | Command or route | Exit code or HTTP | Raw summary | Verdict |
| --- | --- | --- | --- | --- |
| Evaluator readiness | GET / and /api/ready | 200, 200 | {"status":"ready"} | Pass |
| Session isolation | `node .cache/public-final.mjs` | 0 | Anonymous Chromium, evaluator profile, catalogue 21. POST proposals/{id}/decision 404 | Pass |
| Permissions | POST /api/demo/reset, /api/voice/transcribe, /api/voice/qumi, /api/integrations/whatsapp/import-chat | 403, 403, 403, 405 | Evaluator WebSocket rejected | Pass |
| Qumi | POST /api/qumi/messages | 422, 201 | AI create brownie 2 2030-05-07T17:00 New order. 2 × Classic brownie. Pickup 07 May 2030 | Pass |
| Order lifecycle | `node .cache/public-lifecycle.mjs` | 0 | confirmed pickup 7 8000. persisted cancellation and refund, browser errors []. Conversation history 8 messages. Order history 11 rows | Pass |
| Payment integrity | POST /api/payments/mock/verify | 400, 200 | Invalid signature rejected, valid simulated receipt verified | Pass |
| Text cases | `node .cache/public-languages.mjs` | 0 | multilingual 8 / 8 | Pass |
| Hosted UI | `node scripts/evaluator_audit.mjs` | 0 | View checks 40 issues [] errors [] | Pass |
| Owner access | Local FastAPI TestClient with disposable SQLite and a test relay | 0 | Owner HTTP 401/200, voice input validation 422, ambiguity guard verified. Owner WebSocket 1008 without credentials, accepted with credentials and session, local test relay | Pass locally |
| Opt-in cases | Provider command below | 0 | 24 passed, 25 warnings in 108.83s (0:01:48) | Pass |
| PostgreSQL | `.\.venv\Scripts\python.exe scripts/postgres_audit.py --deployment-smoke --psycopg` | 0 | 8 passed, 1 warning in 13.04s. PostgreSQL restart preserved the committed order, payment and reservations. | Pass |
| Backend | Isolated suite below | 0 | 332 passed, 32 skipped, 1 warning in 345.65s (0:05:45) | Pass |
| Chromium | `npm.cmd run browser` | 0 | 63 passed (8.5m) | Pass |
| Review regression | `npm.cmd run browser -- tests/browser/orders.spec.ts tests/browser/conversations.spec.ts --output .cache/review-final` | 0 | 10 passed (1.1m) | Pass |
| Build | `npm.cmd run build` | 0 | ✓ built in 8.37s. Vite flagged the 591.58 kB main bundle. | Pass |
| ESLint | `npm.cmd run lint` | 0 | > eslint src tests/browser | Pass |
| Ruff | `.\.venv\Scripts\python.exe -m ruff check backend tests/backend` | 0 | All checks passed! | Pass |
| Vitest | `npm.cmd test` | 0 | Test Files  3 passed (3). Tests  5 passed (5) | Pass |

The initial browser and lifecycle checks ran on `dpl_GdVFpM2wjxouHnNhLrCoYVPCVUuJ`. The language and contrast walkthrough ran on `dpl_CmNuB9Ex3jtVYQGQ6e87eUZqLVQJ` after the translation changes. The final deployment passed repeat runs of all four hosted scripts. The product and quantity fields now stack in narrow forms. The selected product and price fit at 390, 1024, 1280 and 1440 pixels. The review and conversation suite initially timed out on the first navigation while Vite was compiling. Its separate rerun completed successfully.

The lifecycle exercised set, add, subtract, replace, remove, quantity change and pickup change. Each draft required a saved review before approval. Replays returned the same order. An untrusted summary was replaced with the validated basket summary. A ₹30 manual claim left ₹80 due until verified. The signed ₹50 simulated receipt cleared the remainder. Cancellation released unused stock and the ₹80 refund cleared the obligation. Each retry used a fresh fictional workspace and existing records were preserved.

Six text inputs covered English, Hindi, Hinglish, Kannada, Tamil and Telugu. The two ambiguous cases, “Do Yatine brownies” and “kal evening 2 brownies”, required clarification and rejected premature approval. This is a text check. Regional speech accuracy, physical microphone testing and native-speaker validation remain pending authorized recordings. The original “Do Yatine” speech failure remains in the historical evidence.

Run `node scripts/evaluator_audit.mjs` with the path to a local axe-core browser bundle as its first argument. The default path is `.cache/accessibility/node_modules/axe-core/axe.min.js`. Each run creates one sample workspace. The 13 routes were checked at 1440×900, 1024×768 and 390×844, with an additional Intake check. The script decoded all 21 catalogue images, checked visible controls, and observed browser and HTTP errors. Axe found no contrast violations on Intake and Orders across the five themes. Each interface language returned one pending order for the localized question. Screenshots and raw results are in the ignored `.cache/hosted-screens` folder.

## Why 24 tests were skipped

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs -p no:cacheprovider --basetemp .cache\provider-skip-review tests/backend/test_live_provider.py tests/backend/test_conversation_evaluation.py
```

```text
SKIPPED [14] tests\backend\test_live_provider.py:85: Live provider calls require explicit opt-in
SKIPPED [10] tests\backend\test_conversation_evaluation.py:48: Conversation evaluation requires explicit opt-in
24 skipped, 1 warning in 5.01s
```

The separate SQLite suite skips the same 24 provider cases and eight PostgreSQL cases. All 32 ran separately. The 14 pickup cases cover seven fictional prompts with Gemini and Groq tested independently. The ten conversation cases cover orders, changes, missing fields, enquiries, cancellation and payment claims. Both opt-in flags were enabled in the separate run. Its XML recorded 24 tests, zero skipped, zero failures and zero errors. The warnings concerned the test client's HTTP library and JUnit property compatibility.

## Prior Preview writes and remediation

The earlier full backend command loaded the project dotenv file, which selected Neon Preview. The PostgreSQL fixture accepted any PostgreSQL dialect. A read-only query found 16 fictional test workspaces matching its customer and message signatures in the two prior run windows. The records were retained. The fixture now requires the test environment, loopback host and isolated audit role. The isolated SQLite run uses an explicit disposable database. Two initial runs failed the hosted settings test because the test process supplied a migration URL. The test now clears that variable for the valid runtime case and separately asserts that a migration URL is rejected. The separate PostgreSQL runner provisions a temporary cluster and verifies restart persistence.

## Reproduction

The following commands use private configuration from local environment files. The report contains no credentials.

### Evaluator deployment

The evaluator project uses the Vercel production environment for its own stable URL. The CLI used `--skip-domain` and the evaluator alias was assigned only after a successful readiness response. The application’s main Production project was outside this operation.

```powershell
vercel.cmd deploy --project prj_eRwwWTqNcjIW54ssqqFJJmHmXg6V --scope arpit248-3s-projects --environment production --skip-domain --yes --non-interactive --no-wait
vercel.cmd deploy wait dpl_DN5WWX3PXDnMxHcZEd8UJiZht6x4 --scope arpit248-3s-projects --non-interactive
```

```text
✓ Ready in 1s
https://vyaparflow-evaluator-k9d5q6lwy-arpit248-3s-projects.vercel.app
```

### Provider evaluation

```powershell
.\.venv\Scripts\python.exe -c "import os,subprocess,sys
from dotenv import dotenv_values
from pathlib import Path
import tempfile
cfg=dotenv_values('.env')
keys=['GEMINI_API_KEY','GEMINI_MODEL','GROQ_API_KEY','GROQ_MODEL','GROQ_FALLBACK_ENABLED']
assert all(cfg[k] for k in keys)
env={**os.environ,**{k:cfg[k] for k in keys},'APP_ENV':'test','VYAPARFLOW_LIVE_TEST':'1','VYAPARFLOW_CONVERSATION_TEST':'1'}
for k in ['PREVIEW_DATABASE_URL','PRODUCTION_DATABASE_URL','HOSTED_PROFILE','MIGRATION_DATABASE_URL','REQUIRE_PREVIEW','VERCEL_ENV','EVALUATOR_DATABASE_URL']:
 env.pop(k,None)
with tempfile.TemporaryDirectory(dir='.cache') as d:
 env['DATABASE_URL']='sqlite:///'+str(Path(d)/'test.db')
 sys.exit(subprocess.run([sys.executable,'-m','pytest','tests/backend/test_live_provider.py','tests/backend/test_conversation_evaluation.py','-q','-p','no:cacheprovider','--basetemp','.cache/provider-live','--junitxml=.cache/hosted-provider-evaluation.xml','--tb=short'],env=env).returncode)"
```

### Isolated suite

```powershell
.\.venv\Scripts\python.exe -c "import os,subprocess,sys,tempfile
from pathlib import Path
with tempfile.TemporaryDirectory(dir='.cache') as d:
 url='sqlite:///'+str(Path(d)/'test.db')
 env={**os.environ,'APP_ENV':'test','DATABASE_URL':url,'MIGRATION_DATABASE_URL':url}
 for k in ['PREVIEW_DATABASE_URL','PRODUCTION_DATABASE_URL','HOSTED_PROFILE','REQUIRE_PREVIEW','VERCEL_ENV','EVALUATOR_DATABASE_URL']:
  env.pop(k,None)
 sys.exit(subprocess.run([sys.executable,'-m','pytest','tests/backend','-q','-rs','--tb=short','-p','no:cacheprovider','--basetemp','.cache/pytest-isolated-verified'],env=env).returncode)"
```

### Final browser evidence

```text
Anonymous Chromium, evaluator profile, catalogue 21
Evaluator WebSocket rejected
AI create brownie 2 2030-05-07T17:00 New order. 2 × Classic brownie. Pickup 07 May 2030
Review product, available width, text width, page width 390 Classic brownie · ₹80 245 158 390
Review product, available width, text width, page width 1024 Classic brownie · ₹80 178 158 1024
Review product, available width, text width, page width 1280 Classic brownie · ₹80 268 158 1280
Review product, available width, text width, page width 1440 Classic brownie · ₹80 325 158 1440
Independent browser sessions, text questions, AI review, isolation and reload verified
persisted cancellation and refund, browser errors []
Conversation history 8 messages
Order history 11 rows
multilingual 8 / 8
Views 1440 900 13
Views 1024 768 13
Views 390 844 13
Saffron Patisserie contrast findings []
Berry Velvet contrast findings []
Emerald Bazaar contrast findings []
Royal Peacock contrast findings []
Midnight Ganache contrast findings []
hi pending rows 1
kn pending rows 1
ta pending rows 1
te pending rows 1
en pending rows 1
View checks 40 issues [] errors []
```

### Evaluator database inspection

```powershell
.\.venv\Scripts\python.exe -c "from dotenv import dotenv_values
from sqlalchemy.engine import make_url
import psycopg
from psycopg import sql
s=dotenv_values('.cache/hosted-evaluator/.env')
u=make_url(s['EVALUATOR_DATABASE_URL'])
assert u.username=='vf_evaluator_app' and u.database=='vf_evaluator' and u.host.startswith('ep-lingering-dew-br1xzuku-pooler.') and u.host.endswith('.neon.tech')
assert u.host.replace('-pooler.','.')==make_url(dotenv_values('.env')['PRODUCTION_DATABASE_URL']).host.replace('-pooler.','.')
with psycopg.connect(host=u.host,dbname=u.database,user=u.username,password=u.password,sslmode='require',channel_binding='require',connect_timeout=10) as c:
 c.execute('SET TRANSACTION READ ONLY')
 print(c.execute('select current_database(),current_user,current_setting(%s,true),current_setting(%s)',('neon.branch_id','transaction_read_only')).fetchone())
 assert c.execute('select current_setting(%s,true)',('neon.branch_id',)).fetchone()[0]=='br-mute-sound-br5qazcw'
 names=[r[0] for r in c.execute('select tablename from pg_tables where schemaname=%s order by 1',('public',))]
 print('Tables',names)
 if 'alembic_version' in names: print('Revision',c.execute('select version_num from alembic_version').fetchall())
 print('Permissions',c.execute('select has_database_privilege(current_user,%s,%s),has_database_privilege(%s,current_database(),%s),has_schema_privilege(current_user,%s,%s)',('neondb','CONNECT','vf_production_app','CONNECT','public','CREATE')).fetchone())
 for t in names:
  print(t,c.execute(sql.SQL('select count(*) from {}').format(sql.Identifier(t))).fetchone()[0],c.execute('select has_table_privilege(current_user,%s,%s)',(t,'INSERT,UPDATE,DELETE')).fetchone()[0])"
```
