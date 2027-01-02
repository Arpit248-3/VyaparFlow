// Runs against an explicitly selected preview using isolated fictional workspaces.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { chromium } from 'playwright'

if (!process.argv[2]) throw new Error('Usage: node scripts/deployment_smoke.mjs <approved-preview-origin>')
const target = new URL(process.argv[2])
const loopback = ['127.0.0.1', 'localhost'].includes(target.hostname)
if ((!loopback && target.protocol !== 'https:') || (loopback && !['http:', 'https:'].includes(target.protocol))
  || target.username || target.password || target.pathname !== '/' || target.search || target.hash) {
  throw new Error('Supply an approved HTTPS preview origin or a loopback origin.')
}

const bypass = loopback ? undefined : process.env.VERCEL_AUTOMATION_BYPASS_SECRET
const protection = bypass ? { 'x-vercel-protection-bypass': bypass } : {}
const headers = { ...protection, 'X-VyaparFlow': '1' }
const browser = await chromium.launch()

async function api(context, path, status, method = 'GET', data) {
  const response = await context.request.fetch(new URL(path, target).href, {
    method, data, headers, maxRedirects: 0, timeout: 30_000,
  })
  assert.equal(response.status(), status, `${method} ${path}`)
  assert.match(response.headers()['content-type'] ?? '', /^application\/json/)
  return response.json()
}

try {
  const owner = await browser.newContext({ viewport: { width: 390, height: 850 } })
  const visitor = await browser.newContext()
  await owner.route('**/*', route =>
    new URL(route.request().url()).origin === target.origin ? route.continue() : route.abort()
  )
  if (bypass) {
    await owner.request.get(new URL('/api/health', target).href, {
      headers: { ...protection, 'x-vercel-set-bypass-cookie': 'true' }, maxRedirects: 0,
    })
  }
  assert.equal((await api(owner, '/api/health', 200)).status, 'ok')
  assert.equal((await api(owner, '/api/ready', 200)).status, 'ready')
  await api(visitor, '/api/bakery', 401)

  const page = await owner.newPage()
  if (loopback) {
    // The local ASGI entrypoint runs without the hosting layer's response headers.
    const config = JSON.parse(readFileSync(new URL('../vercel.json', import.meta.url), 'utf8'))
    const rules = config.headers.find(rule => rule.source === '/(.*)').headers
    await page.route(target.href, async route => {
      const response = await route.fetch()
      const headers = response.headers()
      for (const { key, value } of rules) headers[key.toLowerCase()] = value
      await route.fulfill({ response, headers })
    })
  }
  const violations = []
  page.on('console', message => {
    if (message.type() === 'error' && /content security policy/i.test(message.text())) {
      violations.push(message.text())
    }
  })
  const home = await page.goto(target.href)
  assert.equal(home?.status(), 200)
  const homeHeaders = home.headers()
  assert.match(homeHeaders['content-security-policy'] ?? '', /frame-ancestors 'none'/)
  assert.match(homeHeaders['permissions-policy'] ?? '', /microphone=\(self\)/)
  const icon = new URL(await page.locator('link[rel="icon"]').getAttribute('href'), target)
  assert.equal(icon.origin, target.origin)
  const asset = await owner.request.get(icon.href, { headers: protection, maxRedirects: 0 })
  assert.equal(asset.status(), 200)
  assert.match(asset.headers()['content-type'] ?? '', /^image\/svg\+xml/)
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
  await page.getByRole('heading', { name: 'New order' }).waitFor()
  const cookie = (await owner.cookies()).find(item => item.name === 'vf_session')
  assert.ok(cookie?.httpOnly && cookie.secure && cookie.sameSite === 'Strict', 'Production session cookie flags')
  const initial = await api(owner, '/api/bakery', 200)
  assert.equal(initial.can_reset, false)
  const date = new Date(initial.day.date + 'T12:00:00Z')
  date.setUTCDate(date.getUTCDate() + 1)
  const day = date.toISOString().slice(0, 10)
  const customer = 'Preview smoke sample'
  const initialMessage = await api(owner, '/api/messages', 201, 'POST', {
    customer, source: 'Fictional sample cake for pickup.', import_key: 'preview-intake',
  })
  const proposal = '/api/proposals/' + initialMessage.id
  const edit = { sku: 'cake-1', quantity: 1, pickup: day + 'T17:00', notes: 'Sample inscription' }
  const saved = await api(owner, proposal, 200, 'PATCH', { ...edit, version: initialMessage.version })
  assert.equal(saved.total_paise, 80000)
  const decision = { action: 'approve', version: saved.version }
  const order = await api(owner, proposal + '/decision', 200, 'POST', decision)
  assert.deepEqual(await api(owner, proposal + '/decision', 200, 'POST', decision), order)

  const followup = await api(owner, '/api/messages', 201, 'POST', {
    customer, source: 'Fictional follow-up to change pickup.', thread_id: initialMessage.thread_id,
    import_key: 'preview-followup',
  })
  const change = '/api/proposals/' + followup.id
  const updated = await api(owner, change, 200, 'PATCH', {
    ...edit, pickup: day + 'T18:00', version: followup.version, target_id: order.id,
  })
  const amended = await api(owner, change + '/decision', 200, 'POST', {
    action: 'approve', version: updated.version,
  })
  assert.equal(amended.id, order.id)
  assert.equal(amended.revision, order.revision + 1)
  assert.equal(amended.notes, edit.notes)

  const claims = '/api/orders/' + amended.id + '/claims'
  const claim = await api(owner, claims, 201, 'POST', {
    amount_paise: 30000, reference: 'preview-smoke-300', request_key: 'preview-claim',
  })
  const duePath = '/api/day?business_date=' + day
  assert.equal((await api(owner, duePath, 200)).outstanding_paise, 80000)
  await api(owner, claims + '/' + claim.id + '/decision', 200, 'POST', {
    action: 'verify', revision: amended.revision, request_key: 'preview-verify',
  })
  const reconciled = await api(owner, duePath, 200)
  assert.equal(reconciled.due_paise, 80000)
  assert.equal(reconciled.outstanding_paise, 50000)
  assert.equal((await api(owner, '/api/day', 200)).verified_paise, 30000)

  await api(visitor, '/api/demo/sessions', 201, 'POST', {})
  assert.deepEqual((await api(visitor, '/api/bakery', 200)).orders, [])
  await page.reload()
  await page.getByRole('heading', { name: /Preview smoke sample/ }).waitFor()
  const persisted = await api(owner, '/api/bakery', 200)
  assert.equal(persisted.orders.length, 1)
  assert.equal(persisted.orders[0].pickup, day + 'T18:00')
  assert.deepEqual(violations, [])
  console.log('Same-origin favicon loaded under CSP and production reset disabled.')
  console.log('Smoke passed: readiness, secure session, approval replay, revision, mock receipt, reconciliation and isolation.')
} finally {
  await browser.close()
}
