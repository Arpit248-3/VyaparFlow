# API

POST /api/voice/transcribe accepts base64 audio, a WAV, WebM or Ogg MIME type, and en-IN or hi-IN. It accepts up to 1 MiB of decoded audio and returns editable text. Empty or invalid audio returns 422. Provider failure returns 503. The app keeps audio in request memory and sends it to Gemini for transcription.

POST /api/questions returns pending orders, today’s totals or an unknown response from the current workspace. POST /api/replies/check checks supported claim patterns. It accepts optional order_id, revision and outstanding_paise and returns 409 if the supplied order revision or balance is stale.

POST /api/messages accepts review_as with cancel or claim for an existing conversation. POST /api/orders/{id}/stage accepts the cancellation message_id from that order’s conversation. Confirming cancellation resolves the message in the same transaction.

POST /api/demo/sessions?sample_week=true creates a separate sample workspace. POST /api/orders/{id}/claims takes amount_paise, a fictional reference, request_key and an optional same-thread message_id. POST /api/orders/{id}/claims/{claim_id}/decision requires a revision, request_key and verify or reject. POST /api/orders/{id}/refunds records a simulated refund within the obligation. The stage endpoint also accepts ready and fulfil. GET /api/day and GET /api/week accept an optional business_date in YYYY-MM-DD format and return live calculations in Asia/Kolkata.

GET /api/stock returns on-hand, reserved and available counts. POST /api/stock/movements requires ingredient, signed adjustment, reason and request_key. POST /api/orders/{id}/stage requires revision, action and request_key. The allowed actions are prepare and cancel. Cancellation after preparation also requires acknowledge_consumption. GET /api/history returns the scoped operational record. Draft previews show ingredient impact and feasible quantities.

Phase 2 adds GET /api/inbox and a threads list to GET /api/bakery. POST /api/messages accepts import_key and thread_id alongside customer and source. An import key is scoped to the workspace. Matching retries return the existing proposal and a changed body returns 409. Without a thread ID the server creates a new conversation. A thread ID must match the authenticated shop and customer.

PATCH /api/proposals/{id} accepts items with sku and quantity, target_id for a selected order, and separate_order for explicit duplicate resolution. The first line must match the legacy sku and quantity fields. A proposal may include a question, source evidence and a base revision. Approval of a change replaces the reviewed snapshot only if the target revision still matches. An identical retry returns the stored receipt.

POST /api/demo/sessions issues a seven-day HttpOnly cookie. GET /api/bakery returns the current catalogue, drafts and confirmed orders. POST /api/messages takes customer and source. PATCH /api/proposals/{id} takes version, sku, quantity, pickup and notes. POST /api/proposals/{id}/decision takes version and action, either approve or reject. Repeating an identical approval returns the same receipt. Writes require X-VyaparFlow with value 1. Missing sessions return 401, inaccessible drafts 404, stale versions 409 and invalid input 422.

GET /api/health returns HTTP 200 with status ok. GET /api/ready checks the migration revision and workspace columns. It returns HTTP 200 with ready or HTTP 503 with unavailable. Both are public and return no private data. Responses carry X-Request-ID and Cache-Control no-store. Interactive documentation is local at /api/docs.
