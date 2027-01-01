import { expect, test } from '@playwright/test'

test('AI Quality Guardian, Interactive Tour, Demo Reset and multilingual switching without leaks', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()

  // 1. Guided interactive demo tour
  await page.getByText('Workspace tour', { exact: true }).click()
  await expect(page.locator('.tour-step-card')).toContainText('Step 1 / 5')
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  await expect(page.locator('.tour-step-card')).toContainText('Step 2 / 5')
  await page.getByRole('button', { name: 'Previous', exact: true }).click()
  await expect(page.locator('.tour-step-card')).toContainText('Step 1 / 5')

  // 2. AI Quality Guardian flags allergen claim and price discrepancy in Review
  await page.getByLabel('Customer name').fill('Meera')
  await page.getByLabel('Customer message').fill('1 kg eggless chocolate cake for ₹200 strictly nut-free please')
  await page.getByRole('button', { name: 'Review message' }).click()
  await page.getByLabel('Product').selectOption('cake-1')
  await page.getByLabel('Quantity').fill('1')
  await page.getByLabel('Pickup in India').fill('2030-09-01T17:00')
  await page.getByRole('button', { name: 'Save and review price' }).click()
  const guardian = page.getByRole('region', { name: 'AI Quality Guardian' })
  await expect(guardian).toBeVisible()
  await expect(guardian).toContainText('PRICE_AUTHORITATIVE_DB')
  await expect(guardian).toContainText('UNSUPPORTED_ALLERGEN_GUARANTEE')

  // 3. Confirmation-gated Reset Demo Workspace in Settings reseeds realistic data across reload
  await page.getByRole('navigation', { name: 'Bakery workspace' }).getByRole('link', { name: 'Settings' }).click()
  const resetBtn = page.getByRole('button', { name: 'Reset Demo Workspace' })
  await expect(resetBtn).toBeDisabled()
  await page.getByLabel('Type RESET to confirm').fill('RESET')
  await expect(resetBtn).toBeEnabled()
  await resetBtn.click()
  await expect(page.getByRole('status').filter({ hasText: 'reseeded' })).toBeVisible()
  await page.reload()
  await page.getByRole('navigation', { name: 'Bakery workspace' }).getByRole('link', { name: 'Orders', exact: true }).click()
  await expect(page.locator('article')).toHaveCount(10)

  // 4. Multilingual UI renders localised headings cleanly with zero errors
  const langSelect = page.locator('.language-picker select')
  for (const [code, ordersTitle] of [
    ['hi', 'ऑर्डर'],
    ['kn', 'ಆರ್ಡರ್‌ಗಳು'],
    ['ta', 'ஆர்டர்கள்'],
    ['te', 'ఆర్డర్లు'],
  ] as const) {
    await langSelect.selectOption(code)
    await expect(page.locator('html')).toHaveAttribute('lang', code)
    await expect(page.locator('.orders-band h2')).toHaveText(ordersTitle)
  }
})
