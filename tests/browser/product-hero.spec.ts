import { expect, test } from '@playwright/test'

test('landing artwork advances with its caption, pauses and wraps in both directions', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/')
  const hero = page.getByRole('region', { name: 'Featured products' })
  const title = hero.getByRole('heading')
  const current = hero.locator('button[aria-current=true]')
  await expect(title).toHaveText('Red Velvet Cake')
  await expect(title).toHaveText('Blueberry Cupcake', { timeout: 8000 })
  await expect(current).toHaveAccessibleName('Blueberry Cupcake')
  await hero.getByRole('button', { name: 'Pause slideshow' }).click()
  await expect(hero.locator('.hero-progress span')).toHaveCSS('animation-play-state', 'paused')
  await hero.getByRole('button', { name: 'Chocolate Chip Cookie' }).click()
  await expect(title).toHaveText('Chocolate Chip Cookie')
  await page.keyboard.press('ArrowRight')
  await expect(title).toHaveText('Red Velvet Cake')
  await hero.getByRole('button', { name: 'Previous product' }).click()
  await expect(title).toHaveText('Chocolate Chip Cookie')
  await hero.getByRole('button', { name: 'Resume slideshow' }).click()
  await expect(hero.locator('.hero-progress span')).toHaveCSS('animation-play-state', 'running')
  await expect(title).toHaveText('Red Velvet Cake', { timeout: 8000 })
  expect(await hero.locator('.hero-photos img').evaluateAll(images =>
    images.every(image => image instanceof HTMLImageElement && image.naturalWidth > 0))).toBe(true)
})

test('reduced motion keeps mobile slides manual and workspace actions within the viewport', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 })
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.goto('/')
  await expect(page.getByRole('button', { name: 'Pause slideshow' })).toHaveCount(0)
  await expect(page.locator('.hero-progress span')).toHaveCSS('animation-name', 'none')
  const next = page.getByRole('button', { name: 'Next product' })
  for (const name of ['Red Velvet Cake', 'Blueberry Cupcake', 'Belgian Chocolate Cake', 'Chocolate Chip Cookie']) {
    await expect(page.getByRole('heading', { name })).toBeInViewport({ ratio: 1 })
    await expect(page.getByRole('button', { name: 'Start a fresh workspace' })).toBeInViewport({ ratio: 1 })
    await expect(page.getByRole('button', { name: 'Explore a sample week' })).toBeInViewport({ ratio: 1 })
    await expect(next).toBeInViewport({ ratio: 1 })
    await next.click()
  }
})
