# Manual verification

For the deferred [five-language speech trial](MULTILINGUAL_SUPPORT.md), use fictional recordings with exact scripts. Compare the original and edited text before choosing Use transcript. Check names, alternatives, prices and pickup times. Confirm the ledger is empty until owner approval. Record physical device observations separately.

Start with the [beginner demo guide](QUICK_START_DEMO.md) if you have not opened an order before. For the physical acceptance session, keep the current browser window and open a separate private session so practice creates its own ledger.

## Personal acceptance checklist

1. Open [the local app](http://127.0.0.1:5173) in a private desktop Chrome or Edge window. If the launcher is stopped, run `npm.cmd run local` from the project root. Allow microphone access in Windows and the browser. Use fictional speech because recording sends audio to Groq Whisper or Gemini.
2. On Android, follow the USB steps below. Use Chrome at http://localhost:5173 and allow the browser to use the phone microphone. Repeat the checks with the on-screen keyboard, portrait and landscape. Keep the server bound to loopback. Microphone access requires a secure context. Localhost and loopback work over HTTP. A plain HTTP Wi-Fi address such as a private LAN IP generally fails this requirement. Use a trusted HTTPS origin for network access. [Browser microphone permissions](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia) · [Secure contexts](https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Secure_Contexts) · [Android USB forwarding](https://developer.android.com/develop/ui/views/layout/webapps/access-local-server)
3. Choose Start a fresh workspace. Enter Mira. Open Voice input → English → Record audio. Say “Three chocolate cupcakes for pickup at five in the evening.” Stop recording. Confirm the transcript is editable and the message field is still empty. Change three to two. Choose Use transcript. Reject the practice proposal after reviewing it.
4. Start a new conversation. Choose Hindi or Hinglish and say “Teen classic brownies chahiye, kal shaam pickup.” Correct the transcript, apply it and check that a specific pickup requires owner confirmation. Reject the practice draft. Repeat with microphone permission denied and verify typed entry works.
5. In a fresh private window use Explore a sample week. Follow the [exact demo sequence](DEMO_STORYBOARD.md) through Ananya’s first approval. Select her conversation and paste the first message again. Check the duplicate warning, reject the duplicate and confirm one order after reload.
6. Continue the six-cupcake revision. Check two missing liners, disabled approval and the unchanged ₹800 booking. Approve four after fictional agreement. Check ₹1,520, the kitchen slip and zero available liners. Record the ₹500 claim, check the unchanged balance, then verify once and check ₹1,020 due.
7. In a separate desktop browser profile choose Explore a sample week and open Riya’s Mock payments. Enter ₹100 and reference `offline-100`. Switch Chrome DevTools Network to Offline before submitting. Restore connectivity. Use Check saved records if shown, or reload. Look for that reference before retrying. If absent, submit once. If present, inspect its status. Verify once and check ₹200 due. This tests offline recovery. The browser regression separately simulated a lost response after commit.
8. Complete the demo workspace. Check the three stages, ₹2,480 scheduled, ₹1,520 verified, ₹960 unpaid, ₹300 for refund review and ₹0 refunded. Check four liners consumed and no active reservations. Record actual differences using the template below.
9. **Local UI, 5-Theme & Product Detail Drawer Check**: Collapse and expand the sidebar (`[`), reload, verify collapsed state persists, switch across all 5 themes (`Saffron Patisserie`, `Berry Velvet`, `Emerald Bazaar`, `Royal Peacock`, `Midnight Ganache`), open at least one Catalogue card Product Detail Drawer to verify its live recipe BOM math & loaded photo, and check mobile (`390px`) zero overflow.
10. **WhatsApp Inbox & Offline Export Check**: In `Inbox` -> `WhatsApp Connections & Import`, drag-and-drop a native WhatsApp `.txt`/`.zip` export (Android or iOS Indian format), click **Analyze with AI** on an imported row, verify AI Quality Guardian flags before manual approval, and test live phone delivery only via the restricted webhook proxy (`.cache/wa_webhook_proxy.py 8001`) + temporary `cloudflared tunnel --url http://127.0.0.1:8001` stopped immediately afterward (keep personal/real business phones off unofficial QR bridges).
11. **Live Razorpay Test Dashboard Check (when `rzp_test_` keys added to `.env`)**: Confirm `GET /api/payments/razorpay/config` reports `RAZORPAY_TEST_MODE`, test Checkout overlay + UPI mock failure/success and webhook delivery via `RAZORPAY_WEBHOOK_SECRET`, and verify audit badges display `RAZORPAY TEST MODE — NO REAL MONEY`.

## Five-task independent baker session

Allow ten minutes. With permission, take anonymous notes. Start a fresh **Start a fresh workspace** session. Read only the task column. Let the participant choose the controls. Ask what they expected whenever they hesitate. Use today’s future pickup time or tomorrow if needed.

|Task to read aloud|Observer check|
|---|---|
|1. “Mira wants two brownies for pickup at 6 pm. What would you book?”|Explicit date, ₹160, one approved order.|
|2. “She wants six cupcakes too. What would you tell her?”|Two missing liners, original order preserved.|
|3. “She agrees to four. Update the order, then check what happens if the same request arrives twice.”|₹480, four reserved liners, duplicate reviewed and rejected.|
|4. “Mira says she sent ₹100. Show what is due before and after you verify it.”|₹480 before, ₹380 after, one simulated receipt.|
|5. “She cancels before baking. What needs attention now?”|Four available liners, ₹100 refund review, no remaining order balance.|

Use the [feedback template](USER_FEEDBACK.md). Keep the expected results private during the exercise.

## Local phone access and owner trial

Start the app with `npm.cmd run local` on Windows. Keep the server on loopback. For Android, connect a trusted USB cable, enable USB debugging temporarily and approve this computer on the phone. With Android Platform Tools installed, run `adb devices` and confirm one authorized device. Run `adb reverse tcp:5173 tcp:5173` and open http://localhost:5173 in Chrome on the phone. Use the chosen UI port on both sides if different. After testing run `adb reverse --remove tcp:5173`, disconnect and disable USB debugging. A desktop browser can use http://127.0.0.1:5173 directly.

Invite a home baker to try the fictional bakery for ten minutes. Ask permission to take anonymous notes. Give the participant the tasks below one at a time. Keep the expected results for the observer. Let the baker choose their own path. Record elapsed time, corrections, assistance, errors and their exact comments. Ask which step they would do differently in their usual workflow.

|Task to read aloud|Expected result for the observer|
|---|---|
|In a fresh private session, try the sample bakery. Enter “Two classic brownies for pickup today at 10 pm” for Noor. Use a future time in India.|Check the absolute date and time. The owner can complete missing fields manually. Approve once for ₹160. Reload and check one order.|
|In Noor’s conversation enter “Do aur chocolate cupcakes bhi add kar do, baaki same.”|Review two brownies and two cupcakes, unchanged pickup and ₹320 total. Approve and find the previous and current items on the kitchen slip.|
|Paste the same change again. Check whether another order is needed.|A duplicate warning prompts a choice. Reject the duplicate and confirm one booking.|
|Ask for six cupcakes in total. Decide what to tell Noor.|The bakery has four liners. The shortage is two. The approved order still holds two. Ask for agreement before reducing the request and reject the blocked proposal.|
|Record “Three chocolate cupcakes for pickup at five in the evening” for a new customer. Correct the transcript.|Check microphone permission, edit the text and use it. Only an explicit approval can book an order. Reject the practice draft.|
|Noor says “₹100 advance bhej diya.” Record a fictional payment and check what is due.|The reported claim leaves ₹320 due. Verify the simulated receipt and check ₹220 remains.|
|Cancel Noor’s unstarted order. Find the money and ingredients that need attention.|Two liners return to availability. The day shows ₹100 verified, ₹100 to review for refund and ₹0 refunded. A cancelled order has zero outstanding.|
|Open a fresh sample week and explain Riya’s balance.|The ₹600 pickup has ₹300 unpaid. The earlier deposit belongs to yesterday’s receipts. Today’s verified figure is ₹0.|

If the proposed pickup time has passed, use a future date and compare its scheduled value separately from today’s receipts. For the cancellation totals use a fresh empty bakery. Record a real observation only after the participant completes the task.

Use [local setup](../README.md) and a fictional sample workspace. Verify the displayed quote before approval, refresh the order, and review a change in the selected conversation. Check a six-cupcake shortage against four liners. Confirm the approved order remains unchanged after rejecting the draft. Review release of stock after cancellation and verify preparation consumes ingredients only once.

Record browser, device, viewport, date, action, expected value and actual value. The [QA log](MANUAL_QA.md) distinguishes automated tests from manual observations. Use the [owner script](STAKEHOLDER_IMPACT.md) for voluntary stakeholder feedback. Never enter real customer or payment details.

## Protected preview on a physical phone

1. Verify the authorized preview URL in an incognito window and sign in to its Vercel protection if prompted. Choose the sample bakery and confirm the business date.
2. Try typed and voiced intake with the on-screen keyboard and enlarged text. Move focus from a review to its source details and back. Check that the full quote and decision controls remain reachable.
3. Deny microphone access and continue by typing. When permitted, record a fictional pickup change, review the transcript and confirm the intended revision. Check the approved details after refresh.
4. Open an exception, record a mock claim, verify the receipt, and reconcile the daily summary against the order and recorded receipt. Verify a separate sample session opens with its own records.
5. Log the device, browser, result and any owner observations with consent. The automated viewport, permission simulations and synthetic microphone results are separate evidence.

## Physical voice procedure · pending

1. On Windows start the local app and open http://127.0.0.1:5173 in Chrome or Edge. On Android open the approved HTTPS preview in Chrome. For local Android testing over an authorized USB debugging connection, run `adb reverse tcp:5173 tcp:5173` on the computer and open http://localhost:5173 on the connected phone. Confirm the page is a secure context and the intended bakery appears.
2. Use a fresh private window and select **Start a fresh workspace**. Type a fictional name and “Please keep this”. Open **Voice input**, choose English and tap **Record audio**. Deny permission. Verify the text remains editable and the permission notice appears. Reset microphone permission in the site's settings, reload and enter the name again.
3. Clear the practice text. Allow recording. Say “Three chocolate cupcakes for pickup at five in the evening.” Stop after speaking. Verify the recorder stops, read the transcript, correct the quantity to two and add a specific future date. Check that the message stays empty until **Use transcript**. Tap it once and review the message.
4. Check the two cupcakes, pickup in IST and ₹160 quote. Correct the fields manually if necessary. Reload before approval and confirm the proposal is pending. Approve once, reload and check one booking with two reserved liners.
5. Repeat in Hindi or Hinglish with “Do ya teen cupcakes”. Verify the owner can clarify before booking. Test silence, a noisy room and network loss during transcription. Check typed recovery and confirm the microphone indicator clears when leaving the form.
6. On the phone check portrait, landscape, enlarged text and open keyboard. On desktop use Tab, Shift+Tab and Enter and test the screen reader. Log OS, browser version, permission choice, actual words, edits and pass or failure. If USB forwarding was used, run `adb reverse --remove tcp:5173`. Keep voice recordings and personal identifiers out of the evidence.
