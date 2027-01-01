import { expect, test } from '@playwright/test'

const themes = [
  ['saffron-patisserie', 'Saffron Patisserie'],
  ['berry-velvet', 'Berry Velvet'],
  ['emerald-bazaar', 'Emerald Bazaar'],
  ['royal-peacock', 'Royal Peacock'],
  ['midnight-ganache', 'Midnight Ganache'],
] as const

for (const [id, label] of themes) {
  test(label + ' preserves intake, review and approval across reload', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 820 })
    await page.goto('/')
    await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
    const source = page.getByLabel('Customer message')
    await page.getByLabel('Customer name').fill('Nila')
    await source.fill('Two brownies for collection')
    const picker = page.getByRole('button', { name: 'Choose theme' })
    await picker.press('Enter')
    await page.getByRole('button', { name: label, exact: false }).first().press('Enter')
    await expect(page.locator('html')).toHaveAttribute('data-theme', id)
    await page.keyboard.press('Escape')
    await expect(picker).toBeFocused()
    await expect(source).toHaveValue('Two brownies for collection')
    await expect(page.getByLabel('Customer name')).toHaveValue('Nila')
    await page.getByRole('button', { name: 'Review message' }).click()
    await page.getByLabel('Product').selectOption('brownie')
    await page.getByLabel('Quantity').fill('2')
    await page.getByLabel('Pickup in India').fill('2030-05-05T17:00')
    await page.getByRole('button', { name: 'Save and review price' }).click()
    await expect(page.locator('.quote')).toContainText('₹160')
    await picker.click()
    await page.getByRole('button', { name: /Saffron Patisserie/ }).first().click()
    await page.getByRole('button', { name: new RegExp(label) }).first().click()
    await page.keyboard.press('Escape')
    const approve = page.getByRole('button', { name: 'Approve order' })
    await approve.scrollIntoViewIfNeeded()
    const covered = await approve.evaluate(el => {
      const rect = el.getBoundingClientRect()
      return !el.contains(document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2))
    })
    expect(covered).toBe(false)
    await approve.click()
    await expect(page.locator('article')).toContainText('₹160')
    await page.reload()
    await expect(page.locator('html')).toHaveAttribute('data-theme', id)
    await expect(page.locator('article')).toHaveCount(1)
    await expect(page.locator('article')).toContainText('Nila')
    await page.setViewportSize({ width: 1440, height: 900 })
    await expect(page.locator('.workspace-nav')).toBeVisible()
    await expect(page.locator('.workspace-nav')).toHaveCSS('position', 'fixed')
    await expect(page.locator('.workspace-nav')).toHaveCSS('left', '0px')
    if (id === 'midnight-ganache') {
      await expect(page.locator('.sheet')).toHaveCSS('background-color', 'rgb(34, 24, 21)')
      await expect(source).toHaveCSS('color', 'rgb(255, 247, 237)')
    }
  })
}

test('weekly data, stage chart and four KPI shortcuts including Catalogue KPI use the current bakery', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  const chart = page.locator('.bar-day')
  await expect(chart).toHaveCount(7)
  const response = await page.request.get('/api/week')
  const week = await response.json()
  const height = Math.max(...week.flatMap((row: { due_paise: number; verified_paise: number }) =>
    [row.due_paise, row.verified_paise]))
  const expected = week.map((row: { due_paise: number; verified_paise: number }) =>
    [row.due_paise / height, row.verified_paise / height])
  const measured = await chart.evaluateAll(nodes => nodes.map(day => {
    const bars = day.querySelectorAll('i')
    return Array.from(bars, bar => parseFloat(bar.style.height))
  }))
  const max = Math.max(...measured.flat())
  measured.forEach((pair, i) => pair.forEach((bar, j) => expect(bar / max).toBeCloseTo(expected[i][j], 6)))
  await chart.last().focus()
  await expect(chart.last().locator('.tooltip')).toContainText('₹600')
  await expect(chart.last().locator('.tooltip')).toContainText('₹0')
  await expect(chart.last().locator('i').first()).toHaveCSS('animation-name', 'none')

  const cards = page.locator('.metric')
  await expect(cards).toHaveCount(4)
  await expect(cards.nth(3)).toContainText('21 SKUs')
  await cards.first().hover()
  await expect(cards.first()).toHaveCSS('transform', 'none')
  await cards.first().getByRole('button').press('Enter')
  await expect(page.locator('#reconciliation summary')).toBeFocused()
  await expect(page.locator('.stage-chart circle.confirmed')).toHaveCount(1)
  await cards.nth(1).getByRole('button').press('Enter')
  await expect(page.locator('#weekly p')).toHaveCount(7)
  await cards.nth(2).getByRole('button').press('Enter')
  await expect(page.locator('#attention summary')).toBeFocused()
  await expect(page.getByRole('button', { name: 'Open payments' })).toBeVisible()
  await cards.last().getByRole('button').press('Enter')
  await expect(page.locator('#catalogue')).toBeFocused()
})

test('pointer tilt returns to rest and mobile navigation stays accessible', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  await expect(page.locator('.bar-day').first().locator('i').first()).toHaveCSS('animation-name', 'grow')
  const card = page.locator('.metric').first()
  await card.hover({ position: { x: 12, y: 12 } })
  await expect(card).not.toHaveCSS('transform', 'none')
  await page.mouse.move(0, 0)
  await expect.poll(() => card.evaluate(node => node.style.getPropertyValue('--rx'))).toBe('')
  for (const width of [320, 360, 390, 430, 768, 1024, 1440, 1920]) {
    await page.setViewportSize({ width, height: 840 })
    const nav = page.getByRole('navigation')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    const box = await nav.boundingBox()
    expect(box?.y).toBe(width < 1024 ? 840 - box!.height : 0)
    await nav.getByRole('link', { name: 'Stock' }).press('Enter')
    await expect(page.locator('#stock-overview')).toBeFocused()
  }
})
