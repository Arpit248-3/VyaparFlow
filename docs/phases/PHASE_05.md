# Phase 5 · Practical differentiators

**PASS for the local workflow · 31 December 2026**

Add supervised voice intake and transcript review, source-backed replies, unsupported promise checks, grounded business questions, preference confirmation, revision highlights and attention cues. Preserve current owner controls. Test missing speech support, microphone denial, empty audio, transcript correction, uncertainty, duplicate operations and deterministic action validation. Keep provider calls and payment actions separate. Record actual recognition evidence separately from simulated browser events.

The original roadmap also requires English and Hindi labels for enabled features. Check the core workflow and all prior regressions before any next phase. No outbound communication or paid speech infrastructure.

## Implementation

- Voice input supports native browser speech recognition, microphone recording with Gemini and uploaded WAV, WebM or Ogg files. The Gemini recorder stops after 15 seconds. Audio stays in request memory and Gemini returns editable text. The owner explicitly applies the transcript before submitting the form.
- The owner can route a follow-up transcript to cancellation or a mock payment claim in an existing conversation. Cancellation checks the selected order, revision and source message, and resolves the source in the same transaction. Payment claims still require separate simulated receipt verification. Pending-order and daily-summary questions read workspace records.
- Replies can be edited before copying. The checker flags common unsupported claims and offers conditional wording. Where supplied, an outdated order revision or reminder balance blocks copying. English and Hindi labels cover the voice, reply and kitchen review controls. Product, source and owner-entered text stay as entered.
- Customer preferences require owner confirmation. Kitchen slips highlight changes and store acknowledgement against the reviewed revision. The existing attention queue continues to show unresolved work. SQLite and PostgreSQL remain at revision 0005.

## Evidence

|Check|Result|
|---|---|
|Pytest and Ruff|67 local cases passed. The 29 opt-in cases ran separately. Ruff passed.|
|Vitest, ESLint and production build|3 Vitest cases passed. ESLint and the build passed. The two configured provider key values were absent from all three built frontend assets.|
|Playwright with providers disabled|24 cases passed. The voice cases cover unavailable recognition, simulated denial and empty results, transcript corrections, recording permission failure, upload failure, Hindi labels, owner-confirmed cancellation and conditional replies.|
|Isolated PostgreSQL 18.3|5 cases passed. Alembic reported revision 0005 and no pending changes.|
|Live Gemini and Groq interpretation regression|24 cases passed in 96.25 seconds.|
|Live Gemini audio files|English and noisy English preserved the item, quantity and pickup time. The Hinglish clip preserved “Do ya teen” and left the quantity ambiguous. A silent clip returned HTTP 422.|
|Real Chromium recording with a synthetic microphone source|The in-app recorder sent a real recording to Gemini and received HTTP 200. It returned “Three chocolate cupcakes for pickup at five in the evening.” Applying the transcript left the order ledger empty.|
|Native browser recognition with the same synthetic source|Bundled Chromium timed out. Installed Chrome returned audio-capture. The independent Gemini recording route passed.|

The browser automation used fictional audio and simulated permission outcomes. Physical microphone and device verification and independent owner feedback are pending. The English and Hinglish results are individual examples. The reply checker is pattern-based and covers common claims. Pytest still reports a Starlette TestClient deprecation warning.

## Reproduction

```powershell
.venv/Scripts/python.exe -m ruff check backend tests/backend migrations
.venv/Scripts/python.exe -m pytest -q -rs
.venv/Scripts/python.exe -m alembic current
.venv/Scripts/python.exe -m alembic check
.venv/Scripts/python.exe scripts/postgres_audit.py
npm.cmd run lint
npm.cmd run build
npm.cmd test
npm.cmd run browser
node scripts/voice_audit.mjs --gemini
node scripts/voice_audit.mjs
node scripts/voice_audit.mjs --chrome
```

The speech audit takes a fictional clip at `.cache/voice-test.wav`. The Gemini mode provisions an isolated SQLite workspace and uses the privately configured Gemini key. The audio file probe additionally used seeded noise, silence and a synthetic Windows SAPI clip saying “Do ya teen chocolate cupcakes chahiye, pickup at five PM.” See [Phase 3](PHASE_03.md) for the opt-in live interpretation command.

The next local gate is Phase 6, starting with keyboard review across phone and desktop layouts. Physical-device checks and publishing require their own access.
