import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { setTimeout as delay } from 'node:timers/promises'
import { mkdirSync, mkdtempSync } from 'node:fs'
import { createServer as reserveServer } from 'node:net'
import { basename, join } from 'node:path'
import { createServer as createViteServer } from 'vite'

const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
let backend
let frontend
mkdirSync('.cache', { recursive: true })
const directory = mkdtempSync(join('.cache', 'browser-'))
const environment = {
  ...process.env,
  APP_ENV: 'test',
  DATABASE_URL: 'sqlite:///' + join(directory, 'test.db'),
  MIGRATION_DATABASE_URL: 'sqlite:///' + join(directory, 'test.db'),
  GEMINI_API_KEY: '',
  GROQ_API_KEY: '',
  WISPR_FLOW_API_KEY: '',
  SPEECH_PROVIDER: 'auto',
  GROQ_FALLBACK_ENABLED: 'false',
}
for (const key of ['PREVIEW_DATABASE_URL', 'PRODUCTION_DATABASE_URL', 'EVALUATOR_DATABASE_URL',
  'HOSTED_PROFILE', 'OWNER_ACCESS_PASSWORD', 'REQUIRE_PREVIEW', 'VERCEL_ENV']) {
  delete environment[key]
}

async function loopbackPort() {
  const socket = reserveServer()
  socket.listen({ host: '127.0.0.1', port: 0, exclusive: true })
  await once(socket, 'listening')
  const { port } = socket.address()
  await new Promise((resolve, reject) => socket.close(error => error ? reject(error) : resolve()))
  return port
}

async function waitForApi(url) {
  const deadline = Date.now() + 60_000
  while (Date.now() < deadline) {
    if (backend.exitCode !== null) throw new Error('Test API exited early')
    const response = await fetch(url, { signal: AbortSignal.timeout(2000) }).catch(() => null)
    if (response?.ok && backend.exitCode === null) return
    await delay(300)
  }
  throw new Error(`Test server unavailable at ${url}`)
}

try {
  const migration = spawn(python, ['-m', 'alembic', 'upgrade', 'head'], { env: environment, stdio: 'inherit' })
  const [migrationCode] = await once(migration, 'exit')
  if (migrationCode !== 0) throw new Error('Browser database migration failed')
  const apiPort = await loopbackPort()
  const api = 'http://127.0.0.1:' + apiPort
  backend = spawn(python, ['-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1',
    '--port', String(apiPort), '--no-access-log'], { stdio: 'inherit', env: environment })
  await waitForApi(api + '/api/ready')
  frontend = await createViteServer({
    server: {
      host: '127.0.0.1', port: await loopbackPort(), strictPort: true,
      proxy: { '/api': { target: api, ws: true } },
    },
    cacheDir: join('node_modules', '.vite', basename(directory)),
  })
  await frontend.listen()
  // Finish the initial module crawl before starting Playwright's test timers.
  await frontend.transformRequest('/src/main.tsx')
  await frontend.waitForRequestsIdle()
  const origin = 'http://127.0.0.1:' + frontend.httpServer.address().port
  const tests = spawn(process.execPath, ['node_modules/@playwright/test/cli.js', 'test', ...process.argv.slice(2)], {
    stdio: 'inherit', env: { ...process.env, VYAPARFLOW_TEST_ORIGIN: origin },
  })
  const [code] = await once(tests, 'exit')
  process.exitCode = code ?? 1
} finally {
  backend?.kill()
  await frontend?.close()
}
