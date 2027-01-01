# Phase 4 · Business operations

**PASS · 31 December 2026**

Implement mock claims and verification, partial payment, outstanding balances, refund obligations, preparation and fulfilment, scheduling, daily and weekly reports, priority tasks and a seven-day sample. The independent Golden Day targets are ₹2,480 due-order value, ₹1,520 received today, ₹960 outstanding, ₹300 refund review and zero recorded refunds. The alternative with three cupcakes must leave one liner and ₹940 due after ₹500.

Mandatory verification includes T18–T21, T29–T30, T34, T36–T37, the 20-product and 40-message sample, six historical days plus the current day, daily reconciliation, authorization, duplicate verification, stage consumption and all previous regressions. No external payments or messages.

## Implementation

Added backend/finance.py, backend/sample.py, migration 0005_payments.py, src/BusinessDay.tsx, tests/backend/test_finance.py and tests/browser/finance.spec.ts. Updated backend models, inventory, orders and readiness, client types, app, inventory, review, styles and PostgreSQL tests. No new dependency. The mock payment and refund records are separate from the order. Verified receipts alone count towards the balance. The server computes credit obligations after cancellation, overpayment or a price reduction. The approval check limits each pickup hour to 24 sample capacity units, with cakes using six.

The sample-week option creates an isolated workspace with 20 distinct products, 21 variants, ten customers, 40 messages and ten orders. Nine are fulfilled. Riya's ₹600 gift box has a prior ₹300 deposit. Opening stock includes four liners. The sample is synthetic. It does not provide measured customer behavior.

## Audit evidence

- The seven finance tests passed with `.venv/Scripts/python.exe -m pytest -q --tb=short tests/backend/test_finance.py`. They cover pending claims, duplicate references, repeat verification, rejection, excess payments, refund settlement, hour capacity, midnight and carry-over. The separate sample's seven daily receipts were ₹650, ₹840, ₹1,100, ₹350, ₹1,400, ₹1,050 and ₹0. Daily due totals reconciled with recorded orders.
- Golden Day used a controlled business clock on 5 May 2030 and the seeded deposit. The server calculated ₹2,480 in due orders, ₹1,520 verified, ₹960 outstanding, ₹300 refund obligation and ₹0 refunded. Four liners were consumed once. Rahul's pickup and Riya's refund remained visible on the following day. A fresh variation with three cupcakes gave ₹1,440 total, ₹940 outstanding and one liner available.
- `npm.cmd run browser` returned 14/14 in 32.8 s. At 390 px a reported ₹100 left the outstanding balance at ₹300. Only owner verification reduced it to ₹200. Reload preserved that result. `npm.cmd test` passed 3/3. `npm.cmd run build`, `npm.cmd run lint`, Ruff, Alembic current and check passed. Revision 0005 head.
- The isolated PostgreSQL audit returned 5/5, including two simultaneous verification attempts yielding one success and one conflict. Only one ₹100 receipt was counted. No database credentials were exposed. No external payment or communication was performed.

The daily summary is a live recalculation. Historical balances can change when a later receipt or cancellation is recorded. There is no frozen accounting close. The sample uses a simple fixed pickup capacity and modeled recipes. No genuine business-owner feedback has been recorded.

## Exit decision

`.venv/Scripts/python.exe -m pytest -q -rs` passed 63 tests, with 29 opt-in cases skipped in that invocation. All 29 ran separately. The isolated PostgreSQL audit passed five cases. The two live suites passed 24/24 in 103.33 seconds with one recovered Gemini 503. Commands are recorded in [Phase 3](PHASE_03.md). The Starlette deprecation warning remains. The 14 browser and three Vitest passes bring the total to 109 checks. Phase 5 authorized.
