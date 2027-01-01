import { expect, test } from '@playwright/test'

test('razorpay test simulator verifies HMAC payments, failed/pending UPI and refunds cleanly', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
  await page.getByLabel('Customer name').fill('Sanya')
  await page.getByLabel('Customer message').fill('One chocolate cake')
  await page.getByRole('button', { name: 'Review message' }).click()
  await page.getByLabel('Product').selectOption('cake-1')
  await page.getByLabel('Quantity').fill('1')
  await page.getByLabel('Pickup in India').fill('2030-07-05T17:00')
  await page.getByRole('button', { name: 'Save and review price' }).click()
  await page.getByRole('button', { name: 'Approve order' }).click()

  await page.getByRole('navigation', { name: 'Bakery workspace' }).getByRole('link', { name: 'Payments', exact: true }).click()
  await expect(page.getByText('LOCAL SIMULATED MOCK — NO REAL MONEY')).toBeVisible()
  await page.getByText('Razorpay Test Mode Setup & Test Credentials').click()
  await expect(page.getByText('RAZORPAY_WEBHOOK_SECRET')).toBeVisible()

  const card = page.locator('.module .order-card').filter({ hasText: 'Sanya' }).first()
  await card.getByText(/Mock payments/).click()
  await card.getByRole('button', { name: 'Create Test Payment Link' }).click()
  await expect(card).toContainText('LOCAL SIMULATED LINK')

  // Test failed UPI flow does not mark paid.
  await card.getByRole('button', { name: 'Collect via Razorpay (Test)' }).click()
  const modal = page.getByRole('dialog')
  await expect(modal).toBeVisible()
  await modal.getByText('50% Advance').click()
  await modal.getByRole('button', { name: 'Create Razorpay Order' }).click()
  await modal.getByRole('button', { name: /Simulate Failure/ }).click()
  await expect(modal.getByRole('alert')).toContainText('order balance unchanged')
  await modal.getByRole('button', { name: 'Go back' }).click()
  await expect(card).toContainText('₹800 due')
  await expect(card).toContainText('failed')

  // Test pending authorization does not mark paid.
  await card.getByRole('button', { name: 'Collect via Razorpay (Test)' }).click()
  const modal2 = page.getByRole('dialog')
  await modal2.getByRole('button', { name: 'Create Razorpay Order' }).click()
  await modal2.getByRole('button', { name: /pending@razorpay/ }).click()
  await expect(modal2.getByRole('status')).toContainText('pending capture')
  await modal2.getByRole('button', { name: 'Go back' }).click()
  await expect(card).toContainText('₹800 due')
  await expect(card).toContainText('authorized')

  // Test success UPI flow marks captured & paid via real /verify HMAC-SHA256.
  await card.getByRole('button', { name: 'Collect via Razorpay (Test)' }).click()
  const modal3 = page.getByRole('dialog')
  await modal3.getByRole('button', { name: 'Create Razorpay Order' }).click()
  await modal3.getByRole('button', { name: /Pay Success/ }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(card).toContainText('No balance due')
  await expect(card).toContainText('captured')
  await expect(card).toContainText('LOCAL SIMULATED MOCK')

  await page.reload()
  await page.getByRole('navigation', { name: 'Bakery workspace' }).getByRole('link', { name: 'Payments', exact: true }).click()
  const cardAfter = page.locator('.module .order-card').filter({ hasText: 'Sanya' }).first()
  await cardAfter.getByText(/Mock payments/).click()
  await expect(cardAfter).toContainText('Verified receipts ₹800')

  // Issue partial refund via Razorpay Test Mode refund endpoint.
  await cardAfter.getByRole('button', { name: 'Issue Test Refund' }).click()
  await cardAfter.getByLabel('Refund amount in rupees').fill('200')
  await cardAfter.getByRole('button', { name: 'Confirm Test Refund' }).click()
  await expect(cardAfter).toContainText('Refunded ₹200')
  await expect(cardAfter).toContainText('partially_refunded')
})
