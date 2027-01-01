import { test, expect } from '@playwright/test'
import { readFile } from 'node:fs/promises'

for (const width of [320, 1440]) {
  test(`keyboard review and exception navigation at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 720 })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.goto('/')
    await page.addStyleTag({ content: 'html { font-size: 125%; }' })
    await page.getByRole('button', { name: 'Explore a sample week' }).press('Enter')
    const queue = page.locator('.daily').getByText(/Needs attention/).first()
    await queue.press('Enter')
    const payments = page.getByRole('button', { name: 'Open payments', exact: true })
    await payments.press('Enter')
    await expect(page.getByText(/Mock payments · ₹300 due/)).toBeFocused()

    const sheet = page.locator('.sheet')
    const text = sheet.getByRole('textbox', { name: 'Customer message' })
    await sheet.getByRole('textbox', { name: 'Customer name' }).fill('Avery with a deliberately long sample name')
    await text.fill('One chocolate cake please')
    await sheet.getByRole('button', { name: 'Review message' }).press('Enter')
    await expect(sheet.getByRole('heading', { name: 'Review order' })).toBeFocused()
    await sheet.getByRole('combobox', { name: 'Product', exact: true }).selectOption('cake-1')
    await sheet.getByRole('spinbutton', { name: 'Quantity' }).fill('1')
    await sheet.getByLabel('Pickup in India (IST)').fill('2030-10-05T17:00')
    await sheet.getByRole('button', { name: 'Save and review price' }).press('Enter')
    await sheet.getByText('Source details', { exact: true }).press('Enter')
    await expect(sheet).toContainText('Owner edit')
    await sheet.getByRole('button', { name: 'Approve order' }).press('Enter')
    await expect(sheet.getByRole('heading', { name: 'Follow-up message' })).toBeFocused()
    await expect(page.getByRole('heading', { name: /Avery with a deliberately long sample name/ })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
  })
}

test('the reliability view shows the measured evidence and offers the raw results', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await page.goto('/')
  await page.addStyleTag({ content: 'html { font-size: 125%; }' })
  await page.getByText('AI Reliability Lab', { exact: true }).press('Enter')
  await expect(page.locator('.reliability')).toContainText('24/24')
  await page.getByText('Technical evidence', { exact: true }).press('Enter')
  await expect(page.getByRole('heading', { name: 'Conversation routing' })).toBeVisible()
  const labelsFit = await page.locator('.reliability dt').evaluateAll(labels => labels.every(label =>
    label.clientWidth > 0 && label.scrollWidth <= label.clientWidth + 1
  ))
  expect(labelsFit).toBe(true)
  const link = page.getByRole('link', { name: 'Download labelled results' })
  const [download] = await Promise.all([page.waitForEvent('download'), link.press('Enter')])
  expect(download.suggestedFilename()).toBe('vyaparflow-reliability.json')
})

test('order filters, exception shortcuts and a mock receipt work together', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  const nav = page.getByRole('navigation', { name: 'Bakery workspace' })
  await nav.getByRole('link', { name: 'Orders' }).press('Enter')
  await expect(page.getByRole('heading', { name: 'Orders' })).toBeFocused()
  await page.getByRole('searchbox', { name: 'Search orders' }).fill('Riya')
  await expect(page.locator('article')).toHaveCount(1)
  await page.getByRole('combobox', { name: 'Order status' }).selectOption('fulfilled')
  await expect(page.getByText('No orders match these filters.')).toBeVisible()

  await page.getByText(/Needs attention/).first().press('Enter')
  await page.getByRole('button', { name: 'Open payments' }).press('Enter')
  const order = page.locator('article').filter({ has: page.getByRole('heading', { name: /Riya/ }) })
  await expect(order.getByText(/Mock payments · ₹300 due/)).toBeFocused()
  await expect(page.getByRole('searchbox', { name: 'Search orders' })).toHaveValue('')
  const [receipt] = await Promise.all([
    page.waitForEvent('download'),
    order.getByRole('link', { name: 'Download mock receipt' }).press('Enter'),
  ])
  expect(await readFile(await receipt.path(), 'utf8')).toContain('Verified receipts ₹300')
  await order.getByText('Order timeline', { exact: true }).press('Enter')
  await expect(order.locator('.order-timeline')).toBeVisible()
})

test('workspace reflows across the six release viewports with reduced motion', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  await page.getByText(/Needs attention/).first().press('Enter')
  await page.locator('.sheet').getByText('Voice input', { exact: true }).press('Enter')
  for (const width of [360, 390, 430, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    const nav = page.getByRole('navigation', { name: 'Bakery workspace' })
    for (const link of await nav.getByRole('link').all()) {
      expect((await link.boundingBox())?.height).toBeGreaterThanOrEqual(44)
    }
    if (process.env.VYAPARFLOW_UI_CAPTURE === '1') {
      await page.evaluate(() => window.scrollTo(0, 0))
      await page.screenshot({ path: `.cache/ui-audit/workspace-${width}.png` })
    }
  }
  const primary = page.getByRole('button', { name: 'Review message' })
  expect(await primary.evaluate(node => getComputedStyle(node).transitionDuration)).toBe('0s')
})
