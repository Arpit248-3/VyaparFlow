# Demo storyboard · 2 minutes 45 seconds

Use the [beginner walkthrough](QUICK_START_DEMO.md) for the full sequence, including the payment and fulfilment actions that the recording would cut past. With production admission enabled, wait for the displayed retry delay if the message and transcription requests reach the per-minute budget. Keep the same rehearsal workspace through reconciliation.

## Recording sequence verified in Chromium

Use one private window and **Explore a sample week**. Start before 17:00 IST on the displayed business date. For a later rehearsal choose two future times today in separate hours. Keep the same workspace through the close so Riya’s prior deposit is available. Record the intermediate actions separately and label the cuts. The running app starts with four liners and ten seeded orders.

|Time|Screen and exact input|Expected result|
|---|---|---|
|0:00–0:20|Today → Intake. Enter Ananya and “Kal shaam pickup, 1 kg eggless chocolate cake. Happy Birthday Aarav likhna.” Select Review message.|The source appears. The ambiguous pickup needs a date and time.|
|0:20–0:45|Choose today at 17:00 IST, one 1 kg eggless chocolate cake and “Happy Birthday Aarav”. Save and review price → Approve order. Reload.|One Ananya order at ₹800.|
|0:45–1:20|Choose Ananya in Conversation. Open Voice input and record “Actually make the cake 1.5 kg and add 6 chocolate cupcakes. Keep the same pickup and inscription.” Correct the transcript, choose Use transcript and Review message.|The preview shows ₹1,680, two missing liners and disabled approval. If needed, select the existing order, enter the two lines and save.|
|1:20–1:45|Read the fictional agreement aloud, “Haan, 4 cupcakes theek hain.” Change six to four in the same draft, save and approve.|₹800 → ₹1,520. The kitchen slip retains pickup and inscription. Four liners are reserved.|
|1:45–2:10|Review as Payment claim. Enter “Maine 500 advance bhej diya.” In Ananya’s Mock payments select that claim. Enter 500 and reference `demo-500`. Record, then Verify receipt → Confirm.|Reported leaves ₹1,520 due. Verified leaves ₹1,020.|
|2:10–2:35|Cut from the intermediate steps below to Today → Day reconciliation. Show the date and Needs attention.|₹2,480 pickup value, ₹1,520 verified, ₹960 unpaid, ₹300 refund review, ₹0 refunded. Four liners consumed.|
|2:35–2:45|Open AI Reliability Lab → Technical evidence.|Show the earlier dated evaluation and explain that it used fictional examples.|

**Intermediate steps for the cut.** Cancel Riya’s order and confirm. Start a new conversation for Rahul. Enter “Please pack 12 classic brownies for pickup at 6 pm.” Set today at 18:00 IST, save and approve ₹960. In Ananya’s payments record and verify ₹1,020 with reference `demo-1020`. For Ananya and Rahul, confirm Start preparation and Mark ready. Confirm Mark picked up for Ananya only. Reload and check the day.

The rehearsal used synthetic microphone audio and edited the transcript to the exact revision above. A real recording should show the actual spoken input and edits. The target duration is an editing plan. A playable recording remains pending.

## Earlier outline

Use fictional bakery data. Record actual interactions with the business date visible. Disclose any resets or time cuts. On the recording day, state which checks are running locally or on the authorized preview.

|Time|Action|Evidence on screen|
|---|---|---|
|0:00–0:20|Open Whisk & Bloom. Paste a Hinglish request for an eggless cake with an inscription and “kal shaam.”|Customer source and missing pickup time.|
|0:20–0:45|Enter the clarified pickup time in IST. Save the quote, approve the order and reload.|₹800 order, confirmed status and preserved inscription.|
|0:45–1:20|In the same thread, add the customer’s voice revision. Review the transcript and try the requested six cupcakes.|Edited transcript, revision preview and two missing liners. The original order stays confirmed while the baker reviews.|
|1:20–1:45|Use the fictional customer’s agreement to four cupcakes and the 1.5 kg size. Save and approve.|₹800 → ₹1,520, reservation change, same pickup and inscription.|
|1:45–2:10|Record a fictional ₹500 claim and confirm it in Mock payments.|₹1,520 order value, then ₹500 verified and ₹1,020 outstanding.|
|2:10–2:35|Follow the remaining Golden Day steps, or cut to the labelled reconciled fixture with the business date visible.|₹2,480 due orders, ₹1,520 verified receipts, ₹960 outstanding, ₹300 refund obligation and ₹0 refunded.|
|2:35–2:45|Open AI Reliability Lab and show the run date and scope.|Measured fictional-case results. State the actual device and owner verification status.|

Check the initial sample date, stock and recordings beforehand. Use [the Golden Day test result](phases/PHASE_04.md) to verify the figures. The storyboard is a recording plan. A recording and playable link are pending.

## Earlier walkthrough and practice checks

1. Start with [local setup](../README.md) and open a new private browser session. Select **Explore a sample week** for 20 distinct products, 40 synthetic messages and seven days of payments. This creates a separate workspace, so existing orders stay intact.
2. Open Riya’s order from **Needs attention**. Compare her ₹300 verified deposit and ₹300 outstanding. On a practice run, use **Payments** to record an unverified ₹100 claim, confirm the balance stayed at ₹300, then verify the receipt and check the new ₹200 balance.
3. In another private session, start the Golden Day run with Explore a sample week. Use the first-order and revision steps above at a future time today. Four liners limit the six-cupcake request. Keep the approved cake unchanged until the customer accepts the quantity and the owner approves it. Verify and download the mock receipt only after review.
4. Verify the independent expected Golden Day totals with `.venv/Scripts/python.exe -m pytest -q tests/backend/test_finance.py -k golden_day`. Use the test as an independent ledger check rather than a replacement for recording real app interactions. Open **Day reconciliation** to show the order stages, preparation consumption and active reservations.
