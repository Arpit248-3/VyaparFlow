import { expect, test } from '@playwright/test'
import type { Bakery, Day } from '../../src/bakery'

test('intake and orders share a row on desktop and stack on phones', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  await expect(page.locator('article')).toHaveCount(10)
  for (const width of [1440, 1024, 390]) {
    await page.setViewportSize({ width, height: 844 })
    for (const view of ['today-overview', 'intake']) {
      await page.evaluate(id => { location.hash = id }, view)
      await expect(page.locator('.workspace')).toHaveAttribute('data-view', view)
      const intake = await page.locator('.intake').boundingBox()
      const orders = await page.locator('.orders-band').boundingBox()
      if (!intake || !orders) throw new Error('Both workspace panels must be visible')
      if (width >= 960) {
        expect(orders.y).toBeCloseTo(intake.y, 0)
        expect(orders.x).toBeGreaterThanOrEqual(intake.x + intake.width)
      } else {
        expect(orders.y).toBeGreaterThanOrEqual(intake.y + intake.height)
      }
    }
  }
})

test('sample and fresh choices open separate ledgers with report data from the seed', async ({ page, browser }) => {
  await page.goto('/')
  const sample = page.getByRole('button', { name: 'Explore a sample week' })
  const fresh = page.getByRole('button', { name: 'Start a fresh workspace' })
  await expect(sample).toBeVisible()
  await expect(fresh).toBeVisible()
  await sample.click()
  await expect(page.locator('article')).toHaveCount(10)
  const bakeryResponse = await page.request.get('/api/bakery')
  const bakery: Bakery = await bakeryResponse.json()
  expect(new Set(bakery.catalogue.map(item => item.name.split(' · ')[0])).size).toBe(20)
  expect(new Set(bakery.threads.flatMap(thread => thread.messages.map(message => message.source))).size).toBe(40)
  const weekResponse = await page.request.get('/api/week')
  const week: Day[] = await weekResponse.json()
  expect(week).toHaveLength(7)
  expect(week.reduce((total, day) => total + day.verified_paise, 0)).toBe(
    bakery.orders.reduce((total, order) => total + order.account.verified_paise, 0),
  )
  await expect(page.locator('.bar-day')).toHaveCount(7)
  await expect(page.locator('#attention')).toContainText('Needs attention · 2')

  const isolated = await browser.newContext()
  try {
    const freshPage = await isolated.newPage()
    await freshPage.goto(page.url())
    await freshPage.getByRole('button', { name: 'Start a fresh workspace' }).click()
    await freshPage.getByText('Explore sample data', { exact: true }).click()
    await expect(freshPage.getByText(/separate private browser session/)).toBeVisible()
    await expect(freshPage.locator('article')).toHaveCount(0)
    await expect(freshPage.locator('.bar-day')).toHaveCount(0)
    const freshBakery: Bakery = await (await freshPage.request.get('/api/bakery')).json()
    expect(freshBakery.threads).toHaveLength(0)
    expect(freshBakery.day.verified_paise).toBe(0)
    expect(freshBakery.catalogue).toHaveLength(21)
    await page.reload()
    await expect(page.locator('article')).toHaveCount(10)
    expect(await (await page.request.get('/api/bakery')).json()).toEqual(bakery)
  } finally {
    await isolated.close()
  }
})

test('all intake examples only fill fields until the owner submits a review', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  await page.getByText('Try an example message', { exact: true }).click()
  const writes: string[] = []
  page.on('request', request => {
    if (request.method() !== 'GET') writes.push(new URL(request.url()).pathname)
  })
  const picker = page.getByRole('combobox', { name: 'Example message', exact: true })
  const source = page.getByLabel('Customer message')
  const customer = page.getByLabel('Customer name')
  for (const [example, name, phrase] of [
    ['cake', 'Ananya', '1 kg eggless chocolate cake'], ['multiple', 'Meenal', 'two classic brownies and two chocolate cupcakes'],
    ['missing', 'Priya', 'Happy Birthday Tara'], ['hinglish', 'Nila', 'Teen classic brownies chahiye'],
    ['shortage', 'Sanjana', 'six chocolate cupcakes'], ['change', 'Riya', 'move my pickup'],
  ]) {
    await picker.selectOption(example)
    await expect(customer).toHaveValue(name)
    await expect(source).toHaveValue(new RegExp(phrase))
  }
  await picker.selectOption('claim')
  await expect(customer).toHaveValue('Riya')
  await expect(page.getByLabel('Review as')).toHaveValue('claim')
  await expect(source).toHaveValue('I sent ₹100 for this order.')
  await picker.selectOption('cancel')
  await expect(page.getByLabel('Review as')).toHaveValue('cancel')
  await expect(source).toHaveValue('Please cancel my pickup order.')
  await picker.selectOption('duplicate')
  await expect(page.getByLabel('Review as')).toHaveValue('')
  await expect(source).toHaveValue(/Could I book 1 × Assorted gift box/)
  expect(writes).toEqual([])
  await page.getByRole('button', { name: 'Review message' }).click()
  await expect(page.locator('.sheet')).toContainText('Possible duplicate')
  expect(writes).toEqual(['/api/messages'])
  await expect(page.locator('article')).toHaveCount(10)
})

test('catalogue and reports have stable destinations and keep the intake draft', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 880 })
  await page.goto('/')
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
  const nav = page.getByRole('navigation', { name: 'Bakery workspace' })
  await nav.getByRole('link', { name: 'Intake' }).click()
  await page.getByLabel('Customer message').fill('Please keep my draft.')
  const more = nav.getByRole('button', { name: 'More' })
  await more.press('Enter')
  await nav.getByRole('link', { name: 'Catalogue' }).press('Enter')
  await expect(page).toHaveURL(/#catalogue$/)
  await expect(page.getByRole('heading', { name: 'Catalogue' })).toBeFocused()
  await expect(more).toHaveAttribute('aria-expanded', 'false')
  await expect(page.locator('.catalogue-list li')).toHaveCount(21)
  const search = page.getByRole('searchbox', { name: 'Search catalogue' })
  await search.fill('eggless chocolate')
  await expect(page.locator('.catalogue-list li')).toHaveCount(2)
  await expect(page.locator('.catalogue-list')).toContainText('1 kg')
  await expect(page.locator('.catalogue-list')).toContainText('1.5 kg')
  await expect(page.locator('.catalogue-list')).toContainText('₹800 each')
  await expect(page.locator('.catalogue-list')).toContainText('₹1,200 each')
  await search.fill('chocolate cupcake')
  await expect(page.locator('.catalogue-list')).toContainText('4 units possible')
  await nav.getByRole('link', { name: 'Stock' }).click()
  const stock = page.locator('.inventory')
  await stock.getByText('Adjust stock', { exact: true }).click()
  await stock.getByLabel('Ingredient').selectOption('liners')
  await stock.getByLabel(/Stock change/).fill('-4')
  await stock.getByLabel('Reason').fill('Fictional stock count')
  await stock.getByRole('button', { name: 'Record adjustment' }).click()
  await expect(page.locator('.catalogue-list')).toContainText('Out of stock')

  await more.click()
  await nav.getByRole('link', { name: 'Reports' }).click()
  await expect(page.getByRole('heading', { name: 'Weekly activity' })).toBeFocused()
  await page.getByRole('button', { name: 'Open daily report' }).press('Enter')
  await expect(page.getByText('Day reconciliation', { exact: true })).toBeFocused()
  await nav.getByRole('link', { name: 'Intake' }).click()
  await expect(page.getByLabel('Customer message')).toHaveValue('Please keep my draft.')
  await page.setViewportSize({ width: 1440, height: 900 })
  const catalogue = nav.getByRole('link', { name: 'Catalogue' })
  await catalogue.click()
  await page.reload()
  await expect(catalogue).toHaveAttribute('aria-current', 'location')
  await expect(page.getByRole('heading', { name: 'Catalogue' })).toBeFocused()
  await nav.getByRole('link', { name: 'Reliability Lab' }).click()
  await expect(page.locator('#lab')).toBeFocused()
})
