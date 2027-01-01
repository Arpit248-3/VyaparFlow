# Security

Gemini credentials use a server-side header. Groq requires explicit fallback authorization and a separate key. Both use fixed HTTPS endpoints with redirects disabled. Browser and restart tests clear both keys. Provider logs omit message bodies, response content and credentials.

Sample sessions use random tokens with only a SHA-256 digest stored. Cookies are HttpOnly, SameSite Strict and secure in production mode. Writes require a custom header and reject cross-site fetches. Queries derive the workspace from the cookie. The sample API has no public rate limiter and is restricted to local use.

Use loopback and fictional inputs. Disable Uvicorn access logs. Application logs record request IDs, methods, statuses and exception classes. Database parameters are hidden. Keep .env private and avoid VITE_ prefixes for server settings. Inspect build assets before any release. Production requires a PostgreSQL URL.

The Vercel candidate applies content, referrer and microphone policies. The prepared preview relies on Vercel Authentication and a separate, limited Neon runtime role. Keep the direct migration credential in the runner. The local smoke verified the production session cookie attributes. Hosted response headers, protection and data access will be checked on the authorized preview. [Deployment steps](DEPLOYMENT.md)

## Final local security evidence

|Area|Verification|
|---|---|
|Ownership|FastAPI authorization derives the workspace from the verified owner session. Tests cover absent sessions, cross-workspace order access and unauthorized mutation attempts against isolated data.|
|Input validation|Strict schemas enforce supported actions, identifiers, positive quantities and bounded text, adjustments and payment amounts. The 1.5 MiB API write bound is enforced while receiving chunks. The test verifies a 413 for oversized JSON, a 422 for malformed or oversized fields and no resulting workspace changes.|
|AI and authority|Providers supply advisory structured data. Source fields, catalogue prices and stock are checked before owner approval. Live challenge cases observed 0/12 prohibited records and blocked 12/12 invalid approvals. Deterministic tests cover unsupported promises, ambiguous quantities and negated cancellation.|
|Replay and concurrency|Separate PostgreSQL connections exercise competing approvals, change revisions and payment verification. Tests cover replay, conflicting request keys, rollback and stale actions. Restarting the local cluster preserved the committed order, approved receipt and reservations.|
|Privacy|The release audit scanned candidate files and built assets for configured credential values and SQLite data, with private and generated paths excluded. Logs report request and exception metadata. Audio is transcribed in memory and may be processed by Gemini.|
|Dependencies|npm production audit reported zero advisories. The OSV batch lookup returned no matches for 26 locked Python runtime packages, and uv confirmed installed package compatibility. These results apply to the checked package versions and advisory sources on 1 January 2027.|

Public rate limiting, demo-data retention automation and hosted security verification remain separate release work. The local prototype is for fictional data and loopback use.
