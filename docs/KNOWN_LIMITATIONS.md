# Known limitations

The regional speech accuracy gate (`Hindi`, `Hinglish`, `Kannada`, `Tamil`, `Telugu`) is deferred pending authorized WAV recordings. English synthetic transcription passed and the Hinglish ambiguity safeguard (`CLARIFICATION_REQUIRED`) is implemented while preserving historical `"Do Yatine"` / `"Duolingo"` failure evidence. Physical microphone and native-speaker validation remain **PENDING**. [Evaluation procedure](MULTILINGUAL_SUPPORT.md)

The [current speech evaluation](recovery/PHASE_R05.md) found a lost quantity alternative in a Hinglish request. Always compare editable transcripts against spoken/customer messages before applying or approving. All 359 UI localization keys (`hi`, `kn`, `ta`, `te`) pass automated key-coverage and Chromium rendering checks, while full native-speaker copy review and physical-device ergonomics remain pending.

See the [current limitations](LIMITATIONS.md) and the [external prerequisites](EXTERNAL_PREREQUISITES.md). VyaparFlow stays strictly local on loopback (`127.0.0.1`):

- **Razorpay Test Mode & Local Simulator**: `backend/config.py` hard-blocks `rzp_live_` keys locally so live charges cannot run. Payments labeled `RAZORPAY TEST MODE — NO REAL MONEY`, `LOCAL SIMULATED MOCK — NO REAL MONEY`, and `MANUAL OWNER RECEIPT` never represent real bank settlements.
- **WhatsApp Ingestion Boundaries**: Official Meta Cloud API webhook verification and signed `POST` handling were verified locally behind a restricted `127.0.0.1:8001` webhook proxy + temporary `cloudflared` (`2026.12.2`) Quick Tunnel ([WHATSAPP_INTEGRATION.md](WHATSAPP_INTEGRATION.md), [WHATSAPP_LIVE_AUDIT.md](WHATSAPP_LIVE_AUDIT.md)), and the temporary tunnel is **shut down cleanly** prior to permanent release freeze so local runtime stays strictly loopback (`127.0.0.1`). Because the Meta app remains unpublished (`dev/sandbox`), live external phone messages depend on Meta dashboard subscription & test recipients; offline `.txt`/`.zip` exports work offline with Zip-Slip protection & historical `received_at_ist` preservation; the unofficial WAHA bridge (`POST /api/integrations/whatsapp/bridge/waha`) remains **disabled by default** (`WHATSAPP_UNOFFICIAL_BRIDGE_ENABLED=false`) due to Meta Terms-of-Service ban risk. Temporary `trycloudflare.com` URLs expire on shutdown.

## Release candidate status

Use a separate private browser session to create another sample bakery. Browser tabs in the same session share the active bakery. Catalogue availability estimates how many units current unreserved ingredients can make. The review still checks the chosen pickup and latest stock. Production’s per-minute budget can pause a fast rehearsal. The [demo guide](QUICK_START_DEMO.md) gives the retry sequence and manual alternative.

The freeze verified a local SQLite upgrade and four real Gemini messages under production admission in an isolated HTTPS test client. Groq fallback was configured and unused in that trial. Browser audio used a synthetic source. The 2-minute-45-second sequence is a storyboard with an untimed rehearsal. Physical devices, independent owner results and a playable recording remain pending. [Acceptance evidence](FINAL_LOCAL_AUDIT.md)

The protected preview configuration was verified through the local production ASGI entrypoint and disposable PostgreSQL. Hosted Vercel build behavior, Neon TLS and pooled runtime access, physical microphone/device testing and independent owner trials remain pending. [Phase 6](phases/PHASE_06.md)

Day reconciliation reports current order stages by scheduled pickup date. Earlier preparation events without itemized entries cannot contribute ingredient amounts. The reliability results describe fixed fictional cases, and the reply checker covers supported patterns. [Usage limitations](LIMITATIONS.md)

The promise detector checks common English and selected Hindi and Hinglish phrases. It cannot certify ingredients, cross-contact, delivery windows, promotions or future availability. Unusual phrasing, indirect promises, mixed languages and exact payment amounts require owner review. A flagged draft offers conditional wording. Day reports are live views with dated receipts and refunds. The application stores no immutable accounting close.

## Independent audit findings

No critical or high defect remains open in the verified fictional local workflow. The following limitations bound that decision.

|Severity|Cause and practical consequence|Current handling and next check|
|---|---|---|
|High for public access|Seven-day expiry ends access. Expired records remain, and a shared proxy can group callers.|Database quotas now cap production traffic and provider attempts. Verify trusted client addresses, edge limits, account quotas and scheduled cleanup before public use.|
|Medium|A prolonged outage can prevent both the original response and the retry from reaching the owner.|Replay-safe writes retry once. If both responses fail, use Check saved records after reconnecting. A full browser shutdown requires checking the ledger directly.|
|Medium|AI and native speech reliability vary by input and provider. The fixed suite includes repeated prompts and the reply checker uses limited phrase patterns.|Owner review, evidence, manual entry and bounded retries limit effects. Validate new held-out phrases, actual kitchen audio and refund wording with a baker.|
|Medium|Simulated balances reflect current status. Late receipts or cancellations can change historical balances. Older preparation records lack itemized consumption.|Read verified and refunded amounts by event date. Require event cutoffs and recipe history before relying on archived closes.|
|Medium|Desktop Chromium cannot establish native keyboard, screen reader or phone microphone behavior. Some translations and dynamic replies fall back to English.|Use the [manual protocol](MANUAL_VERIFICATION.md) and consented [owner study](STAKEHOLDER_IMPACT.md).|
|Low|Starlette warns about the httpx TestClient transport. The current suite passes.|Evaluate the supported replacement on the next dependency update.|
|Low|The Windows automation terminal did not forward Ctrl+C reliably to the nested npm process during the isolated startup check.|The audit stopped its two known child processes and verified exit. Check shutdown in an interactive terminal before another launch.|
