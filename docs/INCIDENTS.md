# Incidents

31 December 2026 · Historical workspace mismatch. The first request assumed a previous application. The user subsequently confirmed a fresh independent project. The original preflight is retained locally.

Phase 0 · Local cache permissions, generated launcher policy, browser cold start and process teardown issues resolved. See [retests](phases/PHASE_00.md).

Phase 1 · The valid mock extraction returned a null quote instead of 160000 paise. Reproduced with `pytest -q tests/backend/test_orders.py -k valid`. Explicit refresh after the conditional update restored the saved preview. The regression compares the response with a new database read. No incorrect order was recorded.

Phase 1 · The original provider dependency was superseded by Gemini. Both new opt-in cases stopped at the missing GEMINI_API_KEY. No provider calls. Optional Groq has no authorized credentials. See [failure report](phases/PHASE_01.md).

Phase 1 · Credentials supplied and verified. Live errors included an incorrect AM/PM conversion, invented midnight, copied notes and intermittent service failures. Time evidence, notes filtering and a delayed retry resolved the observed cases. See [live history](AI_EVALUATION.md).

Phase 2 · A superseded approval returned 422 instead of the expected stale-state conflict. The decision handler now checks status and version before draft completeness. The targeted test passed with HTTP 409. A browser locator matched both an option and an inbox message. Scoping it to the inbox blockquote resolved the assertion. The full browser retest passed.

Phase 3 · Windows blocked the bundled psycopg DLL and sandboxed initdb restricted-token startup. An authorized loopback-only isolated cluster with pg8000 passed the PostgreSQL checks. A Hypothesis fixture error was resolved with per-example isolated databases. Five browser assertions collided with the stock quantity label. The renamed field passed all 13 browser tests. See [Phase 3](phases/PHASE_03.md).
