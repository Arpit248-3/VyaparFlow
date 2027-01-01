import { expect, test } from '@playwright/test'

test('collapsible sidebar, layout switcher, header swatches and zero errors across all pages and viewports', async ({ page }) => {
  const consoleErrors: string[] = []
  const pageErrors: string[] = []
  const failedRequests: string[] = []

  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  await expect(page.locator('.metrics')).toBeVisible()

  page.on('console', msg => {
    if (msg.type() === 'error') consoleErrors.push(msg.text())
  })
  page.on('pageerror', err => pageErrors.push(err.message))
  page.on('response', res => {
    if (res.status() >= 400) {
      failedRequests.push(`${res.status()} ${res.url()}`)
    }
  })

  // Verify duplicate 'Payments & reports' link is removed from sidebar.
  const nav = page.getByRole('navigation', { name: 'Bakery workspace' })
  await expect(nav.getByRole('link', { name: 'Payments & reports' })).toHaveCount(0)
  await expect(nav.getByRole('link', { name: 'Payments', exact: true })).toHaveCount(1)
  await expect(nav.getByRole('link', { name: 'Reports', exact: true })).toHaveCount(1)

  // Verify sidebar collapse toggle & keyboard '[' shortcut + persistence on reload.
  const collapseBtn = nav.getByRole('button', { name: /Collapse sidebar/ })
  await collapseBtn.click()
  await expect(nav).toHaveClass(/collapsed/)
  await expect.poll(async () => (await nav.boundingBox())?.width ?? 0).toBeCloseTo(72, 1)
  await page.reload()
  await expect(nav).toHaveClass(/collapsed/)
  await page.keyboard.press('[')
  await expect(nav).not.toHaveClass(/collapsed/)
  await expect.poll(async () => (await nav.boundingBox())?.width ?? 0).toBeCloseTo(240, 1)

  // Verify layout switcher persists across reload.
  await page.getByRole('button', { name: 'Wide Catalogue & Stock' }).click()
  await expect(page.locator('.workspace')).toHaveAttribute('data-layout', 'wide-catalogue')
  await page.reload()
  await expect(page.locator('.workspace')).toHaveAttribute('data-layout', 'wide-catalogue')
  await page.getByRole('button', { name: 'Balanced 2-Column' }).click()

  // Verify header quick swatch switching updates theme cleanly.
  await page.getByRole('button', { name: 'Royal Peacock swatch' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'royal-peacock')

  // Verify horizontal overflow, images and render health across all destinations and viewports.
  const routes = [
    'Today', 'Intake', 'Inbox', 'Orders', 'Stock',
    'Approvals', 'Catalogue', 'Kitchen', 'Customers', 'Payments', 'Reports',
  ]
  for (const width of [1440, 1024, 390]) {
    await page.setViewportSize({ width, height: 844 })
    for (const name of routes) {
      if (width < 1024 && ['Approvals', 'Catalogue', 'Kitchen', 'Customers', 'Payments', 'Reports'].includes(name)) {
        await page.getByRole('button', { name: 'Open navigation' }).click()
      }
      await nav.getByRole('link', { name, exact: true }).click()
      expect(await page.evaluate(() => document.documentElement.scrollWidth), `${name} at ${width}px`).toBe(width)
      if (name === 'Catalogue') {
        const broken = await page.locator('.catalogue-list img').evaluateAll(imgs =>
          imgs.filter(img => !(img as HTMLImageElement).complete || (img as HTMLImageElement).naturalWidth === 0).length
        )
        expect(broken).toBe(0)
      }
    }
  }

  expect(consoleErrors).toEqual([])
  expect(pageErrors).toEqual([])
  expect(failedRequests).toEqual([])
})
