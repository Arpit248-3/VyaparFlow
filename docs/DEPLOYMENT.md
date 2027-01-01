# Protected preview deployment

## Public release prerequisites · pending

The local freeze verified the application controls. The following steps require a separately authorized environment. Complete them before opening public access.

1. **Expired data.** The server expires demo sessions after seven days. Add a scheduled maintenance job with a separate restricted database role. Define a retention period and identify only explicitly designated demo workspaces past that period with every session expired. The current schema has no demo marker, so use a dedicated demo database or add explicit tracking first. Dry-run the selection, verify a backup and restore, then delete dependent rows and the workspace in bounded transactions. Recheck eligibility under a lock. Test active, expired and unrelated records together. Record counts without customer content.
2. **Trusted addresses.** The API uses the ASGI peer address. Verify that two independent clients receive distinct buckets and a forged forwarding header cannot change the bucket. If the runtime sees only a shared proxy, configure a trusted ingress or implement a verified platform address adapter before relying on client limits. [Vercel request headers](https://vercel.com/docs/headers/request-headers)
3. **Edge limits.** Configure firewall rules for `/api/` and stricter rules for `/api/demo/sessions`, `/api/messages` and `/api/voice/transcribe`. Start with ceilings of 120 requests per minute and ten session creations per hour per client. Validate burst behavior, request size enforcement, health probes and 429 recovery on the protected preview. Regional edge limits complement the database-wide daily budget. [Vercel WAF rate limiting](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting)
4. **Provider quotas.** Set account quotas, spending alerts and approved caps for Gemini and optional Groq. Calculate limits from the approved spend, token usage and audio volume. The app reserves three attempts per message and up to two per clip, with 12 units per bakery per minute and 600 shared units per UTC day. Confirm provider restrictions and fallback behavior on the preview.
5. **Hosted database and Vercel.** Use an isolated Neon preview branch, direct migration credentials and a separate pooled runtime role. Apply 0007 and grant access to request_budgets. Protect the Vercel preview before the first deployment, set production mode, scope server secrets to the preview and verify the single-origin frontend and API. Follow the detailed procedure below.
6. **Hosted smoke.** Run the smoke against the exact protected HTTPS origin. Record revision, date, origin, response headers, secure session, isolation, replay, payment reconciliation and restart or refresh persistence. Validate the public safeguards separately. Require explicit approval before publication.

VyaparFlow is an independent local project. The Vercel configuration and Neon migration tooling are ready for a protected preview. The connected Vercel scope returned no VyaparFlow project. GH and Vercel setup, Neon provisioning and remote smoke testing require authorization and a designated target.

## Architecture and local validation

One Vercel FastAPI project builds Vite with `npm ci && npm run build`. The entrypoint is `backend.vercel:app`, which mounts the built `dist` after the FastAPI routes. The browser and API share one origin. FastAPI handles `/api/*` and requires PostgreSQL in production. The runtime uses the Neon pooler without creating a separate SQLAlchemy pool inside each function instance. Apply migrations independently through a direct connection. Vercel supports this Python 3.12 ASGI entrypoint and serving static FastAPI assets. [FastAPI deployment](https://vercel.com/docs/frameworks/backend/fastapi), [Python runtime](https://vercel.com/docs/functions/runtimes/python), [Neon pooling](https://neon.com/docs/connect/connection-pooling)

The app bounds decoded audio to 1 MiB and uses a JSON request. That request fits the documented default Vercel Function body limit. PostgreSQL handles session, order, stock and payment persistence. The function keeps audio in request memory. [Vercel Function limits](https://vercel.com/docs/functions/limitations)

```powershell
npm.cmd run build
.venv/Scripts/python.exe scripts/postgres_audit.py --deployment-smoke
.venv/Scripts/python.exe scripts/release_audit.py
```

The first audit starts a disposable loopback cluster and exercises the actual production entrypoint with built assets. Pass `--psycopg` to repeat it with the intended hosted driver. Both drivers passed locally. The release audit calculates the candidate tracked files using a temporary Git directory and scans them and the build in memory. Hosted runtime, HTTPS behavior, CDN headers, Neon TLS and pooler behavior require the deployed smoke.

## 1. Create the independent GitHub repository

After authorization, create an empty private repository named `VyaparFlow` in the approved GitHub owner account. Clone it outside the Desktop workspace, which shares an unrelated parent Git directory. Replace the owner and clone destination below. [GitHub CLI repository creation](https://cli.github.com/manual/gh_repo_create)

```powershell
$vfOwner = 'APPROVED_GITHUB_OWNER'
$vfSource = (Get-Location).Path
$vfClone = Join-Path $env:USERPROFILE 'source/VyaparFlow-release'
gh repo create "$vfOwner/VyaparFlow" --private
gh repo clone "$vfOwner/VyaparFlow" $vfClone
Set-Location -LiteralPath $vfClone
$vfPaths = '.env.example','.gitignore','.npmrc','.vercelignore','CHANGELOG.md','README.md',
  'alembic.ini','eslint.config.js','index.html','package-lock.json','package.json',
  'playwright.config.ts','pyproject.toml','tsconfig.json','uv.lock','vercel.json','vite.config.ts',
  'backend','docs','migrations','scripts','src','tests'
foreach ($vfPath in $vfPaths) {
  Copy-Item -LiteralPath (Join-Path $vfSource $vfPath) -Destination $vfClone -Recurse
}
git status --short
& "$vfSource/.venv/Scripts/python.exe" scripts/release_audit.py
git add -- .
git diff --cached --check
git diff --cached --stat
git commit -m "Add the VyaparFlow local release candidate"
git branch -M main
git push -u origin main
```

Review the file list before staging and the staged diff before committing. Keep workspace databases, credentials, provider caches, generated build directories and the planning folder in the local workspace.

Prepare the migration and browser smoke runner from the authorized clone.

```powershell
uv sync --locked --cache-dir .cache/uv --link-mode copy
npm.cmd ci
npx.cmd playwright install chromium
```

## 2. Provision an isolated Neon preview database

1. In the approved Neon organization, create a dedicated VyaparFlow project using the authorized plan. Pick a region near the Vercel function region. Create a `preview` branch from its empty initial branch. Create `vyaparflow_preview` on that branch. Verify the project, branch, compute endpoint and database in the Connect dialog. [Neon branching](https://neon.com/docs/introduction/branching)
2. Connect as the preview database owner to the **direct** endpoint with `psql`. Set `PGHOST`, `PGDATABASE`, `PGUSER`, `PGSSLMODE=require` and `PGCHANNELBINDING=require` in the migration terminal. Use `psql -W` for the owner password. Check `\conninfo` before executing any setup. Create the runtime role through SQL so that it starts without Neon console role privileges. Set its password at the masked psql prompt. [Neon role management](https://neon.com/docs/manage/roles)

```sql
CREATE ROLE vyaparflow_runtime LOGIN;
\password vyaparflow_runtime
```

3. Prepare two URLs with `postgresql+psycopg://` and the Neon-provided TLS and channel binding parameters. `DATABASE_URL` uses `vyaparflow_runtime` on the pooled host ending in `-pooler`. `MIGRATION_DATABASE_URL` uses the owner on the paired direct host. Keep the direct URL in the migration runner. SQLAlchemy 2.0 needs the explicit Psycopg driver in the URL. [Neon SQLAlchemy setup](https://neon.com/docs/guides/sqlalchemy)
4. In PowerShell, inject both URLs privately from your secret store or enter them at masked prompts. Supply the recorded preview branch’s **direct** hostname and database explicitly. Run the check before the apply command. The script confirms the host pair, database, TLS settings and separate roles before invoking Alembic.

```powershell
$vfRuntime = Read-Host 'Preview pooled runtime URL' -AsSecureString
$vfMigration = Read-Host 'Preview direct migration URL' -AsSecureString
$env:DATABASE_URL = [pscredential]::new('url', $vfRuntime).GetNetworkCredential().Password
$env:MIGRATION_DATABASE_URL = [pscredential]::new('url', $vfMigration).GetNetworkCredential().Password
$vfDirectHost = 'AUTHORIZED_DIRECT_HOST'
try {
  .venv/Scripts/python.exe scripts/neon_preview.py --direct-host $vfDirectHost --database vyaparflow_preview
  if ($LASTEXITCODE -ne 0) { throw 'Preview URL check failed' }
  .venv/Scripts/python.exe scripts/neon_preview.py --direct-host $vfDirectHost --database vyaparflow_preview --apply
  if ($LASTEXITCODE -ne 0) { throw 'Preview migration failed' }
} finally {
  Remove-Item Env:DATABASE_URL,Env:MIGRATION_DATABASE_URL -ErrorAction SilentlyContinue
}
```

The apply step executes `alembic upgrade head`, `alembic current` and `alembic check`. Expect revision `0007 (head)`. Grant the runtime role the necessary privileges from the direct connection after migrations. Repeat for newly added tables when the schema changes.

```sql
GRANT CONNECT ON DATABASE vyaparflow_preview TO vyaparflow_runtime;
GRANT USAGE ON SCHEMA public TO vyaparflow_runtime;
GRANT SELECT ON public.alembic_version TO vyaparflow_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON
  public.workspaces, public.owner_sessions, public.products, public.proposals,
  public.orders, public.threads, public.payments, public.refunds,
  public.ingredients, public.recipes, public.reservations, public.actions,
  public.turns, public.request_budgets TO vyaparflow_runtime;
```

## 3. Set up Vercel and deploy the protected preview

1. In the approved clone, create a Vercel project in the approved team and link that clone. Configure the project root as the repository root and the framework preset as FastAPI. Inspect project identity before applying any setting. Leave automatic Git deployments disconnected until preview validation.

```powershell
$vfTeam = 'APPROVED_VERCEL_TEAM'
vercel project create vyaparflow --scope $vfTeam
vercel link --project vyaparflow --scope $vfTeam
vercel project inspect vyaparflow --scope $vfTeam
```

2. Enable Vercel Authentication for previews in **Settings → Deployment Protection**. Verify it is enabled before submitting a build. An automation bypass, if your team uses one, belongs in the smoke runner’s secret store. [Deployment protection](https://vercel.com/docs/deployment-protection), [Automation bypass](https://vercel.com/docs/deployment-protection/methods-to-bypass-deployment-protection/protection-bypass-automation)
3. In **Settings → Environment Variables**, scope the values below to **Preview**. Set provider credentials through secrets. Preview deployment requires the dedicated pooled URL. [Vercel environment scopes](https://vercel.com/docs/environment-variables)

|Variable|Preview setting|
|---|---|
|`APP_ENV`|Required. `production` enforces PostgreSQL and secure owner cookies.|
|`DATABASE_URL`|Required secret. The pooled Neon preview URL for `vyaparflow_runtime`.|
|`MIGRATION_DATABASE_URL`|Migration runner only. The direct owner URL stays outside Vercel.|
|`GEMINI_API_KEY`|Optional server secret. Start without it for the initial smoke and configure it if live preview AI is approved.|
|`GEMINI_MODEL`|Optional override. Default `gemini-3.5-flash-lite`.|
|`GROQ_FALLBACK_ENABLED`|Default `false`. Enable only when approved.|
|`GROQ_API_KEY`|Optional server secret when fallback is enabled.|
|`GROQ_MODEL`|Optional override. Default `openai/gpt-oss-20b`.|
|`VERCEL_AUTOMATION_BYPASS_SECRET`|Optional smoke runner secret. The script sends it as an HTTPS header to the selected origin.|

4. Deploy only to Preview after the migration and protection checks. Run the smoke against the returned preview origin. It creates isolated fictional workspaces and checks API readiness, headers, secure cookies, approval replay, a revision, simulated payment reconciliation and refresh persistence.

```powershell
vercel deploy --environment=preview --scope $vfTeam
node scripts/deployment_smoke.mjs 'https://AUTHORIZED_PREVIEW_URL'
```

5. Record the commit, deployment URL and actual smoke outcomes. Run the [physical-phone and owner checklist](MANUAL_VERIFICATION.md), including microphone permission, keyboard and narrow layouts. Public promotion remains a separate decision. The protected preview does not replace the release requirements for public rate limiting and demo data cleanup.
