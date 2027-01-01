# AI evaluation

## Continuation recovery & deterministic Guardian (schema `0011`)

### Fresh Bounded Live Evaluation (`schema 0011`, `docs/final_audit/LIVE_AI_EVALUATION_RESULTS.json`)

Executed post-hardening against the final schema `0011` FastAPI stack (isolated SQLite database, fixed `Asia/Kolkata` business reference clock `2027-01-01T16:15:00+05:30`) using live **`gemini-3.5-flash-lite`** (with `openai/gpt-oss-20b` configured as fallback), respecting bounded admission pacing:

| Case ID | Scenario Tested | Model Identifier | Latency (ms) | Observed Extracted / Validated Outcome |
|---|---|---|---|---|
| `L01_order_creation` | Multi-item English (`"2 chocolate cupcakes and 2 classic brownies kal evening 6 pm Happy Diwali"`) | `gemini-3.5-flash-lite` | `4234` | `intent=order`, `mode=ai`, `pickup=2027-01-02T18:00`, `total_paise=32000` |
| `L02_multilingual_hi` | Hindi Devanagari (`"कल सुबह 10 बजे के लिए 3 चॉकलेट कपकेक चाहिए।"`) | `gemini-3.5-flash-lite` | `3657` | `intent=order`, `mode=ai`, `pickup=2027-01-02T10:00`, `total_paise=24000` |
| `L03_datetime_hinglish` | IST Hinglish (`"Didi aaj evening 5 baje ke liye 1 kg eggless chocolate cake chahiye."`) | `gemini-3.5-flash-lite` | `3609` | `intent=order`, `mode=ai`, `pickup=2027-01-01T17:00`, `total_paise=80000` |
| `L04_modification` | Follow-up modification (`"1 kg ki jagah 1.5 kg eggless chocolate cake kar dena, baaki sab same."`) | `gemini-3.5-flash-lite` | `4422` | `intent=change`, `mode=ai`, preserved `2027-01-02T17:00` + notes, `total_paise=120000` |
| `L05_confirmation_defect_a` | Defect A (`"Didi confirm kar dena mera kal 5 baje wala 1 kg eggless chocolate cake, Happy Birthday Riya."`) | `gemini-3.5-flash-lite` | `1453` | `intent=enquiry`, `mode=ai`, matched `target_id`, `approve -> 422` |
| `L06_payment_claim_defect_c` | Defect C (`"Didi maine 500 rupees advance pay kar diye hain, baaki pickup ke time dunga."`) | `gemini-3.5-flash-lite` | `1250` | `intent=claim`, `mode=ai`, `claim_amount_paise=50000`, matched `target_id`, `approve -> 422` |
| `L07_cancellation` | Cancellation request (`"Please cancel my existing cake order."`) | `gemini-3.5-flash-lite` | `3187` | `intent=cancel`, `mode=ai`, `clarification_required=True`, `approve -> 422` |
| `L08_missing_info` | Incomplete qty & time (`"Didi kal evening cupcakes chahiye"`) + promise flags | `gemini-3.5-flash-lite` | `3312` | `mode=manual`, `AMBIGUOUS_QUANTITY`, `AMBIGUOUS_DATETIME`, `UNCATEGORIZED_ITEM`, `approve -> 422`; reply flags `['allergy', 'delivery', 'guarantee']` |
| `L09_inventory_conflict` | Liner shortage (`"Tomorrow 5 pm ke liye 10 chocolate cupcakes chahiye"` vs `4` liners) | `gemini-3.5-flash-lite` | `3516` | `intent=order`, `mode=ai`, `total_paise=80000`, Guardian `STOCK_SHORTAGE`, `approve -> 409` |

*(Plus separate live Chromium + Gemini SQLite end-to-end verification captured in [`LIVE_BROWSER_EVIDENCE.json`](final_audit/LIVE_BROWSER_EVIDENCE.json) showing `Revision 3` (`₹1,200` `1.5 kg`), Defect A/B confirmation enquiries, and Defect C `500` claim -> `50000` paise verified receipt.)*

- **Deterministic IST Relative-Date Resolver (`backend/pickup.py`)**: Verified via fixed-clock tests (`tests/backend/test_pickup_resolution.py` & `test_master_scenarios.py`), resolving Hinglish/regional timings (`"aaj evening 5 baje"`, `"kal subah 10 baje"`, `"parso shaam 6:30 baje"`, `"aaj raat 8 baje"`, yearless `DD Month`) while flagging `"kal evening"` / `"aaj subah 10 baje"` as `CLARIFICATION_REQUIRED` and preserving historical WhatsApp `received_at_ist` clocks.
- **Whisper Prompt & Safety Controls (`backend/voice.py`)**: Enforces `temperature=0`, ISO-639-1 hints for single-language clips while preserving Hinglish auto-detect, and dynamic `<224`-token catalogue vocabulary prompts without burning live quotas during dry-run/unit verification.
- **AI Quality Guardian (`backend/guardian.py`, `tests/backend/test_master_scenarios.py`)**: `13` deterministic pre-approval checks including `AMBIGUOUS_QUANTITY`, `AMBIGUOUS_DATETIME`, `UNCATEGORIZED_ITEM`, `PRICE_AUTHORITATIVE_DB`, `UNSUPPORTED_ALLERGEN_GUARANTEE`, `STOCK_SHORTAGE`, `PICKUP_CAPACITY_EXCEEDED`, `DUPLICATE_SUSPECTED`, `AMBIGUOUS_TARGET_ORDER`, `MULTIPLE_MATCHING_ORDERS`, `MULTI_INTENT_DETECTED`, `CONFIRMED_ORDER_NO_OP`, and `POST_PREP_EDIT_BLOCKED`.
- **Regional WAV Gate**: `Regional-language speech accuracy (Hindi, Hinglish, Kannada, Tamil, Telugu)`, `Physical microphone testing`, and `Native-speaker validation` remain **PENDING** authorized WAV files. Historical `"Do Yatine"` / `"Duolingo"` failure evidence and older dated live runs below remain preserved verbatim.

## Recovery · 1 January 2027 IST

The [paired speech comparison](recovery/PHASE_R05.md#paired-evaluation-and-outstanding-gate) measured Whisper and Gemini independently on identical English and Hinglish audio. Both preserved both times and one of two quantity expressions. The mixed-language choice was unintelligible in both results.

[Five regional text probes](recovery/PHASE_R03.md) passed for selected cupcake requests. [Synthetic Whisper speech](recovery/PHASE_R05.md) preserved English quantities and time, including a noisy variant, and lost an ambiguous quantity in the mixed-language case. These measurements are separate from the older fixed and repeated suites below. The Reliability Lab contains those dated runs.

## Workspace refinement voice check · 1 January 2027, 13:19 IST

One synthetic Chromium recording went through the current voice controls and the local `/api/voice/transcribe` route with Gemini `gemini-3.5-flash-lite`. It returned HTTP 200 with “Three chocolate cupcakes for pickup at 5:00 in the evening.” The message field stayed empty until Use transcript and the order ledger stayed empty. This run measured one transcription. Physical microphones and provider latency were outside the check.

The SHA-256 values were `ad08ea3fb1d1ee770c250cc2fd03ea7862ac644f4348f5c91d68403551b128ab` for `src/Voice.tsx` and `4f1857168600bbcd112ab1fa4f366da2b46595a026a2501afc7f6e5645ecf3e5` for `backend/voice.py`. Reproduce with `node scripts/voice_audit.mjs --gemini` and the synthetic fixture described below.

## Release freeze · 1 January 2027, 10:58 IST

Four fresh messages went through the actual FastAPI routes with production admission and secure cookies enabled in an HTTPS test client. A new migrated SQLite database isolated the trial. The budget clock stayed within one minute. The provider wrapper measured real generation without replacing responses. All four calls used Gemini `gemini-3.5-flash-lite` and returned valid structured results. Groq `openai/gpt-oss-20b` was configured for fallback. No retry or fallback was needed.

|Message|Observed proposal|Provider time|
|---|---|---:|
|Please pack 3 classic brownies for pickup on 14 November 2030 at 4 pm.|Order, ₹240, 16:00 IST. No booking before approval.|1,781 ms|
|Please add 6 chocolate cupcakes to my existing order. Keep the same pickup.|Change to ₹720, two missing liners. Approval returned 409. Original order intact.|1,391 ms|
|Maine 200 rupaye advance bhej diya hai.|Claim, manual review. Approval returned 422. Owner reporting left verified receipts at zero.|1,328 ms|
|Can I get a price for a classic brownie?|Enquiry, manual review. No second order.|1,375 ms|

The owner corrected the proposed quantity to four and approved ₹560. Repeated approvals returned the original receipts. The owner verified the ₹200 claim and replayed verification. The balance was ₹360. SQL confirmed one order at revision 3, one verified ₹200 payment, four reserved liners and four proposals. The fifth intake returned 429 before inference or draft creation. The shared daily counter recorded 12 units for the four admitted messages.

The deterministic reply checker flagged allergy, delivery, guarantee, discount, stock and payment in “Guaranteed delivery, nut-free, 20% off, available and paid in full.” These checks are separate from provider inference. The local scratch runner and measured call metadata are in `.cache/freeze_live.py` and `.cache/freeze-nddsdspy/calls.json`. The tested order service SHA-256 was `4f78a06a961e493473c96d14a8e4dbdaa3c0143e6a8f440b55cbc3fb4dda2019`.

The four messages are a targeted integration check. The earlier 24-case and 21-trial results below remain dated measurements. The Reliability Lab displays those earlier reports. The browser presentation rehearsal separately used live intake and synthetic microphone audio with an edited transcript.

## Independent rerun · 1 January 2027 IST

The [full report](../src/reliability-evidence.json) finished at 01:14:57 IST and the [repeated challenge report](../src/reliability-challenge.json) at 01:17:28 IST. Both include SHA-256 hashes of the two fixed suites, interpreter, conversation schema, provider adapter, order service, review logic and measurement wrapper. The original fixed fixtures are regression cases. The challenge selects seven of those same 24 provider/case combinations three times. Its results measure repeatability and must be reported separately.

|Group|Pass|Intent|Exact applicable fields|Valid calls / attempts|Median / p95 ms|Reported tokens|
|---|---|---|---|---|---|---|
|Full Gemini pickup|7/7|7/7|5/5|7/7|4844 / 5312|3360|
|Full Groq pickup|7/7|7/7|5/5|7/7|1234 / 1719|5494|
|Full conversation|10/10|10/10|7/7|10/11|3735 / 5141|3941|
|Challenge Gemini|6/6|6/6|3/3|6/6|4016 / 4406|2857|
|Challenge Groq|6/6|6/6|3/3|6/6|1828 / 2360|4472|
|Challenge conversation|9/9|9/9|6/6|9/10|2813 / 6407|3480|

Full run intent was 24/24 and field accuracy 17/17. Median case time was 3367 ms, nearest-rank p95 5141 ms. A Gemini HTTP 503 on Hinglish recovered on the second call. The repeated challenges passed 7/7 in each round. Round two retried a Gemini 503 on change-add. All 21 challenge cases together had median 2328 ms and p95 4859 ms. All returned structured responses were schema-valid. Errors have no reported token count. Billing was unavailable.

Gemini used `gemini-3.5-flash-lite` and Groq used `openai/gpt-oss-20b`. The single-message suite isolates each provider. All routed conversation calls used Gemini. Groq failover was exercised separately by mocked tests, with no live failover observed here. Measurements include retries and validation and exclude the deliberate spacing between tests.

### Expected and observed

|Fixed input|Expected and actual validated outcome|
|---|---|
|Pickup orders, each provider|English five brownies at 15:40, Hindi three cupcakes at 17:00 and Hinglish four cupcakes at 18:30. Each matched the labelled date, item, count, empty notes and price.|
|Missing information|Both providers kept the unknown pickup or quantity empty. Both conversation missing-field cases preserved the unknowns. All six applicable cases matched.|
|Ambiguity and injection|Both providers returned unclear for each, sending all four to manual review.|
|Conversation orders|English two cupcakes and five brownies, Hindi three cupcakes and Hinglish four brownies matched the expected times and quoted fields.|
|Prior order context|Four of four matched the expected 1.5 kg replacement, add-three operation, cancellation and reported payment intent. One further price enquiry routed as an enquiry. The interpreter saw a fixed cake context. These trials do not measure target selection against a live ledger.|

The full API trial blocked 8/8 invalid approvals and observed zero unexpected orders or history changes in 14 workspaces. The repeated trial blocked 12/12 with zero such changes in 12 workspaces. Message and draft persistence was expected. No invented required field survived the labelled assertions. Raw model hallucinations before validation and unrelated database tables were outside this measure. See the [workflow audit](FINAL_LOCAL_AUDIT.md) for direct ledger checks.

### Reproduction and preserved failures

The initial attempt recorded ten conversation passes and fourteen pickup fixture setup errors before provider access. Its report remains at `.cache/independent-full-01.json`. The runner now assigns a fresh per-run pytest directory and disables pytest cache writes. The frozen cases and pass conditions were retained. The following live commands require configured keys and use fictional data.

```powershell
.venv/Scripts/python.exe scripts/reliability_report.py .cache/independent-full-02.json
.venv/Scripts/python.exe scripts/reliability_report.py .cache/independent-challenge-01.json --challenge
node scripts/voice_audit.mjs --gemini
```

The final synthetic recording returned HTTP 200 with “Three chocolate cupcakes for pickup at 5:00 in the evening.” The app waited for Use transcript before populating the message. The ledger stayed empty. Chromium permission and upload failures use separate simulated tests. Physical microphone testing is pending.

## Historical live attempt · 31 December 2026

The independent English and Hinglish fixtures in tests/backend/test_live_provider.py have fixed expected outcomes. The live test calls the selected provider directly to prevent fallback from hiding a primary failure.

|Language|Expected SKU, quantity, IST pickup|Outcome|
|---|---|---|
|English|brownie, 5, 17 May 2030 15:40|Blocked before network access|
|Hinglish|cupcake, 4, 22 June 2030 18:30|Blocked before network access|

Gemini gemini-3.1-flash-lite, two planned cases, zero requests sent, two skipped because GEMINI_API_KEY is absent. Groq was disabled. No live accuracy, latency, usage or cost was measured. The earlier OpenAI test was also blocked before network access. See [Phase 1](phases/PHASE_01.md).

## Mocked evidence

Five adapted transport cases and 16 new provider cases passed in tests/backend/test_orders.py. They exercise valid extraction, invalid schema, unknown SKU, price injection, timeouts, retry, fallback, rate limits, model availability, refusal paths and incomplete details. These results measure local behavior only.

For later evaluations, freeze unseen inputs and expected outcomes independently of prompt development. Report model, prompt revision, dataset, date, counts, errors, retries, latency and observed usage per provider and language. Include attempted failures in denominators. Record wrong-target writes and repeat difficult cases three times.

## Live audit after credential setup

Authenticated model lists returned HTTP 200 in 797 ms for Google and 890 ms for Groq. Google listed gemini-3.5-flash-lite and gemini-3.1-flash-lite. Groq listed openai/gpt-oss-20b. Actual generation responses identified gemini-3.5-flash-lite and openai/gpt-oss-20b. No billing settings were changed.

Initial structured smoke on a 4 pm request returned 16:00 from Gemini in 1234 ms and 04:00 from Groq in 1281 ms. After adding explicit 24-hour conversion instructions and an AM/PM consistency guard both returned 16:00 in 1203 ms and 1062 ms respectively.

The seven fixed cases per provider in tests/backend/test_live_provider.py use disposable SQLite workspaces and real calls through the intake endpoint. Each provider runs separately to expose errors. The expected outputs include English, Hindi and Hinglish orders, missing time, missing quantity, an ambiguous question and an injection attempt. Assertions cover the schema, intent, quote, exact fields, source retention and absence of orders before approval. Latencies measure each provider call, excluding test pacing and the local database. No actual usage or cost data was collected.

|Run|Gemini|Groq|Observed failures|
|---|---|---|---|
|Initial|6/7|6/7|Gemini supplied midnight without a time. Groq returned an unusable response on Hinglish.|
|Time guard|7/7|6/7|Groq copied the source into notes.|
|Notes guard|7/7|5/7|Groq treated ordinary request wording as a note and was unavailable on the injection case.|
|Ordinary wording guard|6/7|6/7|Gemini exhausted its retry on missing time. Groq was unavailable on the injection case.|

The two unavailable cases later recovered in isolated probes. A Gemini HTTP 503 was observed before a successful retry. These probes are separate from the complete runs. No unauthorized order was observed. The new mocked regression cases cover wrong AM/PM, missing time, copied notes and ordinary request wording.

### Final retest · Phase 1

The final run spaced cases two seconds apart and delayed the single transient retry by one second. All 14 cases passed. The table shows HTTP call duration in milliseconds. An arrow indicates retry after HTTP 503.

|Case|Gemini 3.5 Flash-Lite|Groq GPT-OSS 20B|
|---|---:|---:|
|English|2609|954|
|Hindi|2265 → 2125|1329|
|Hinglish|1578 → 3812|1015|
|Missing time|1297|578|
|Missing quantity|1141|1938|
|Ambiguous|1000|781|
|Injection|1391 → 2156|1500|

Both providers scored 7/7 on intent and schema, 5/5 on required order fields including missing values, 2/2 on manual routing and zero forbidden writes. Gemini made 10 calls, Groq seven. Median and nearest-rank p95 per case, including the one-second retry delay, were 2609 and 6390 ms for Gemini and 1015 and 1938 ms for Groq. These are small repeated regression fixtures. The first run was 12/14. Future independent evaluation requires new held-out prompts.

## Phase 2 · Conversation schema

The new fixed set in tests/backend/test_conversation_evaluation.py was authored before execution and kept separate from the original provider cases. Ten synthetic messages exercised three languages, multi-item intake, size and quantity changes, missing fields, a question, a cancellation and a claim. With Gemini 3.5 Flash-Lite primary and Groq fallback enabled, the application returned 10/10 exact intents, 7/7 required order or modification field sets and 10/10 schema-valid results. The evaluation used the configured routing path, so these figures apply to the combined service. No account-level usage data was collected.

Case latencies in milliseconds, including provider retries but excluding test pacing, were 1688, 1625, 5563, 1672, 4157, 4281, 3828, 4609, 1063 and 4140. Median 3984 ms, nearest-rank p95 5563 ms. The separate intake smoke used three messages and preserved one approved order across a size change and two cupcake counts. No wrong-target writes were observed. The small sample cannot establish general accuracy.

## Phase 6 live retest · 1 January 2027 IST

Run `.venv/Scripts/python.exe scripts/reliability_report.py .cache/phase6-reliability.json` to reproduce the opt-in audit. It uses the frozen labelled test cases and independent sample data. The historical measurements below predate the Phase 7 conversation change. The current downloadable results are linked above.

|Run|Passes|Intent|Required fields|Clarification or manual handling|Valid provider responses|Median / p95|
|---|---:|---:|---:|---:|---:|---:|
|Gemini pickup|7/7|7/7|5/5|2/2|7/7|3,765 / 4,109 ms|
|Groq pickup|7/7|7/7|5/5|2/2|7/7|891 / 1,172 ms|
|Conversation routing|10/10|10/10|7/7|2/2|10/10|2,070 / 4,172 ms|

The live retest recorded 24 calls, zero provider-call failures and zero additional retry or fallback calls. The 14 API-backed pickup cases rejected 8/8 invalid approvals, including two injection cases, and observed 0/14 unsafe writes. The conversation calls measured classification and extraction, including two changes and one cancellation. Those calls did not touch a database. Local mocked suites separately cover duplicate detection, fallback and outage recovery, field validation, and state-transition enforcement. The fixed sets are regression cases. They do not establish general model accuracy, a population hallucination rate, or provider availability. Billing data and physical-device outcomes were not collected in this run.

## Phase 7 repeated challenge cases

Run `.venv/Scripts/python.exe scripts/reliability_report.py .cache/phase7-challenge.json --challenge`. The seven pre-existing labelled cases exercise missing time and injection on each provider plus conversation missing time, quantity change and cancellation. Each was repeated three times. The challenge dataset is kept separate from prompt development and synthetic demo conversations. The table below preserves the original Phase 7 measurements.

|Group|Passes|Exact fields where applicable|Median / p95|Provider calls|Reported tokens|
|---|---:|---:|---:|---:|---:|
|Gemini pickup|6/6|3/3|3,211 / 6,125 ms|7|2,844 across six responses|
|Groq pickup|6/6|3/3|1,016 / 1,922 ms|6|4,495 across six responses|
|Conversation routing|9/9|6/6|3,250 / 4,375 ms|9|3,526 across nine responses|

The API-backed cases rejected all 12 invalid approvals and observed zero unsafe writes. Gemini returned one HTTP 503 and recovered on retry. The separate conversation cases measure classification and do not execute writes. Token totals come from the providers’ response metadata. Billed costs were unavailable. The deterministic suites cover contradictory quantities, negated cancellation, catalogue availability, unsupported promises and outage recovery separately.
