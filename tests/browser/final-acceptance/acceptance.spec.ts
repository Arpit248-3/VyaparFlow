import { expect, test } from '@playwright/test'

test.describe('Final Acceptance Browser Suite (Isolated Ephemeral Workspace)', () => {
  test('FA-GOLDEN-DAY: full multi-customer business day workflow persists across reload', async ({ page }) => {
    test.setTimeout(90_000)
    const errors: string[] = []
    page.on('console', msg => {
      if (msg.type() === 'error') errors.push(msg.text())
    })
    page.on('pageerror', err => errors.push(err.message))

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/')
    await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
    await expect(page.getByLabel('Customer name')).toBeVisible()
    // Clear pre-session 401 probes from initial unauthenticated mount check
    errors.length = 0

    // 1. Customer 1 (Riya): Book 1 kg cake (₹800), modify to 1.5 kg (₹1,200), verify ₹500 manual + ₹700 Razorpay Mock
    await page.getByLabel('Customer name').fill('Riya')
    await page.getByLabel('Customer message').fill('Didi kal evening 5 baje 1 kg eggless chocolate cake chahiye Happy Birthday Riya')
    await page.getByRole('button', { name: 'Review message' }).click()
    await expect(page.getByRole('heading', { name: 'Review order' })).toBeVisible()
    await page.getByLabel('Product').selectOption('cake-1')
    await page.getByLabel('Quantity').fill('1')
    await page.getByLabel('Pickup in India (IST)').fill('2030-06-05T17:00')
    await page.getByLabel('Notes and inscription').fill('Happy Birthday Riya')
    await page.getByRole('button', { name: 'Save and review price' }).click()
    await expect(page.locator('.quote')).toContainText('₹800')
    await page.getByRole('button', { name: 'Approve order' }).click()
    await expect(page.locator('article').filter({ hasText: 'Riya' })).toContainText('₹800')

    // Upgrade order via Review follow-up (already bound to Riya's thread in #intake)
    const intake = page.locator('#intake')
    await intake.getByLabel('Customer message').fill('Make it 1.5 kg cake, rest same')
    await intake.getByRole('button', { name: 'Review message' }).click()
    await page.getByLabel('Which order?').selectOption({ index: 2 })
    await page.getByLabel('Product').selectOption('cake-15')
    await page.getByLabel('Quantity').fill('1')
    await page.getByRole('button', { name: 'Save and review price' }).click()
    await expect(page.locator('.quote')).toContainText('₹1,200')
    await page.getByRole('button', { name: 'Approve change' }).click()
    const riyaCard = page.locator('article').filter({ hasText: 'Riya' }).first()
    await expect(riyaCard).toContainText('₹1,200')
    await expect(riyaCard).toContainText('Revision 2')

    // Record ₹500 manual claim, verify balance unchanged until owner verifies, then collect ₹700 via Razorpay simulator
    await riyaCard.getByText(/Mock payments/).click()
    await riyaCard.getByLabel('Amount in rupees').fill('500')
    await riyaCard.getByLabel('Fictional payment reference').fill('GOLDEN-ADV-500')
    await riyaCard.getByRole('button', { name: 'Record payment claim' }).click()
    await expect(riyaCard).toContainText('₹1,200 due')
    await riyaCard.getByRole('button', { name: 'Verify receipt' }).click()
    await riyaCard.getByRole('button', { name: 'Confirm' }).click()
    await expect(riyaCard).toContainText('₹700 due')
    await expect(riyaCard).toContainText('Verified receipts ₹500')

    await riyaCard.getByRole('button', { name: 'Collect via Razorpay (Test)' }).click()
    const rzpDialog = page.getByRole('dialog')
    await expect(rzpDialog).toBeVisible()
    await rzpDialog.getByRole('button', { name: 'Create Razorpay Order' }).click()
    await rzpDialog.getByRole('button', { name: /Pay Success/ }).click()
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(riyaCard).toContainText('No balance due')
    await expect(riyaCard).toContainText('Verified receipts ₹1,200')

    // 2. Customer 2 (Rohan): Multi-item Cupcakes (2 × ₹80) + Brownies (3 × ₹80) = ₹400 -> Fulfilled
    await intake.getByRole('combobox', { name: 'Conversation' }).selectOption('')
    await intake.getByLabel('Customer name').fill('Rohan')
    await intake.getByLabel('Customer message').fill('2 cupcakes and 3 brownies on 2030-06-05 at 6 pm')
    await intake.getByRole('button', { name: 'Review message' }).click()
    await page.getByLabel('Product').selectOption('cupcake')
    await page.getByLabel('Quantity').fill('2')
    await page.getByRole('button', { name: 'Add item' }).click()
    await page.getByLabel('Product').nth(1).selectOption('brownie')
    await page.getByLabel('Quantity').nth(1).fill('3')
    await page.getByLabel('Pickup in India (IST)').fill('2030-06-05T18:00')
    await page.getByRole('button', { name: 'Save and review price' }).click()
    await expect(page.locator('.quote')).toContainText('₹400')
    await page.getByRole('button', { name: 'Approve order' }).click()

    const rohanCard = page.locator('article').filter({ hasText: 'Rohan' }).first()
    await rohanCard.getByRole('button', { name: 'Start preparation' }).click()
    await rohanCard.getByRole('button', { name: 'Confirm preparation' }).click()
    await rohanCard.getByRole('button', { name: 'Mark ready' }).click()
    await rohanCard.getByRole('button', { name: 'Confirm' }).click()
    await rohanCard.getByRole('button', { name: 'Mark picked up' }).click()
    await rohanCard.getByRole('button', { name: 'Confirm' }).click()
    await expect(rohanCard).toContainText(/fulfilled/i)

    // 3. Customer 3 (Priya): Pay ₹80, cancel, record refund -> balanced to ₹0 refund due
    await intake.getByRole('combobox', { name: 'Conversation' }).selectOption('')
    await page.getByLabel('Customer name').fill('Priya')
    await page.getByLabel('Customer message').fill('1 brownie on 2030-06-05 at 7 pm')
    await page.getByRole('button', { name: 'Review message' }).click()
    await page.getByLabel('Product').selectOption('brownie')
    await page.getByLabel('Quantity').fill('1')
    await page.getByLabel('Pickup in India (IST)').fill('2030-06-05T19:00')
    await page.getByRole('button', { name: 'Save and review price' }).click()
    await page.getByRole('button', { name: 'Approve order' }).click()

    const priyaCard = page.locator('article').filter({ hasText: 'Priya' }).first()
    await priyaCard.getByText(/Mock payments/).click()
    await priyaCard.getByLabel('Amount in rupees').fill('80')
    await priyaCard.getByLabel('Fictional payment reference').fill('PRIYA-PAID-80')
    await priyaCard.getByRole('button', { name: 'Record payment claim' }).click()
    await priyaCard.getByRole('button', { name: 'Verify receipt' }).click()
    await priyaCard.getByRole('button', { name: 'Confirm' }).click()
    await priyaCard.getByRole('button', { name: 'Cancel order' }).click()
    await priyaCard.getByRole('button', { name: 'Confirm cancellation' }).click()
    await expect(priyaCard).toContainText(/cancelled/i)
    await priyaCard.getByRole('button', { name: /Record refund/ }).click()
    await priyaCard.getByRole('button', { name: 'Confirm' }).click()
    await expect(priyaCard).toContainText('Refunded ₹80')

    // 4. Reload & verify persistence against SQLite backend + dynamic KPI totals
    await page.reload()
    await expect(page.locator('article')).toHaveCount(3)
    const bakeryRes = await page.request.get('/api/bakery')
    expect(bakeryRes.ok()).toBe(true)
    const bakery = await bakeryRes.json()
    expect(bakery.orders).toHaveLength(3)
    const dayRes = await page.request.get('/api/day?business_date=2030-06-05')
    const dayJson = await dayRes.json()
    // Scheduled active orders on 2030-06-05: Riya ₹1,200 + Rohan ₹400 = ₹1,600 (Priya cancelled)
    expect(dayJson.due_paise).toBe(160000)
    expect(errors).toEqual([])
  })

  test('FA-DEFECT-CE-UI: Review payment claim heading and inline pending claim form work cleanly', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 850 })
    await page.goto('/')
    await page.getByRole('button', { name: 'Start a fresh workspace' }).click()

    // Create baseline order for Meera
    await page.getByLabel('Customer name').fill('Meera')
    await page.getByLabel('Customer message').fill('1 kg eggless chocolate cake for 2030-07-01 at 17:00')
    await page.getByRole('button', { name: 'Review message' }).click()
    await page.getByLabel('Product').selectOption('cake-1')
    await page.getByLabel('Quantity').fill('1')
    await page.getByLabel('Pickup in India (IST)').fill('2030-07-01T17:00')
    await page.getByRole('button', { name: 'Save and review price' }).click()
    await page.getByRole('button', { name: 'Approve order' }).click()

    // Submit follow-up claim (already bound to Meera's thread in #intake)
    const intake = page.locator('#intake')
    await intake.getByLabel('Review as').selectOption('claim')
    await intake.getByLabel('Customer message').fill('Didi maine 500 rupees advance pay kar diye hain')
    await intake.getByRole('button', { name: 'Review message' }).click()

    await expect(page.getByRole('heading', { name: 'Review payment claim' })).toBeVisible()
    const sheet = page.locator('.review-sheet')
    await expect(sheet).toContainText('Pending payment claim details')
    // Auto-populated editable ₹500 from source message!
    await expect(sheet.getByLabel('Amount in rupees')).toHaveValue('500')
    await sheet.getByLabel('Fictional payment reference').fill('REVIEW-INLINE-500')
    await sheet.getByRole('button', { name: 'Record pending payment claim' }).click()

    // Claim recorded cleanly as reported; balance unchanged until verification
    const card = page.locator('article').filter({ hasText: 'Meera' }).first()
    await card.getByText(/Mock payments/).click()
    await expect(card).toContainText(/review-inline-500/i)
    await expect(card).toContainText('₹800 due')
    await card.getByRole('button', { name: 'Verify receipt' }).click()
    await card.getByRole('button', { name: 'Confirm' }).click()
    await expect(card).toContainText('₹300 due')
  })

  test('FA-RESPONSIVE-THEMES-CATALOGUE: all 5 themes, viewports, routes and catalogue drawer pass cleanly', async ({ page }) => {
    const errors: string[] = []
    page.on('pageerror', err => errors.push(err.message))

    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/')
    await page.getByRole('button', { name: 'Explore a sample week' }).click()
    await expect(page.locator('article')).toHaveCount(10)

    // Verify all 21 catalogue images load cleanly and clicking opens live DB Product Detail Drawer
    const nav = page.getByRole('navigation', { name: 'Bakery workspace' })
    await nav.getByRole('link', { name: 'Catalogue', exact: true }).click()
    await expect(page.locator('.catalogue-list li')).toHaveCount(21)
    const imgStatus = await page.locator('.catalogue-list img').evaluateAll(imgs =>
      imgs.map(img => ({ complete: (img as HTMLImageElement).complete, width: (img as HTMLImageElement).naturalWidth })),
    )
    expect(imgStatus.every(s => s.complete && s.width > 0)).toBe(true)

    await page.locator('.catalogue-list li').first().getByRole('button', { name: /View details/ }).click()
    const drawer = page.getByRole('dialog')
    await expect(drawer).toBeVisible()
    await expect(drawer).toContainText('Live Recipe Bill of Materials (BOM)')
    await drawer.getByRole('button', { name: 'Close' }).first().click()
    await expect(page.getByRole('dialog')).toHaveCount(0)

    // Verify all 5 themes switch and persist across reload
    for (const [themeId, themeName] of [
      ['saffron-patisserie', 'Saffron Patisserie'],
      ['berry-velvet', 'Berry Velvet'],
      ['emerald-bazaar', 'Emerald Bazaar'],
      ['royal-peacock', 'Royal Peacock'],
      ['midnight-ganache', 'Midnight Ganache'],
    ] as const) {
      await page.getByRole('button', { name: `${themeName} swatch` }).click()
      await expect(page.locator('html')).toHaveAttribute('data-theme', themeId)
    }
    await page.reload()
    await expect(page.locator('html')).toHaveAttribute('data-theme', 'midnight-ganache')
    await expect(nav).toBeVisible()

    // Verify zero horizontal overflow across 320, 390, 768, and 1440px
    const secondaryLinks = new Set(['Catalogue', 'Customers', 'Payments'])
    for (const [w, h] of [[320, 720], [390, 844], [768, 1024], [1440, 900]] as const) {
      await page.setViewportSize({ width: w, height: h })
      for (const linkName of ['Today', 'Orders', 'Inbox', 'Catalogue', 'Stock', 'Customers', 'Payments']) {
        if (w < 1024 && secondaryLinks.has(linkName)) {
          const moreBtn = nav.getByRole('button', { name: 'More' })
          await expect(moreBtn).toBeVisible()
          if ((await moreBtn.getAttribute('aria-expanded')) !== 'true') {
            await moreBtn.click()
          }
          await nav.locator('#workspace-more').getByRole('link', { name: linkName, exact: true }).click()
        } else {
          const targetLink = nav.getByRole('link', { name: linkName, exact: true })
          await expect(targetLink).toBeVisible()
          await targetLink.click()
        }
        const scrollW = await page.evaluate(() => document.documentElement.scrollWidth)
        expect(scrollW, `Horizontal overflow at ${w}px on ${linkName}`).toBeLessThanOrEqual(w + 1)
      }
    }

    // Verify enhanced Reliability Lab coverage matrix renders cleanly and filters work
    const rel = page.locator('.reliability')
    await rel.getByText('AI Reliability Lab', { exact: true }).click()
    await expect(rel).toContainText('Verification coverage matrix')
    await rel.getByRole('button', { name: 'WhatsApp Ingestion & Historical Timestamps' }).click()
    await expect(rel.locator('tbody tr')).toHaveCount(1)
    await rel.getByRole('button', { name: 'All' }).click()
    await expect(rel.locator('tbody tr')).toHaveCount(7)

    expect(errors).toEqual([])
  })
})
