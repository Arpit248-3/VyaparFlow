# Final local audit and OD-06 compliance

The audit followed the original bakery workflow through message intake, review, approval, modification, cancellation, preparation, mock settlement and day reconciliation. It inspected the API, production build, persistence and owner-facing browser behavior. Hosted verification belongs to the separate release track.

## Local verification

|Audit area|Evidence and limits|
|---|---|
|Functional completeness|The backend Golden Day and three-cupcake variation reconciled to independent expectations. Browser checks exercised intake, revision, cancellation, mock claims, receipt export and exception navigation. [Workflow](WORKFLOW.md), [Phase 4 audit](phases/PHASE_04.md), [feature inventory](FEATURE_MATRIX.md)|
|AI reliability|The Phase 6 full run passed 24/24 before the conversation changes. The Phase 7 challenge runs passed 21/21 and their fingerprints match the current evaluated files. Twelve invalid challenge approvals were blocked, with zero unsafe writes in 12 API-backed challenge trials. A Gemini HTTP 503 recovered on retry. [AI evaluation](AI_EVALUATION.md)|
|Database|Five isolated PostgreSQL tests passed for concurrency, transaction rollback and authorization. The production smoke replayed an approval, persisted the revision and reconciled a verified mock payment. The cluster restart preserved the committed records. [Phase 7](phases/PHASE_07.md)|
|Security|The server enforces workspace scope, stale revisions, input and amount limits, and immutable receipts for matching retries. A 1.5 MiB request bound was tested. npm reported no production advisories, and OSV returned none for the 26 locked Python runtime packages checked. [Security audit](SECURITY.md)|
|Mobile and accessibility|The responsive workspace was measured at 360, 390, 430, 768, 1024 and 1440 px, plus keyboard and enlarged text checks at 320 and 1440. Native physical-device, screen-reader and owner tests remain manual. [UI audit](UI_UX_AUDIT.md)|
|Engineering|Ruff, ESLint, TypeScript, Vitest and the production build passed. The local launcher verified migration readiness and both loopback services. Release safeguards scanned the candidate source and build output. [Setup](../README.md)|

## Remaining findings

|Severity|Finding and consequence|
|---|---|
|Critical or high|None remained open in the local audit scope. Earlier defects and fixes are in the [resolution log](FAILURE_AND_RESOLUTION_LOG.md).|
|Medium|Hosted smoke, data retention controls for public use, physical device testing and owner observation remain open in the hosted or manual track. The application uses fictional workspaces.|
|Medium|Provider responses vary. The synthetic voice retest returned a repeated trailing phrase. Review and manual entry remain available. Fixed datasets do not measure general speech or model accuracy.|
|Low|Starlette emits a local TestClient deprecation warning. Past preparation events without itemized data cannot supply retrospective ingredient counts.|

## OD-06 compliance matrix

|Requirement|Status|Evidence|
|---|---|---|
|One operational end-to-end workflow|VERIFIED LOCALLY|Paste or transcribe, review, approve, revise, confirm a mock payment and reconcile. [Workflow](WORKFLOW.md)|
|First order through end of day|VERIFIED LOCALLY|Golden Day and its independent variation reconcile. The local production smoke replays approval and a receipt. [Phase 4](phases/PHASE_04.md), [Phase 8](phases/PHASE_08.md)|
|Mobile usability for non-technical owners|VERIFIED LOCALLY for browser emulation; physical and owner trials REQUIRE MANUAL VERIFICATION|Responsive and keyboard checks passed. [UI audit](UI_UX_AUDIT.md), [manual checks](MANUAL_VERIFICATION.md)|
|At least 20 distinct products|VERIFIED LOCALLY|20 products and 21 variants. [Phase 4](phases/PHASE_04.md)|
|At least 30 customer examples|VERIFIED LOCALLY|40 fictional messages across ten fictional customers, including Hinglish text. [Phase 4](phases/PHASE_04.md)|
|One week of sample transactions|VERIFIED LOCALLY|Seven dated reports reconcile to seeded orders and payments. [Phase 4](phases/PHASE_04.md)|
|Complete README and setup|VERIFIED LOCALLY|Locked install, migrations, browser start and test commands. [README](../README.md)|
|Public GitHub repository readiness|DEFERRED TO DEPLOYMENT|Candidate source and exclusions verified. An authorized repository and public access are pending. [Deployment](DEPLOYMENT.md)|
|Two-to-three-minute demo|PREPARED BUT NOT EXECUTED|Storyboard and repeatable local walkthrough are ready. A recording and playable link are pending. [Storyboard](DEMO_STORYBOARD.md)|
|Genuine owner feedback if obtained|REQUIRES MANUAL VERIFICATION|No independent owner trial completed. [Feedback](USER_FEEDBACK.md)|
|No real banking or payment processing|VERIFIED LOCALLY|Claims, receipts, balances and refunds use the internal simulation. [Business rules](BUSINESS_RULES.md)|

## Release checklist

- Local phase gates, reproducible setup, migrations, regression suite, production smoke and release hygiene. See [Phase 8](phases/PHASE_08.md).
- Physical-phone, assistive technology and voluntary owner checks. See [manual verification](MANUAL_VERIFICATION.md).
- Authorized GitHub, protected Vercel and isolated Neon setup, deployed smoke and external publication approval. See [deployment steps](DEPLOYMENT.md).
