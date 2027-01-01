import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { unlink, writeFile } from 'node:fs/promises'

for (const width of [320, 360, 390, 768, 1024, 1440]) {
  test(`connects at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 })
    await page.goto('/')
    await expect(page.getByRole('status')).toHaveText('Bakery database connected.')
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
  })
}

test('recovers after connection loss', async ({ page }) => {
  await page.route('**/api/ready', route => route.abort(), { times: 1 })
  await page.goto('/')
  const retry = page.getByRole('button', { name: 'Try again' })
  await expect(retry).toBeVisible()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'हिंदी' })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('combobox', { name: 'Interface language' })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('button', { name: 'Choose theme' })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(retry).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('status')).toHaveText('Bakery database connected.')
})

test('development server excludes database and voice files', async ({ request }) => {
  for (const extension of ['db', 'sqlite3-wal', 'wav']) {
    const path = 'audit-' + randomUUID() + '.' + extension
    await writeFile(path, 'fictional test fixture', { flag: 'wx' })
    try {
      const response = await request.get('/' + path)
      expect([403, 404]).toContain(response.status())
    } finally {
      await unlink(path)
    }
  }
})
