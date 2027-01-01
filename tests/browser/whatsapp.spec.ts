import { expect, test } from '@playwright/test'

test('whatsapp inbox import, local dev webhook test and explicit owner approval', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
  await page.getByRole('navigation', { name: 'Bakery workspace' }).getByRole('link', { name: 'Inbox' }).click()
  const wa = page.locator('.whatsapp-panel')
  await expect(wa).toBeVisible()
  await expect(wa).toContainText('cloudflared tunnel --url http://127.0.0.1:8000')
  await expect(wa).toContainText('Ban-Risk Warning')

  await wa.getByRole('button', { name: 'Bind workspace' }).click()
  await expect(wa).toContainText('Workspace bound')

  await wa.locator('input[type="file"]').setInputFiles({
    name: 'bakery-chat.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('01/01/27, 10:15 am - Meera: Two brownies for pickup on 2030-05-05 at 5 pm\n'),
  })
  await expect(wa).toContainText('Imported 1 messages')
  await expect(wa).toContainText('Meera')
  await expect(page.locator('article')).toHaveCount(0)

  await wa.getByRole('button', { name: 'Analyze with AI' }).first().click()
  await expect(page.getByRole('heading', { name: 'Review order' })).toBeVisible()
  await page.getByLabel('Product').selectOption('brownie')
  await page.getByLabel('Quantity').fill('2')
  await page.getByLabel('Pickup in India').fill('2030-05-05T17:00')
  await page.getByRole('button', { name: 'Save and review price' }).click()
  await page.getByRole('button', { name: 'Approve order' }).click()
  await expect(page.locator('article')).toHaveCount(1)
  await expect(page.locator('article')).toContainText('₹160')

  await page.getByRole('navigation', { name: 'Bakery workspace' }).getByRole('link', { name: 'Inbox' }).click()
  await wa.getByText(/Signed Meta Webhook Self-Test/).click()
  await wa.getByRole('button', { name: 'Send signed local test webhook' }).click()
  await expect(wa).toContainText('LOCAL DEV TEST passed HMAC-SHA256 verification')
  await page.reload()
  await page.getByRole('navigation', { name: 'Bakery workspace' }).getByRole('link', { name: 'Inbox' }).click()
  await expect(wa).toContainText('Meera (Local Dev Test)')
  await expect(page.locator('article')).toHaveCount(1)
})
