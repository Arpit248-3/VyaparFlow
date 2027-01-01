# Phase F13 — Database Schema, PostgreSQL 18.3 Concurrency & Benchmark Audit

**Status:** Verified Locally (`alembic check = 0`, PostgreSQL `18.3` `8/8` passed, `40`-request concurrency benchmark `0` failures, `vyaparflow.db` integrity + FK clean)

---

## Schema & Data Integrity

- **Alembic Schema Version**: `0011` (`alembic check` exited `0` -> `No new upgrade operations detected` across both SQLite and freshly booted PostgreSQL `18.3`).
- **Pre-Existing `vyaparflow.db` Integrity & Manual WhatsApp Workspace Preservation**:
  - `PRAGMA integrity_check` = `[('ok',)]`
  - `PRAGMA foreign_key_check` = `[]`
  - Pre-existing manually tested workspace `6551e436-a76f-4620-829e-5b32b77d6493` (`Whisk & Bloom`) untouched cleanly: `orders=10`, `payments=11`, `refunds=0`, `whatsapp_inbound_events=1`, `proposals=41`.
  - Safe F0 preflight online SQLite hot backup archived cleanly in `.cache/backups/vyaparflow-f0-baseline.db`.

---

## Isolated PostgreSQL 18.3 Verification (`scripts/postgres_audit.py`)

Executed fresh ephemeral `initdb` PostgreSQL `18.3` cluster over `127.0.0.1` (`scram-sha-256`, random port) — **8/8 passed cleanly in 4.11s**:
1. `test_competing_approvals` — `with_for_update()` + atomic SQL stock guard prevent overselling under concurrency.
2. `test_shared_public_budget_across_connections` — PostgreSQL `on_conflict_do_update` enforces shared request budgets accurately.
3. `test_concurrent_identical_approval` — duplicate parallel approvals commit once and replay stored `turn.receipt`.
4. `test_concurrent_order_changes` — optimistic `Order.revision` rejects stale concurrent edits with `409`.
5. `test_rollback_after_reservation` — rollback leaves zero orphan `Reservation` rows or inflated `reserved` counters.
6. `test_simultaneous_claim_verification` — parallel verification threads cannot double-credit a claim or bypass `revision`.
7. `test_cancel_racing_preparation_commits_one_transition` — parallel cancel vs prepare transitions commit exactly one state cleanly.
8. `test_concurrent_razorpay_verify_and_webhook_no_double_credit` — simultaneous Checkout `/verify` and `webhook` never double-credit verified paise.

---

## Concurrency & Latency Benchmark (`scripts/workspace_benchmark.py`)

| Metric | Observed Post-Final-Edit Measurement |
| :--- | :--- |
| Concurrent Workers | `4` threads |
| Total Requests (`GET /api/bakery`, `GET /api/week`) | `40` |
| HTTP Failures | `0` |
| Median Latency (`p50`) | `100.4 ms` |
| Tail Latency (`p95`) | `220.18 ms` |
| Total SQL Queries Profiled | `440` |
| Median SQL Query Duration | `0.65 ms` |
