# Stakeholder impact

|Stakeholder and manual problem|Implemented solution|Expected benefit and measured evidence|Adoption challenge and next step|
|---|---|---|---|
|Owner reconstructs order changes from chat|Selected conversation, source-linked review, revised order|The live three-message check retained the inscription and pickup and produced one ₹1,520 order. Time savings are unmeasured.|Selecting the correct thread takes care. Test similar names and long histories.|
|Customer receives an unsupported stock promise|Recipe checks and a conditional quantity suggestion|Six cupcakes with four liners produced a shortage of two in the local tests. The owner must obtain agreement before substitution.|Recipe setup must reflect actual stock. Test a physical recount.|
|Kitchen staff receive obsolete instructions|Revision number, product lines, notes and preparation action|Local tests preserved the latest fields and consumed reserved ingredients once. No staff trial has occurred.|A printed slip may become stale. Test versioned handoffs before wider adoption.|
|Owner loses track of deposits and refunds|Mock verification and reconciliation|A browser test preserved ₹300 due after a ₹100 claim and reduced it to ₹200 after verification. No measured adoption outcome yet.|Check unverified claims, partial payments and cancellation with a fictional day.|
|Owner searches the ledger for a blocked request|Exception links open the relevant review, order or payment panel|Keyboard tests passed at 320 and 1440 px using 125% text scaling. Search time and physical-device use are unmeasured.|Observe whether first-time owners find and clear exceptions without prompting.|
|Owner needs to find an order or explain a change at pickup|Searchable orders by customer or item, stage filters and a timestamped order timeline|The browser test narrowed to one order, opened it from the exception list and downloaded the correct simulated receipt. Time savings are unmeasured.|Ask the baker to retrieve a customer’s revision and explain the latest pickup and balance.|

## Repeatable owner session

Invite one home baker for a voluntary ten-minute trial. Explain that the data is fictional and ask separately for consent to record or quote. Use anonymous notes. Ask the owner to first show their usual method for handling a last-minute change. Then use a sample bakery and ask the owner to enter a cake order, revise it with six cupcakes, identify the shortage, and explain what still needs confirmation. Then add a reported advance and an end-of-day balance task.

Record the method, elapsed time including paste, fields corrected, help needed, task completion, errors and the owner's exact suggestion. Compare paired observations only. Repeat one task after fixing the largest issue. See [feedback](USER_FEEDBACK.md) for actual participation. No external owner trial has been completed.

## Interaction observations

On an open sample week, one manual order took eight form interactions in the automated walkthrough. The operator fills name and message, requests review, chooses a product, enters quantity and pickup, saves the quote and approves. An inscription adds another field. These are form actions, excluding navigation, scrolling, reading, keystrokes and the customer's reply.

A pickup-time change in the selected thread took six actions. Enter the follow-up, review, select the existing order, change its time, save and approve. One headless Chromium run at 390 × 900 with local SQLite, cached page state and providers disabled measured 706 ms from starting the automated fill to the updated 18:00 order becoming visible. This measures automation and local response time. Human completion time and savings are unknown.

A baker can reach Riya's outstanding balance in two activations, **Needs attention** then **Open payments**. The daily summary shows pickup value and verified receipts separately. For an exception, check whether the participant can identify the shortage and explain why the original booking still stands. Record any assistance and whether the distinction between verified receipts and pickup value is clear.
