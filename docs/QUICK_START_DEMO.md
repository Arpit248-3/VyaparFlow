# Try VyaparFlow locally

From the VyaparFlow folder in Windows PowerShell, use Python 3.12, Node and uv. The first two commands install the locked dependencies. If dependencies are already installed, start with the last command.

```powershell
npm.cmd ci
uv sync --locked --cache-dir .cache/uv --link-mode copy
npm.cmd run local
```

Open [VyaparFlow at 127.0.0.1:5173](http://127.0.0.1:5173). Use fictional details throughout. Payments run in Local Simulated Mock or Razorpay Test Mode only (`rzp_live_` is hard-blocked).

- **Explore a sample week** opens Whisk & Bloom with 20 distinct products across 21 catalogue entries, 40 customer messages and 10 orders. Today displays four balanced KPI cards (including live **Catalogue Readiness**), interactive 7-day charts, **Workspace tour** (5-step walkthrough), and Riya’s ₹600 pickup (`₹0` verified today, `₹300` currently unpaid; her `₹300` advance was verified yesterday).
- **Start a fresh workspace** opens the same catalogue and opening stock with no orders or payments. Open **Intake → Try an example message** and choose **Cake order**. It fills Ananya, one 1 kg eggless chocolate cake, a dated 5 pm pickup and the inscription. Choose **Review message** and confirm the fields. At **Save and review price**, expect ₹800. Only **Approve order** books it.
- Switch themes anytime using the header swatch pills (**Saffron Patisserie**, **Berry Velvet**, **Emerald Bazaar**, **Royal Peacock**, **Midnight Ganache**) and collapse/expand the sidebar with `[`. On **Settings → Reset Demo Workspace**, type `RESET` to reseed an isolated sample session cleanly (disabled when `APP_ENV=production`).
- If an existing workspace already opens, keep its window. Use a separate private browser session to return to the two choices. Tabs in the same browser session share the same bakery. Use a separate browser profile, or close all private windows before starting a new private session after a practice run.

## Run the Golden Day

Open a new **Explore a sample week** workspace. The date shown on Today is the business date. The script below assumes 17:00 and 18:00 IST are still ahead. If starting later, use two future times today in different hours, or run the exact rehearsal earlier in the day. Keep this workspace through the end.

|Step|What to enter and choose|What you should see|
|---|---|---|
|1. Clarify a request|Open **Intake**. Enter **Ananya** and “Kal shaam pickup, 1 kg eggless chocolate cake. Happy Birthday Aarav likhna.” Choose **Review message**.|The original message stays visible. Review asks for a specific pickup.|
|2. Approve the cake|Choose one **Eggless chocolate cake · 1 kg**, today at 17:00 IST and the inscription **Happy Birthday Aarav**. Choose **Save and review price → Approve order**.|One ₹800 confirmed order, with the inscription. It is still there after reload.|
|3. Review a change|Choose Ananya’s conversation. Type “Actually make the cake 1.5 kg and add 6 chocolate cupcakes. Keep the same pickup and inscription.” Choose **Review message**. Select the existing order if asked and check both lines before saving.|₹1,680 proposed, two liners short and approval disabled. The original ₹800 order is still confirmed.|
|4. Resolve the shortage|Simulate the customer agreeing to four cupcakes. Change six to four in the proposal, save and approve the change.|₹1,520 and four liners reserved. The kitchen slip keeps the pickup and inscription.|
|5. Check a payment claim|In Ananya’s conversation choose **Review as → Payment claim**. Enter “Maine 500 advance bhej diya.” In **Orders → Ananya → Mock payments**, select the claim, enter 500 and reference `demo-500`, and record it. Then choose **Verify receipt → Confirm**.|A reported claim leaves ₹1,520 outstanding. After verification it becomes ₹1,020.|
|6. Cancel a pickup|Open **Orders → Riya → Cancel order → Confirm cancellation**.|Riya is cancelled. Her ₹300 deposit appears under refunds to review. Leave the refund pending for this rehearsal.|
|7. Book Rahul|Choose **Intake → New conversation**, enter **Rahul** and “Please pack 12 classic brownies for pickup at 6 pm.” Review and set twelve classic brownies for today at 18:00 IST. Save and approve.|One ₹960 confirmed pickup.|
|8. Finish the day|Record and verify Ananya’s remaining ₹1,020 with reference `demo-1020`. For each order choose **Start preparation → Confirm preparation → Mark ready → Confirm**. Choose **Mark picked up → Confirm** for Ananya only. Reload.|Ananya is fulfilled, Rahul is ready and Riya is cancelled.|
|9. Reconcile|Open **Reports** (and **Payments** / **Kitchen** / **Customers**) in the collapsible sidebar or bottom mobile dock. Inspect Today's `₹2,480` pickup value, `₹1,520` verified, `₹960` unpaid, `₹300` refunds to review and `₹0` refunded. Click any **Catalogue** card to open its Product Detail Drawer with live Recipe BOM bottlenecks and Allergen Matrix; test **Inbox → WhatsApp Connections & Import** for offline `.txt`/`.zip` parsing.|Today shows ₹2,480 pickup value, ₹1,520 verified, ₹960 unpaid, ₹300 refund review and ₹0 refunded. Consumption is 302 g cocoa, 950 g flour and four liners with zero active reservations.|

For a voice trial at step 3, open **Voice input → Record audio**, say the revision and stop recording. Review and edit the transcript, select **Use transcript**, then **Review message**. Recording sends the fictional clip to Groq Whisper or Gemini. If speech is unavailable, type the message and fill any missing fields in the same review form. If a duplicate example is selected in Intake, review the warning and reject the extra proposal.

Production admits 12 provider-budget units per workspace per UTC minute. Each submitted message reserves three units and a transcription reserves one or two, depending on fallback settings. If the app gives a retry delay, wait for it and continue in the same workspace. For an offline rehearsal use the form’s manual product, quantity, pickup and notes controls, and label the AI step as manual. The [storyboard](DEMO_STORYBOARD.md) shows where to disclose time cuts in a recording.

## Find records and evaluation evidence

- **Inbox** shows conversations and the original customer wording. **Stock** shows ingredient balances and reservations. Open **Catalogue** from the sidebar or **More**, and search for `eggless chocolate` to see both sizes at their actual catalogue prices. A product’s ingredient estimate does not reserve stock or check a pickup time.
- Open **Reliability Lab → Technical evidence** to see the dated 24-case report and the repeated challenges. Download the labelled results if you want to inspect the cases. The [AI evaluation](AI_EVALUATION.md) describes the datasets and where they overlap.
- See the [manual checklist](MANUAL_VERIFICATION.md) for testing a physical microphone or inviting a baker. The local rehearsal used synthetic audio.
