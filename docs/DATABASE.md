# Database

Revision 0005 adds payments and refunds. Payment references are unique per workspace. Receipts are counted by verified_at. Refund settlements have separate recorded_at values. Outstanding and refund obligations are derived from the current order, verified receipts and refunds. Historical sample events use UTC timestamps and shop-local pickup times.

Revision 0004 adds ingredient counts, recipe coefficients, active reservations, order stage and request-keyed action history. A check constraint enforces on_hand ≥ reserved ≥ 0. Reservation rows refer to both the order and ingredient in the same workspace. Stock operations use integer grams and pieces. Preparation consumes reserved quantities while cancellation before preparation releases them.

Revision 0003 adds threads, turns, an order revision and JSON item snapshots. Each turn links a workspace-scoped proposal to a thread and optionally to a target order. A unique workspace and import key protects exact retries. Earlier proposals receive individual threads to avoid merging names. Older single-line orders can be read from their original proposal. Approved turns retain a receipt for repeated decisions. Downgrade discards the new history and is reserved for disposable databases.

Revision 0002 adds owner_sessions, products, proposals and orders. Session hashes expire after seven days. Products use workspace and SKU as a composite key. Proposals retain source text, version, status and quoted unit price. Orders snapshot the approved details and total in paise. Composite foreign keys enforce same-workspace relationships. A unique proposal reference prevents duplicate orders. Pickup is a local ISO minute string interpreted in Asia/Kolkata.

Revision 0001 creates workspaces with a string primary key, name, timezone, currency and creation timestamp. SQLite connections enable foreign keys. Use Alembic to upgrade before starting the API. Migration credentials can be separate from runtime access. Downgrading to base drops the table and is suitable only for disposable test databases. Back up the local file while the app is stopped.
