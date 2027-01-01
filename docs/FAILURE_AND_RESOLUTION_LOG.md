# Failure and resolution log

## Meta WhatsApp Webhook & `cloudflared` Tunnel Setup (`schema 0011`)

| Severity | Observed failure | Resolution and verified evidence |
|---|---|---|
| Medium | Initial `winget install Cloudflare.cloudflared`, `gh release download`, `httpx`, and `curl.exe` failed TLS handshake / timed out (`curl (28)` / `TimeoutError`). | Probed all four DNS IPs for `release-assets.githubusercontent.com`; only `185.199.109.133` dropped TLS handshakes while `185.199.108.133`, `185.199.110.133`, and `185.199.111.133` passed full TLS 1.3. Installed `cloudflared-windows-amd64.exe` (`2026.12.2`, `56,006,800` bytes) via `185.199.110.133` with full TLS verification into `%LOCALAPPDATA%\Programs\cloudflared\cloudflared.exe`, verified SHA-256 (`6957105acaf646bd45a85f651057bde93738a7124dc41d6324f8abfe530a7264`) and `Cloudflare, Inc.` Authenticode `Valid` signature. |
| High | Existing running Uvicorn returned `HTTP 403` after saving `WHATSAPP_VERIFY_TOKEN` and later lacked `WHATSAPP_APP_SECRET` and workspace routing when `.env` changed mid-session. | Identified stale in-memory `Settings()`, configured `WHATSAPP_DEFAULT_WORKSPACE_ID=6551e436-a76f-4620-829e-5b32b77d6493` cleanly in `.env` (keeping `WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED=false`), restarted `start-local.mjs`, and placed a strict webhook-only proxy (`.cache/wa_webhook_proxy.py` on `127.0.0.1:8001` with `404` route blocking, `411`/`413` size/framing guards, `60/180 RPM` rate limit) in front of the tunnel (`https://innovative-plain-completing-general.trycloudflare.com/api/integrations/whatsapp/meta/webhook`, `18/18` public security/functional probes passed). |

## Recovery

|Severity|Observed failure|Status|
|---|---|---|
|High|The pending cake correction returned HTTP 500.|Fixed the pending target selection. The API regression approved one replacement and rejected the stale draft. [R1](recovery/PHASE_R01.md)|
|High|The pickup field was empty for “aaj evening 5 baje”.|The server now resolves the original phrase with the India business clock. [R2](recovery/PHASE_R02.md)|
|Medium|The connection test expected the theme immediately after Hindi.|The keyboard regression now checks the new language picker, theme and retry in sequence. The subsequent complete run passed. [R4](recovery/PHASE_R04.md)|
|High|Both speech providers lost the two-or-three choice in a Hinglish clip.|The server blocks the observed fused wording, numeric ranges and explicit alternatives. The speech error remains open. Transcript editing permits correction. Wider labelled speech evaluation is pending. [R5](recovery/PHASE_R05.md)|

## Workspace refinement

|Severity|Observed failure|Correction and retest|
|---|---|---|
|Medium|A failed weekly report displayed a retry instruction without a control.|The panel now retries the GET request and returns keyboard focus to the heading. The finance browser test forces one failed request and then verifies all seven dates.|
|Medium|At 320 px, long token totals occupied the full Reliability Lab grid and squeezed the provider labels.|The amount column wraps within the panel. The browser regression opens the evidence at 320 px and 125% text size.|
|Release check|The scanner classified the onboarding WebP as audio because it starts with RIFF.|Inspect the WebP form and declared length. The regression allows the photo and rejects an audio signature using the same extension. The release scan passed.|
|Local tooling|Windows blocked PostgreSQL `initdb` from creating a restricted child process in the workspace sandbox.|The same loopback-only audit passed outside the sandbox, including all seven cases and the restart check.|

## Targeted hardening

- The first HTTPS session test used an HTTP client. Secure cookie handling correctly produced 401. Using an HTTPS test origin restored the intended session.
- Two PostgreSQL requests passed the final allowance when the implementation relied on driver row counts. Using the returned counter value distinguished a rejected update. The first smoke then encountered a future-dated test counter. The test now freezes the current time for its race.
- A revised kitchen slip closed on acknowledgement and hid the confirmation. Keeping the changed slip open preserved the visible result. The preparation test now checks the consumption receipt separately from the order snapshot.

The [incident register](INCIDENTS.md) tracks known failures and fixes. Each [phase report](phases/) retains original failure evidence and retest outcomes. Provider observations are in the [AI evaluation](AI_EVALUATION.md).

## Phase 6

- The first live audio revisit reached API readiness but the Vite page timed out while the scratch build was updating files. The voice audit now uses a dedicated optimizer cache and the workspace watcher ignores scratch files under `.cache`.
- Deployed smoke remains blocked by the missing authorized infrastructure. A separate loopback production smoke confirmed session cookies, route precedence and database-backed behavior. See [Phase 6](phases/PHASE_06.md) and [deployment setup](DEPLOYMENT.md).

## Phases 7 and 8

- Review could replace one explicitly requested cake size with another on a new order. Replacement now applies only to a single prior size during a change. Regression tests cover two sizes, ambiguous quantities and negated cancellations. [Phase 7](phases/PHASE_07.md)
- Gemini returned one HTTP 503 during the challenge repeats. The bounded retry recovered, and the raw evidence retains both attempts. [AI evidence](AI_EVALUATION.md)
- At 360 px an icon wrapped independently, and the voice controls were tightly adjacent. Narrow navigation now stacks every icon and label consistently, and the voice panel has a separate spacing and action hierarchy. [UI audit](UI_UX_AUDIT.md)
- An intentionally offline clean install stopped on an uncached npm package. The documented clean install uses registry access, rather than requiring the machine to have a pre-populated cache.

## Independent review · 1 January 2027

|Severity|Observed failure|Correction and retest|
|---|---|---|
|High|Two SQLite verification requests for the same claim both returned 200. The balance query ran without an effective row lock.|Serialize SQLite writers before reading state. The API regression now gets 200 and 409 and one verified amount. The six PostgreSQL tests passed independently.|
|High|A quantity response following a blocked change restored the old pickup and notes despite evidence from the pending change.|Use the matching prior proposal as the baseline for all three fields. test_followup_preserves_pending_time_and_inscription now keeps 6 May 18:00 and “Happy day”.|
|High|The seven-day report labelled full scheduled value as due and stayed stale across owner actions.|Show pickup and receipt columns, refresh when bakery state changes and ignore superseded responses. finance.spec.ts confirms the open report updates after verification.|
|Medium|With 22 pickup units already occupied the recipe suggestion offered four cupcakes.|Limit by remaining pickup capacity and recipe stock. test_stock_alternative_respects_pickup_capacity now returns two.|
|Medium|40 imported records yielded 27 distinct texts, and generic times differed from stored slots.|Use the scheduled time and item in clarifications. test_week_seed_reconciles_and_is_isolated verifies 40 distinct texts in new workspaces.|
|Medium|Vite defaults and release rules lacked explicit database or recording exclusions in some paths.|Extended the development deny list, ignore files and release scan. connection.spec.ts verifies rejection using disposable files.|
|Medium|The candidate list included a private administrative preflight. Documentation used absolute Windows profile paths.|Excluded the preflight from the release, made the setup paths portable and added profile-path detection. The final scan checked 126 candidate files and five assets.|
|Medium|Manual entry offered an unsupported fifth line. Sticky navigation obscured the aligned quote.|The four-line limit and scroll margins passed the browser regression and visual retest.|
|Test setup|Fourteen pickup fixtures errored and ten conversations passed. A pytest cache permission warning accompanied the failure. The initial report is preserved.|Fresh per-attempt pytest directories and disabled cache writes produced 24/24. One Gemini 503 in each complete evaluation recovered on retry.|
|Test setup|The initial UI probe used an exact label matching the wrong accessible text, then hit an eight-second cold-load timeout. A timing probe matched both slip and order.|Use the combobox role, allow cold startup and require an exact order time. The complete 66-capture pass and timing rerun succeeded.|
|Local tooling|Default ports were already busy. A nested npm install targeted the root dependency directory and failed on a locked native module. A second elevated attempt could not read the copied lockfile.|Explicit project prefix and offline workspace cache installed 167 packages. Restored 1,703 missing files and compared all 8,319 dependency files byte for byte. npm ls, tests and build passed. The isolated launcher used 15234 and 18234. Ctrl+C from automation required targeted child shutdown.|
