import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { chromium } from 'playwright'

// This run creates one fictional sample week. It never uses a browser profile or bypass token.
const origin = 'https://vyaparflow-evaluator.vercel.app'
const output = '.cache/hosted-screens'
const routes = [
  'today-overview', 'intake', 'inbox', 'orders', 'stock-overview', 'approvals',
  'catalogue', 'kitchen', 'customers', 'payments', 'reports', 'lab', 'settings',
]
const views = [[1440, 900], [1024, 768], [390, 844]]
const themes = ['Saffron Patisserie', 'Berry Velvet', 'Emerald Bazaar', 'Royal Peacock', 'Midnight Ganache']
const results = []
const errors = []
const axe = readFileSync(process.argv[2] ?? '.cache/accessibility/node_modules/axe-core/axe.min.js', 'utf8')
mkdirSync(output, { recursive: true })
const browser = await chromium.launch()

async function inspect(page, route, width) {
  await page.evaluate(id => { location.hash = id }, route)
  const target = page.locator('#' + route + ':visible').first()
  await target.waitFor()
  await target.scrollIntoViewIfNeeded()
  await page.evaluate(() => document.fonts.ready)
  if (route === 'catalogue') {
    const images = await page.locator('.catalogue-list img').all()
    assert.equal(images.length, 21)
    for (const image of images) {
      await image.scrollIntoViewIfNeeded()
      await image.evaluate(element => element.decode())
    }
    await target.scrollIntoViewIfNeeded()
  }
  const measurements = await page.evaluate(() => ({
    pageWidth: document.documentElement.scrollWidth,
    clipped: [...document.querySelectorAll('button,summary,a')]
      .filter(element => element.offsetWidth && element.scrollWidth > element.clientWidth + 3)
      .map(element => element.innerText.slice(0, 40)),
    broken: [...document.images].filter(image => image.offsetWidth && image.complete && !image.naturalWidth).length,
  }))
  results.push({ route, width, ...measurements })
  if (['intake', 'orders', 'catalogue'].includes(route)) {
    await page.screenshot({ path: output + '/' + route + '-' + width + '.png', animations: 'disabled' })
  }
}

try {
  const context = await browser.newContext({ baseURL: origin, reducedMotion: 'reduce' })
  const page = await context.newPage()
  const home = await page.goto(origin)
  assert.equal(home.status(), 200)
  assert.equal(home.url(), origin + '/')
  assert.equal(home.request().redirectedFrom(), null)
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  await page.locator('.workspace').waitFor()
  const data = await context.request.get('/api/bakery')
  assert.equal(data.status(), 200)
  const bakery = await data.json()
  assert.equal(bakery.evaluator, true)
  assert.equal(bakery.can_reset, false)
  assert.equal(await page.locator('.voice-panel').count(), 0)
  page.on('console', message => {
    if (message.type() === 'error') errors.push(message.text().slice(0, 120))
  })
  page.on('pageerror', error => errors.push(error.message))
  page.on('response', response => {
    if (response.status() >= 400) errors.push([response.status(), new URL(response.url()).pathname])
  })
  for (const [width, height] of views) {
    await page.setViewportSize({ width, height })
    for (const route of routes) await inspect(page, route, width)
    console.log('Views', width, height, routes.length)
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  await inspect(page, 'intake', 1440)
  await page.evaluate(axe)
  for (const theme of themes) {
    await page.getByRole('button', { name: theme + ' swatch' }).click()
    const issues = await page.evaluate(async () => {
      const scan = await window.axe.run({ include: [['.intake'], ['.orders-band']] }, { runOnly: ['color-contrast'] })
      return scan.violations.flatMap(rule => rule.nodes.map(node => node.target))
    })
    console.log(theme, 'contrast findings', JSON.stringify(issues))
    if (issues.length) errors.push([theme, issues])
  }
  const question = page.locator('.questions-band input')
  await page.locator('.questions-band summary').click()
  for (const language of ['hi', 'kn', 'ta', 'te', 'en']) {
    await page.locator('.language-picker select').selectOption(language)
    await page.locator('html[lang="' + language + '"]').waitFor()
    await question.fill(await question.getAttribute('placeholder'))
    const response = page.waitForResponse(result => result.url().endsWith('/api/questions'))
    await page.locator('.questions-band form button').click()
    const data = await (await response).json()
    assert.equal(data.kind, 'pending')
    assert.equal(data.rows.length, 1)
    console.log(language, 'pending rows', data.rows.length)
  }
} finally {
  await browser.close()
  writeFileSync(output + '/audit.json', JSON.stringify({ results, errors }, null, 2))
}
const issues = results.filter(row => row.pageWidth > row.width || row.clipped.length || row.broken)
console.log('View checks', results.length, 'issues', JSON.stringify(issues), 'errors', JSON.stringify(errors))
assert.equal(results.length, views.length * routes.length + 1)
assert.deepEqual(issues, [])
assert.deepEqual(errors, [])
