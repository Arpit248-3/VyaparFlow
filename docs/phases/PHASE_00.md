# Phase 0 · Local foundation

**PASS · 31 December 2026**. The original preflight is retained locally for historical context. The independent project was authorized locally. No Git commands or publishing operations were performed after authorization.

## Scope and implementation

The mandatory foundation includes locked installations, local frontend and API startup, database connection and migrations, readiness, safe errors, logging, tests, documentation and workspace isolation. Optional PostgreSQL verification is deferred to the transactional phase. External deployment is deferred.

Added package.json, package-lock.json, pyproject.toml, uv.lock, .env.example, .gitignore, .npmrc, index.html, tsconfig.json, vite.config.ts, eslint.config.js, playwright.config.ts, scripts/browser.mjs, src/, backend/, migrations/, alembic.ini, tests/, README.md, CHANGELOG.md and docs/. See [tools](../TOOLS.md). React uses a same-origin proxy to FastAPI. SQLite is the local database. Alembic 0001 creates workspace identity and settings. API logs omit bodies and database parameters.

## Exit evidence

- Clean isolated install from copied manifests and locks in .cache/clean. `npm.cmd ci --offline --no-audit --prefix .cache/clean --cache .cache/npm` installed 167 packages. `uv sync --project .cache/clean --locked --offline --cache-dir .cache/uv --link-mode copy --no-progress` installed 34 packages. The first npm attempt lacked copied manifests. Copying them resolved EUSAGE. The default npm cache failed with EPERM and was moved to .cache/npm.
- `.venv/Scripts/python.exe -m alembic upgrade head` succeeded. `.venv/Scripts/python.exe -m alembic check` found no pending operations. Pytest verified repeat upgrade, downgrade and 503 on unavailable or unmigrated DB.
- `.venv/Scripts/python.exe -m pytest -q` passed 4 tests with a Starlette httpx deprecation warning. `npm.cmd test` passed 3. `npm.cmd run lint`, `.venv/Scripts/python.exe -m ruff check backend tests/backend migrations` and `npm.cmd run build` passed. Ruff initially flagged import ordering and the HTTP error boundary. Imports were sorted and the intentional redaction boundary documented.
- Manual HTTP checks returned ok on port 8000 and ready through 5173. The first five-second proxy check timed out. The retest with curl succeeded.
- `npm.cmd run browser` passed 7/7, exit 0, including 320, 360, 390, 768, 1024 and 1440 px and keyboard retry. The first run hit Windows policy error 4551 on the generated launcher. Python module startup resolved it. An early cold-load timeout at 320 px passed on retest with a 60-second test budget. Windows teardown hung after successful assertions. Direct child process management in scripts/browser.mjs resolved the CLI exit.
- The source and bundle scan found no database URL, provider key or app secret markers. Only .env.example existed. All new files were under the authorized root. No project credentials were used.

Local services were exercised by Playwright. No remote or deployment is required. PostgreSQL concurrency and AI evaluation remain pending. Phase 1 authorized.
