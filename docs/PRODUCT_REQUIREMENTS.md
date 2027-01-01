# Product requirements

The owner pastes a fictional message and reviews a proposal before any booking. The independent project prioritizes the first complete workflow and the Golden Day reconciliation. See [feature status](FEATURE_STATUS.md) for current progress. The following additions define the acceptance requirements. They preserve the existing phase order and the original planning folder.

## Phase 2 · Conversation and evidence

- Support multiple products per order. Parse additions, replacements and removals as line edits. Preserve unchanged quantities, variants, notes and price snapshots. Require review for ambiguous targets and last-item removal. Verify the Golden Day cake and cupcake revision and an independent variation.
- Attach field-level evidence to every customer-supplied value. Validate the source message belongs to the same workspace and thread, verify the quoted span against the original text, and distinguish owner corrections from customer evidence. Missing or mismatched evidence requires clarification before approval.
- Evaluate independently authored English, Hindi and Hinglish messages. Freeze expected outcomes before running the model. Score intent, required fields, ambiguity handling and wrong-target writes by provider and language. Keep failed calls in the attempted denominator. Use the targets in 09_AI_EVALUATION.md.

## Phase 3 · Transaction safety

- Run reservation, approval, modification and cancellation tests against isolated PostgreSQL with separate connections and coordinated competing requests. Check that exactly one last-stock approval succeeds, retries keep the original receipt and failures roll back every affected record. Verify multi-line stock and price changes in one transaction.
- Begin the Workflow Safety Lab with property-based stateful tests. Generate sequences of edits, decisions, retries, cancellations and failures. Compare against independent expected balances, retain minimal failing sequences and replay those cases as regressions.

## Phase 4 · Kitchen and business handoffs

- Add a deterministic attention queue for missing information, duplicate requests, stock, pickup and capacity conflicts, payment claims, reminders and pending approvals. Identify the affected record, consequence and next available action. Show before-and-after prices, reservations, timing and remaining balances.
- Seed a separate, reproducible seven-day sample with at least 20 distinct products and 40 fictional messages. Reconcile stock, payment and refund ledgers against independent expectations. Confirm that unresolved work remains visible after midnight.

- Bind prep slips, pickup summaries and payment reviews to the approved order revision. Show changed and unchanged requirements. Reject stale actions, require acknowledgement of material changes and test stale tabs and reopened slips. Keep payment data out of kitchen-only views.

## Phase 5 · Unsupported promises and voice

- Extend editable voice transcripts to order actions, cancellation requests, mock claims and read-only pending or daily summaries. Keep all mutations behind the same owner decision boundary. Generate copyable customer replies for clarification, confirmation and payment reminders. External delivery is outside the project.

- The Unsupported Promise Detector checks proposed replies against approved orders, available stock, delivery scope, payment records and preparation capacity. Flag unsupported claims such as guaranteed delivery, allergy assurances or verified payment without evidence. Offer a conditional reply and require owner review.
- Voice-to-business intake requires explicit recording consent, an editable transcript and the same validation and approval path as pasted text. Test noisy audio, mixed language, ambiguous quantities, revoked permission and transcription failure. Document retention and provide text entry when voice is unavailable.

## Phases 6–8 · Verification and release

- Add a reliability area with an owner summary and technical evidence view. Report measured values from reproducible held-out tests. Verify provider error rates, latency, extraction and unsafe writes. Do not mix synthetic demonstration data with actual evaluation results.
- Document the final OD-06 evidence matrix and a two-to-three-minute storyboard. Include a messy Hinglish request, missing fields, human approval, voice revision, conflict detection, a simulated receipt and daily reconciliation.

- Phase 6 checks voice, evidence and revision review on mobile and desktop, including keyboard access and readable failure states.
- The owner explicitly separated the local development and hosted release tracks on 1 January 2027. The Phase 6 local gate covers the built app, database, AI and local production smoke checks. The deployed smoke remains mandatory for hosted release and is pending in the release track. [Phase 6 report](phases/PHASE_06.md)
- Phase 7 extends the Workflow Safety Lab to payment, refund, stock consumption and day-close invariants. Reconcile generated sequences with independent calculations. Repeat the hardest AI cases three times and report raw fractions, latency, retries, errors and observed costs. Require zero unsafe writes.
- Phase 8 includes the exact commands, dataset revisions, provider configuration, database verification evidence and unresolved limitations in the release handoff.

## Hosted release track

The hosted gate requires an approved GitHub repository, an isolated Neon database, a protected Vercel preview, deployed smoke evidence and the applicable device and publication checks. The local gate uses a disposable PostgreSQL database and the production ASGI entrypoint. See [deployment setup](DEPLOYMENT.md).
