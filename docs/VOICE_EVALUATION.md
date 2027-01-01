# Voice evaluation with authorized recordings

Keep the WAVs, raw transcripts, and labels in a private directory. Use consenting speakers reading fictional bakery requests. Mark each label authorized only after permission for the selected speech services. Record the same script across speakers, accents, microphones and noise conditions. Use the same clips for each provider.

Use the seven multilingual scripts and the five edge cases below as the starting set. Add native-reviewed scripts for Gujarati, Malayalam, Punjabi, Urdu, Odia and Assamese. Include code switches for each regional language. Keep international results in their own language rows.

| Language | Script |
| --- | --- |
| English | One kilogram chocolate cake tomorrow at five in the evening. |
| Hinglish | Didi kal evening five baje one kg chocolate cake chahiye. |
| Hindi | मुझे कल शाम पाँच बजे एक किलो चॉकलेट केक चाहिए। |
| Kannada | ನಾಳೆ ಸಂಜೆ ಐದು ಗಂಟೆಗೆ ಒಂದು ಕೆಜಿ ಚಾಕೊಲೇಟ್ ಕೇಕ್ ಬೇಕು. |
| Tamil | நாளை மாலை ஐந்து மணிக்கு ஒரு கிலோ சாக்லேட் கேக் வேண்டும். |
| Telugu | రేపు సాయంత్రం ఐదు గంటలకు ఒక కిలో చాక్లెట్ కేక్ కావాలి. |
| Bengali | আগামীকাল বিকেল পাঁচটায় এক কেজি চকলেট কেক চাই। |
| Marathi | मला उद्या संध्याकाळी पाच वाजता एक किलो चॉकलेट केक हवा आहे. |

The expected request is a new order for one 1 kg chocolate cake, tomorrow at 17:00 IST. Use the matching catalogue SKU and compare the price to the current catalogue. Keep the owner approval step.

| Edge case | Expected behavior |
| --- | --- |
| Do ya teen cupcakes | Clarify the quantity. Preserve the historical Do Yatine failure when comparing results. |
| Dedh kilo | Recognize 1.5 kg. Show a weight check if the transcript says 1 kg. |
| Paanch sau rupaye | Compare the amount to ₹500 and require payment verification. |
| Aaj shaam paanch baje | Resolve 17:00 IST when the reference clock is earlier that day. |
| Kal ka order cancel kar do | Ask the owner to identify the order in a thread with several eligible orders. |

Copy the [13 starter labels](speech-fixtures/labels.json) to the private recording folder.

Example label in `labels.json`

```json
[
  {
    "file": "clip-hi-mixed-01.wav",
    "language": "Hinglish",
    "hint": "hinglish",
    "authorized": false,
    "reference": "Didi kal evening five baje one kg chocolate cake chahiye.",
    "expected": {"intent":"order","product":"cake-1","weight_kg":1,"quantity":1,
                 "pickup_date":"tomorrow","pickup_time":"17:00"}
  }
]
```

Run a dry check, then an explicitly authorized live comparison. With `--hints` the runner uses each label's hint. Run a second comparison without hints to measure automatic detection. The runner calls each configured provider once per clip in comparison mode and disables fallback to isolate the providers.

```powershell
uv run --locked python scripts/speech_evaluation.py <private-folder> --dry-run --hints
uv run --locked python scripts/speech_evaluation.py <private-folder> --live --hints
uv run --locked python scripts/speech_evaluation.py <private-folder> --summarize <reviewed-run.json> --report <aggregate.json>
```

The raw report records per-clip text, word error rate, latency and warnings. A reviewer runs each result through the existing inbox in an isolated shop with a fixed reference clock and checks it against the label. In each row's `entity_review` object record true, false, or omit the keys `product`, `weight`, `quantity`, `amount`, `date`, `time` and `intent`. Record `invalid_execution: true` only if an invalid order or payment actually changed business state. Measure fallback separately under a deliberate eligible connection or service failure with a configured backup. Record `fallback_success` for those trials. Missing checks remain pending in the report.

Point `SPEECH_EVALUATION_REPORT` at the aggregate to show the numbers in the Reliability Lab. Compare each provider on coverage and critical-field accuracy before considering latency. Keep the existing default until matched, authorized samples support a change.

## Local implementation audit

| Command | Exit code | Summary |
| --- | --- | --- |
| `uv run --locked pytest -q` | 1 | `1 failed, 189 passed, 32 skipped, 1 warning in 338.63s (0:05:38)`. The run loaded the fallback test before its mock key was added. The corrected test passed in the focused run below. |
| `uv run --locked pytest -q tests/backend/test_wispr_voice.py tests/backend/test_assistant.py tests/backend/test_qumi_bridge.py` | 0 | `24 passed, 1 warning in 18.63s` |
| `npm run browser -- tests/browser/voice.spec.ts` | 0 | `14 passed (44.9s)` |
| `npm test` | 0 | `Test Files  3 passed (3)`, `Tests  5 passed (5)` |
| `npm run build` | 0 | `✓ built in 944ms` |
| `npm run lint` | 0 | ESLint completed with no diagnostics. |
| `uv run --locked python scripts/speech_evaluation.py docs/speech-fixtures --dry-run --hints` | 0 | `dry_run · ready_for_live False · 13 cases · 106 prompt tokens out of 224` |

The Wispr checks used mocked API responses and a mocked stream. The seven supplied multilingual request examples were checked as text. No speech API keys or authorized recordings were configured in this checkout for a live comparison.

## Number normalization and Qumi audit

These checks used text, mocked model outputs, simulated browser input and an isolated SQLite inbox. The integration script uses the handoff examples, creates actual finishing slots in the temporary database and replays each submission. It exercises the Qumi API without external services. The initial integration run returned 422 when the privacy filter encountered an ISO date in the summary. The corrected run keeps ISO dates in structured fields and spells out the month in the summary.

| Command | Exit code | Raw summary |
| --- | --- | --- |
| `uv run --locked pytest -q tests/backend/test_qumi_contract.py tests/backend/test_qumi_bridge.py --tb=short` | 0 | `73 passed in 2.07s` |
| `uv run --locked --with phonenumbers python -m scripts.check_qumi_handoff` | 0 | `14 proposals queued and replayed, conflicts blocked, orders unchanged` |
| `uv run --locked pytest -q --tb=short` in `qumi-app` | 0 | `71 passed, 1 warning in 42.87s` |
| `npm run browser -- tests/browser/voice.spec.ts` | 0 | `15 passed (1.0m)` |
| `uv run --locked ruff check backend tests/backend scripts/check_qumi_handoff.py` | 0 | `All checks passed!` |
| `npm run lint` | 0 | `> eslint src tests/browser` |
| `npm run build` | 0 | `✓ built in 873ms` with a chunk size warning |
| `uv run --locked pytest -q --tb=short` in the repository root | 0 | `263 passed, 32 skipped, 1 warning in 248.05s (0:04:08)` |

The root run started before the summary date correction. The focused bridge tests and isolated inbox replay were rerun after that correction. Both Python suites reported a Starlette TestClient deprecation warning.

Final spelling and adjacency regression run with `uv run --locked pytest -q tests/backend/test_qumi_contract.py tests/backend/test_qumi_bridge.py tests/backend/test_wispr_voice.py --tb=short` exited 0 with `89 passed, 1 warning in 4.56s`. This includes differences between adjacent values and spoken alternatives.
