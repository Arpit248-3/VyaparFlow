// Synthetic speech only. Never use the physical microphone in this probe.
import { chromium } from 'playwright'
import { createServer } from 'node:http'
import { basename, join, resolve } from 'node:path'
import { once } from 'node:events'
import { mkdtempSync, statSync } from 'node:fs'
import { spawn } from 'node:child_process'
import { setTimeout as delay } from 'node:timers/promises'

const audio = resolve('.cache/voice-test.wav')
if (statSync(audio).size < 1000) throw new Error('Missing synthetic test audio')
const launch = {
  channel: process.argv.includes('--chrome') ? 'chrome' : undefined,
  args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--use-file-for-fake-audio-capture=' + audio],
}

if (process.argv.includes('--gemini') || process.argv.includes('--whisper')) {
  await auditProvider(process.argv.includes('--whisper') ? 'whisper' : 'gemini')
} else {
  await auditBrowserSpeech()
}

async function auditBrowserSpeech() {
  const server = createServer((_, response) => {
    response.writeHead(200, { 'Content-Type': 'text/html' })
    response.end('<button>Start test</button>')
  })
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  let browser
  try {
    browser = await chromium.launch(launch)
    const page = await browser.newPage()
    await page.goto('http://127.0.0.1:' + server.address().port)
    await page.evaluate(() => {
      const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition
      if (!Recognition) {
        window.voiceAudit = Promise.resolve({ status: 'unsupported' })
        return
      }
      const speech = new Recognition()
      speech.lang = 'en-IN'
      window.voiceAudit = new Promise(resolve => {
        document.querySelector('button').onclick = () => {
          const timer = setTimeout(() => {
            resolve({ status: 'timeout' })
            speech.abort()
          }, 18000)
          const finish = result => {
            clearTimeout(timer)
            resolve(result)
          }
          speech.onresult = event => finish({ status: 'recognized', transcript: event.results[0][0].transcript })
          speech.onerror = event => finish({ status: event.error })
          speech.onend = () => finish({ status: 'empty' })
          speech.start()
        }
      })
    })
    await page.getByRole('button', { name: 'Start test' }).click()
    const result = await page.evaluate(() => window.voiceAudit)
    console.log(result)
    if (result.status !== 'recognized') process.exitCode = 1
  } finally {
    await browser?.close()
    server.close()
  }
}

async function auditProvider(provider) {
  const { createServer: createViteServer } = await import('vite')
  const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
  const directory = mkdtempSync(join('.cache', 'voice-audit-'))
  const databaseURL = 'sqlite:///' + join(directory, 'smoke.db').replaceAll('\\', '/')
  const env = {
    ...process.env, APP_ENV: 'test', DATABASE_URL: databaseURL, MIGRATION_DATABASE_URL: databaseURL,
    SPEECH_PROVIDER: provider, GEMINI_SPEECH_FALLBACK: 'false', GROQ_FALLBACK_ENABLED: 'false',
  }
  const migration = spawn(python, ['-m', 'alembic', 'upgrade', 'head'], { env, stdio: 'inherit' })
  if ((await once(migration, 'exit'))[0] !== 0) throw new Error('Voice test database migration failed')
  const backend = spawn(python, ['-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8012', '--no-access-log'], { env, stdio: 'inherit' })
  let frontend
  let browser
  try {
    const api = 'http://127.0.0.1:8012'
    const deadline = Date.now() + 30_000
    for (;;) {
      if (backend.exitCode !== null || Date.now() > deadline) throw new Error('Voice test backend did not start')
      const ready = await fetch(api + '/api/ready', { signal: AbortSignal.timeout(2000) }).catch(() => null)
      if (ready?.ok) break
      await delay(250)
    }
    frontend = await createViteServer({
      cacheDir: join('node_modules', '.vite', basename(directory)),
      server: { host: '127.0.0.1', port: 5172, strictPort: true, proxy: { '/api': api } },
    })
    await frontend.listen()
    browser = await chromium.launch(launch)
    const page = await browser.newPage()
    await page.goto('http://127.0.0.1:5172', { waitUntil: 'domcontentloaded', timeout: 60_000 })
    await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
    const sheet = page.locator('.sheet')
    await sheet.getByText('Voice input', { exact: true }).click()
    await sheet.getByRole('button', { name: 'Record audio' }).click()
    await sheet.getByText('Recording…', { exact: true }).waitFor()
    await delay(4000)
    const [response] = await Promise.all([
      page.waitForResponse(response => response.url().endsWith('/api/voice/transcribe')),
      sheet.getByRole('button', { name: 'Stop recording' }).click(),
    ])
    const payload = await response.json()
    console.log({ status: response.status(), ...payload })
    if (!response.ok() || !/cupcakes?/i.test(payload.transcript)) throw new Error('Expected cupcake transcript')
    const message = sheet.getByRole('textbox', { name: 'Customer message' })
    if (await message.inputValue()) throw new Error('Transcript was applied before review')
    await sheet.getByRole('button', { name: 'Use transcript' }).click()
    if (await message.inputValue() !== payload.transcript) throw new Error('Reviewed transcript was not applied')
    if (await page.locator('article').count()) throw new Error('Voice capture changed the order ledger')
  } finally {
    await browser?.close()
    await frontend?.close()
    backend.kill()
  }
}
