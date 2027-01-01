import { test, expect } from '@playwright/test'

test('recording duration advances and cancellation releases the synthetic microphone', async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext()
      const destination = context.createMediaStreamDestination()
      const oscillator = context.createOscillator()
      oscillator.connect(destination)
      oscillator.start()
      destination.stream.getAudioTracks()[0].addEventListener('ended', () => void context.close())
      return destination.stream
    }
  })
  let calls = 0
  await page.route('**/api/voice/transcribe', route => {
    calls++
    return route.abort()
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
  const sheet = page.locator('.sheet')
  await sheet.getByLabel('Customer message').fill('Retain typed details')
  await sheet.getByText('Voice input').click()
  await sheet.getByRole('button', { name: 'Record audio' }).click()
  await expect(sheet.getByRole('progressbar', { name: 'Recording duration' })).toHaveAttribute('value', '1')
  await expect(sheet.locator('meter')).toBeVisible()
  await sheet.getByRole('button', { name: 'Cancel recording' }).click()
  await expect(sheet.locator('meter')).toHaveCount(0)
  await expect(sheet.getByLabel('Customer message')).toHaveValue('Retain typed details')
  expect(calls).toBe(0)
})

test('manual entry stays available without speech support', async ({ page }) => {
  await page.addInitScript(() => {
    for (const name of ['SpeechRecognition', 'webkitSpeechRecognition']) {
      Object.defineProperty(window, name, { value: undefined })
    }
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
  await expect(page.getByLabel('Customer message')).toBeEditable()
  await expect(page.getByText(/Browser speech recognition is unavailable/).first()).toBeVisible()
})

for (const outcome of ['denied', 'empty', 'transcript']) {
  test('simulated browser speech event · ' + outcome, async ({ page }) => {
    await page.addInitScript(mode => {
      class Speech {
        onresult?: (event: { results: { transcript: string }[][] }) => void
        onerror?: (event: { error: string }) => void
        onend?: () => void
        start() {
          if (mode === 'denied') this.onerror?.({ error: 'not-allowed' })
          if (mode === 'transcript') this.onresult?.({ results: [[{ transcript: '3 brownies chahiye' }]] })
          this.onend?.()
        }
        abort() {}
      }
      Object.defineProperty(window, 'SpeechRecognition', { value: Speech })
    }, outcome)
    await page.goto('/')
    await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
    const sheet = page.locator('.sheet')
    await sheet.getByText('Voice input').click()
    await sheet.getByRole('button', { name: 'Start listening' }).click()
    if (outcome === 'denied') await expect(sheet).toContainText('denied')
    if (outcome === 'empty') await expect(sheet).toContainText('No speech detected')
    if (outcome === 'transcript') {
      const text = page.getByLabel('Customer message')
      await expect(text).toHaveValue('')
      const transcript = sheet.getByRole('textbox', { name: 'Transcript', exact: true })
      await expect(transcript).toHaveValue('3 brownies chahiye')
      await transcript.fill('4 brownies chahiye')
      await sheet.getByText('Original transcript').click()
      await expect(sheet.getByText('3 brownies chahiye', { exact: true })).toBeVisible()
      await sheet.getByRole('button', { name: 'Use transcript' }).click()
      await expect(text).toHaveValue('4 brownies chahiye')
      await page.getByLabel('Customer name').fill('Mira')
      await page.getByRole('button', { name: 'Review message' }).click()
      await expect(sheet.locator('blockquote')).toHaveText('4 brownies chahiye')
    }
    await expect(page.locator('article')).toHaveCount(0)
  })
}

test('business questions read actual records without changing orders', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  await page.getByText('Ask about your bakery').click()
  const question = page.getByLabel('Business question')
  await question.fill('Which orders are pending?')
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await expect(page.getByRole('status')).toContainText('Riya')
  await question.fill('आज का सारांश')
  await page.getByRole('button', { name: 'Ask', exact: true }).click()
  await expect(page.getByRole('status')).toContainText('₹300 outstanding')
  await expect(page.locator('article')).toHaveCount(10)
})

test('Hindi interface preserves original text and saved language', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 })
  await page.goto('/')
  await page.getByRole('button', { name: 'हिंदी' }).click()
  await page.getByRole('button', { name: 'नया कार्यक्षेत्र शुरू करें' }).click()
  await page.getByLabel('ग्राहक का नाम').fill('नूर')
  await page.getByLabel('ग्राहक का संदेश').fill('Cake par Happy Birthday Noor likhna')
  await page.getByRole('button', { name: 'संदेश जाँचें' }).click()
  await expect(page.locator('.sheet blockquote')).toHaveText('Cake par Happy Birthday Noor likhna')
  await page.getByRole('combobox', { name: 'उत्पाद', exact: true }).selectOption('cake-1')
  await page.getByLabel('मात्रा', { exact: true }).fill('1')
  await page.getByLabel('लेने की तारीख और समय (IST)').fill('2030-05-05T17:00')
  await page.getByRole('button', { name: 'सहेजें और कीमत जाँचें' }).click()
  await page.getByRole('button', { name: 'ऑर्डर मंज़ूर करें' }).click()
  await page.reload()
  await expect(page.locator('article')).toContainText('मंज़ूर')
  await expect(page.locator('html')).toHaveAttribute('lang', 'hi')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
})

test('failed audio transcription keeps the typed text', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
  const sheet = page.locator('.sheet')
  await sheet.getByLabel('Customer message').fill('Keep this draft')
  await sheet.getByText('Voice input').click()
  await sheet.locator('input[type=file]').setInputFiles({
    name: 'empty.wav', mimeType: 'audio/wav', buffer: Buffer.alloc(0),
  })
  await expect(sheet.getByRole('status')).toContainText('Choose a short supported recording.')
  await sheet.locator('input[type=file]').setInputFiles({
    name: 'synthetic.wav', mimeType: 'audio/wav', buffer: Buffer.from('RIFF' + 'x'.repeat(200)),
  })
  await expect(sheet.getByText(/Speech service unavailable/)).toBeVisible()
  await expect(sheet.getByLabel('Customer message')).toHaveValue('Keep this draft')
  await expect(page.locator('article')).toHaveCount(0)
})

test('recording permission failure leaves the draft editable', async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      throw new DOMException('Permission revoked', 'NotAllowedError')
    }
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
  const sheet = page.locator('.sheet')
  const message = sheet.getByLabel('Customer message')
  await message.fill('Keep the draft')
  await sheet.getByText('Voice input', { exact: true }).click()
  await sheet.getByRole('button', { name: 'Record audio' }).click()
  await expect(sheet.getByRole('status')).toContainText('access was denied')
  await expect(message).toHaveValue('Keep the draft')
  await expect(message).toBeEditable()
})

test('a corrected cancellation transcript waits for the owner to confirm the selected order', async ({ page }) => {
  await page.route('**/api/voice/transcribe', route => route.fulfill({
    json: { transcript: 'Please cancel Dia’s order' },
  }))
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  const order = page.locator('article').filter({ has: page.getByRole('heading', { name: /Riya/ }) })
  const sheet = page.locator('.sheet')
  const conversations = sheet.getByRole('combobox', { name: 'Conversation', exact: true })
  const riya = conversations.getByRole('option', { name: /^Riya/ })
  await conversations.selectOption(await riya.getAttribute('value') ?? '')
  await sheet.getByRole('combobox', { name: 'Review as' }).selectOption('cancel')
  await sheet.getByText('Voice input').click()
  await sheet.locator('input[type=file]').setInputFiles({
    name: 'synthetic.wav', mimeType: 'audio/wav', buffer: Buffer.from('RIFF' + 'x'.repeat(200)),
  })
  const transcript = sheet.getByRole('textbox', { name: 'Transcript', exact: true })
  await expect(transcript).toHaveValue('Please cancel Dia’s order')
  await transcript.fill('Please cancel Riya’s order')
  await sheet.getByRole('button', { name: 'Use transcript' }).click()
  await sheet.getByRole('button', { name: 'Review message' }).click()
  await expect(sheet.locator('blockquote')).toHaveText('Please cancel Riya’s order')
  const selection = sheet.getByRole('combobox', { name: 'Which order?' })
  await selection.selectOption({ index: 1 })
  await sheet.getByRole('button', { name: 'Cancel order', exact: true }).click()
  await expect(order).toContainText('confirmed')
  await sheet.getByRole('button', { name: 'Confirm cancellation' }).click()
  await expect(order).toContainText('cancelled')
  await expect(page.getByRole('heading', { name: 'Waiting for review' })).toHaveCount(0)
})

test('a flagged customer reply offers conditional text for review', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  const order = page.locator('article').filter({ has: page.getByRole('heading', { name: /Riya/ }) })
  await order.getByText('Customer reply', { exact: true }).first().click()
  const draft = order.getByLabel('Draft reply').first()
  await draft.fill('Guaranteed delivery and paid in full.')
  await order.getByRole('button', { name: 'Copy reply' }).click()
  await expect(order.getByRole('status')).toContainText('delivery, guarantee, payment')
  await order.getByRole('button', { name: 'Use conditional reply' }).click()
  await expect(draft).toHaveValue('I’ll check the order details and get back to you.')
})

test('voice follow-ups use owner review for an order change and mock claim', async ({ page }) => {
  let clip = 'Move the pickup to October 6 at 6 pm please.'
  await page.route('**/api/voice/transcribe', route => route.fulfill({ json: { transcript: clip } }))
  await page.goto('/')
  await page.getByRole('button', { name: 'Explore a sample week' }).click()
  const sheet = page.locator('.sheet')
  const order = page.locator('article').filter({ has: page.getByRole('heading', { name: /Riya/ }) })
  const conversations = sheet.getByRole('combobox', { name: 'Conversation', exact: true })
  await conversations.selectOption(await conversations.getByRole('option', { name: /^Riya/ }).getAttribute('value') ?? '')
  async function applyClip() {
    await sheet.getByText('Voice input', { exact: true }).click()
    await sheet.locator('input[type=file]').setInputFiles({
      name: 'sample.wav', mimeType: 'audio/wav', buffer: Buffer.from('RIFF' + 'x'.repeat(200)),
    })
    await expect(sheet.getByRole('textbox', { name: 'Transcript', exact: true })).toHaveValue(clip)
    await sheet.getByRole('button', { name: 'Use transcript' }).click()
    await sheet.getByRole('button', { name: 'Review message' }).click()
    await expect(sheet.locator('blockquote')).toHaveText(clip)
  }
  await applyClip()
  await sheet.getByRole('combobox', { name: 'Which order?' }).selectOption({ index: 2 })
  await sheet.getByLabel('Pickup in India (IST)').fill('2030-10-06T18:00')
  await sheet.getByRole('button', { name: 'Save and review price' }).click()
  await expect(order).not.toContainText('2030-10-06')
  await sheet.getByRole('button', { name: 'Approve change' }).click()
  await expect(order).toContainText('2030-10-06')

  clip = 'I just sent one hundred rupees.'
  await sheet.getByRole('combobox', { name: 'Review as' }).selectOption('claim')
  await applyClip()
  await order.getByText(/Mock payments/).click()
  await order.getByRole('combobox', { name: 'Claim message' }).selectOption({ label: clip })
  await order.getByLabel('Amount in rupees').fill('100')
  await order.getByLabel('Fictional payment reference').fill('voice-100')
  await order.getByRole('button', { name: 'Record payment claim' }).click()
  await expect(order).toContainText('₹100 · reported')
  await expect(sheet.getByRole('heading', { name: 'Follow-up message' })).toBeVisible()
  await expect(order).toContainText('₹300 due')
  await order.getByRole('button', { name: 'Verify receipt' }).click()
  await order.getByRole('button', { name: 'Confirm', exact: true }).click()
  await expect(order).toContainText('₹200 due')
})

test('hinglish voice selector shows currency and quantity guardrails while staying editable', async ({ page }) => {
  const capturedBodies: Record<string, unknown>[] = []
  await page.route('**/api/voice/transcribe', route => {
    capturedBodies.push(route.request().postDataJSON() as Record<string, unknown>)
    return route.fulfill({
      json: {
        transcript: 'Do Yatine cupcakes, ₹5000 advance aaj evening 5 baje',
        warnings: [
          {
            kind: 'ambiguous_quantity',
            label: 'Verify quantity choice — ambiguous or fused speech detected',
            matches: ['Do Yatine'],
          },
          {
            kind: 'currency_claim',
            label: 'Verify INR currency amount and digits carefully (e.g. ₹500 vs ₹5,000)',
            matches: ['₹5000'],
          },
        ],
      },
    })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Start a fresh workspace' }).click()
  const sheet = page.locator('.sheet')
  await sheet.getByText('Voice input').click()
  await sheet.getByLabel('Speech language').selectOption('hinglish')
  await sheet.locator('input[type=file]').setInputFiles({
    name: 'hinglish.wav', mimeType: 'audio/wav', buffer: Buffer.from('RIFF' + 'x'.repeat(200)),
  })
  const checks = sheet.getByRole('note', { name: 'Transcript checks' })
  await expect(checks).toContainText('Do Yatine')
  expect(capturedBodies[0]?.language).toBe('hinglish')
  await expect(checks).toContainText('₹5000')
  const transcript = sheet.getByRole('textbox', { name: 'Transcript', exact: true })
  await transcript.fill('che saat cupcakes')
  await expect(sheet.getByRole('button', {name: '6', exact: true})).toBeVisible()
  await sheet.getByRole('button', {name: '7', exact: true}).click()
  await expect(transcript).toHaveValue('7 cupcakes')
  await transcript.fill('chaar ya 5 cupcakes')
  await expect(sheet.getByRole('button', {name: '4', exact: true})).toBeVisible()
  await sheet.getByRole('button', {name: '5', exact: true}).click()
  await expect(transcript).toHaveValue('5 cupcakes')
  await transcript.fill('2 cupcakes, ₹500 advance aaj evening 5 baje')
  await expect(sheet.getByRole('note', { name: 'Transcript checks' })).toContainText('₹500')
  await sheet.getByRole('button', { name: 'Use transcript' }).click()
  await expect(sheet.getByLabel('Customer message')).toHaveValue('2 cupcakes, ₹500 advance aaj evening 5 baje')
  await expect(page.locator('article')).toHaveCount(0)

  await page.getByText('AI Reliability Lab', { exact: true }).click()
  await expect(page.locator('.r5-status-list')).toContainText('PENDING')
  await expect(page.locator('.r5-status-list')).toContainText('Regional-language speech accuracy')
})

test('Wispr stream shows interim text and keeps the final transcript editable', async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext()
      const destination = context.createMediaStreamDestination()
      const oscillator = context.createOscillator()
      oscillator.connect(destination)
      oscillator.start()
      const stop = destination.stream.getTracks()[0].stop.bind(destination.stream.getTracks()[0])
      destination.stream.getTracks()[0].stop = () => { stop(); void context.close() }
      return destination.stream
    }
  })
  await page.route('**/api/speech/status', route => route.fulfill({
    json: {items: [], provider: 'Wispr Flow', streaming: true},
  }))
  await page.routeWebSocket('**/api/voice/stream?*', ws => {
    ws.send(JSON.stringify({type: 'ready'}))
    ws.onMessage(message => {
      if (message === 'commit') {
        ws.send(JSON.stringify({type: 'final', transcript: 'Two cakes', warnings: []}))
      } else {
        expect(typeof message).not.toBe('string')
        expect(message.length).toBe(32000)
        ws.send(JSON.stringify({type: 'partial', transcript: 'Two'}))
      }
    })
  })
  await page.goto('/')
  await page.getByRole('button', {name: 'Start a fresh workspace'}).click()
  const sheet = page.locator('.sheet')
  await sheet.getByText('Voice input', {exact: true}).click()
  await expect(sheet.getByText('Record up to 45 seconds', {exact: false})).toBeVisible()
  await sheet.getByRole('button', {name: 'Record audio'}).click()
  await expect(sheet.getByText('Interim transcript · Two')).toBeVisible()
  await expect(sheet.locator('canvas.audio-waveform')).toBeVisible()
  await sheet.getByRole('button', {name: 'Stop recording'}).click()
  await expect(sheet.getByRole('textbox', {name: 'Transcript', exact: true})).toHaveValue('Two cakes')
  await expect(sheet.getByLabel('Customer message')).toHaveValue('')
  await sheet.getByRole('textbox', {name: 'Transcript', exact: true}).fill('Three cakes')
  await sheet.getByRole('button', {name: 'Use transcript'}).click()
  await expect(sheet.getByLabel('Customer message')).toHaveValue('Three cakes')
})

test('Qumi sends the corrected customer message and retries with the same ID', async ({ page }) => {
  const sent: {recording_id: string; transcript: string}[] = []
  await page.route('**/api/voice/qumi', route => {
    if (route.request().method() === 'GET') return route.fulfill({json: {enabled: true}})
    sent.push(route.request().postDataJSON())
    return sent.length === 1
      ? route.fulfill({status: 503, json: {detail: 'Retry Qumi'}})
      : route.fulfill({json: {inbox_id: 11, replayed: true}})
  })
  await page.goto('/')
  await page.getByRole('button', {name: 'Start a fresh workspace'}).click()
  const sheet = page.locator('.sheet')
  await sheet.getByLabel('Customer message').fill('Add 4 or 5 cakes')
  await sheet.getByRole('button', {name: 'Review message for Qumi'}).click()
  await sheet.getByLabel('Customer message').fill('Add 4 cakes')
  await sheet.getByLabel('Customer phone').fill('+919876543210')
  const send = sheet.getByRole('button', {name: 'Send to Qumi inbox'})
  await send.click()
  await expect(sheet.getByText('Retry Qumi')).toBeVisible()
  await send.click()
  await expect(sheet.getByText(/Qumi inbox #11/)).toBeVisible()
  expect(sent).toHaveLength(2)
  expect(sent[0].transcript).toBe('Add 4 cakes')
  expect(sent[0].recording_id).toBeTruthy()
  expect(sent[1]).toEqual(sent[0])
})
