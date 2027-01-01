# Multilingual support and deferred speech evaluation

The interface offers English (`en`), Hindi (`hi`), Kannada (`kn`), Tamil (`ta`), and Telugu (`te`). All `359` UI localization keys in `src/language.ts` and `src/regional.ts` have zero missing entries verified by `src/language.test.ts` and Chromium switching (`tests/browser/phase5-features.spec.ts`), preserving the active workspace and form inputs. The message selector also accepts Hinglish, Marathi and Bengali. For voice transcription, `Hinglish (Auto-detect)` leaves Whisper language auto-detection enabled while single-language selections (`hi`, `kn`, `ta`, `te`, `en`, `mr`, `bn`) pass an explicit ISO-639-1 hint (`temperature=0`) plus a dynamic `<224`-token bakery catalogue prompt. Regional speech accuracy, native-speaker review and physical devices remain **PENDING**.

## Required audio format & local conversion

- **Required runner format:** Uncompressed PCM WAV, 16-bit signed little-endian, mono, 16 kHz, duration `<= 15 s`, size `<= 1 MiB` (`1,048,576` bytes).
- **Accepted alternatives in `/api/voice/transcribe`:** `.webm` (Opus/WebM) and `.ogg` (Ogg Opus) up to `1 MiB` decoded, or `48 kHz` stereo 16-bit PCM WAV converted automatically by `scripts/speech_evaluation.py` when `> 1 MiB` (still `<= 15 s`).
- **Converting `.m4a`, `.ogg`, or `.mp3` phone recordings locally on Windows PowerShell (before running the paired runner):**

```powershell
# Replace input.m4a with .ogg or .mp3 as needed (requires ffmpeg installed locally)
ffmpeg -y -i input.m4a -ac 1 -ar 16000 -sample_fmt s16 -t 15 .cache/multilingual/hi.wav
```

## Reference fixtures, transcripts & expected extracted fields

Place the five authorized fictional WAV recordings under `.cache/multilingual/` matching `.cache/multilingual/labels.json`. If the spoken wording differs, revise `reference` and `expected` in `labels.json` first—never alter historical evidence.

|Filename|Language|Exact reference transcript|Expected extracted business fields|
|---|---|---|---|
|`hi.wav`|Hindi|`मीरा के लिए कल शाम पाँच बजे दो चॉकलेट कपकेक चाहिए।`|`intent`: `order`, `customer`: `Meera`, `sku`: `cupcake`, `quantity`: `2`, `pickup`: tomorrow `17:00 IST`|
|`hinglish.wav`|Hinglish|`Riya ke order mein do ya teen brownies add kar do, pickup kal shaam chhe baje.`|`intent`: `change`, `customer`: `Riya`, `sku`: `brownie`, `quantity`: `CLARIFICATION_REQUIRED` (`do ya teen`), `pickup`: tomorrow `18:00 IST`|
|`kn.wav`|Kannada|`ನನ್ನ ಹೆಸರು ಅನಿತಾ. ಕೇಕ್ ಆರ್ಡರ್‌ಗೆ ಐನೂರು ರೂಪಾಯಿ ಮುಂಗಡ ಕಳುಹಿಸಿದ್ದೇನೆ.`|`intent`: `claim`, `customer`: `Anita`, `amount`: `₹500` advance claim (owner verification required)|
|`ta.wav`|Tamil|`என் பெயர் காவ்யா. நாளை காலை பத்து மணிக்கான கேக் ஆர்டரை ரத்து செய்யுங்கள்.`|`intent`: `cancel`, `customer`: `Kavya`, `sku`: `cake`, `pickup`: tomorrow `10:00 IST` (owner confirmation required)|
|`te.wav`|Telugu|`నా పేరు లత. రేపు సాయంత్రం ఐదు గంటలకు మూడు కప్ కేకులు కావాలి. ఒక్కోటి ఎనభై రూపాయలా?`|`intent`: `order` / price enquiry, `customer`: `Latha`, `sku`: `cupcake`, `quantity`: `3`, `pickup`: tomorrow `17:00 IST`, price check `₹80 each`|

## Running the comparison runner (Windows PowerShell)

1. Validate `labels.json`, dynamic Whisper prompt token count (`< 224`), and local WAV presence without calling external providers:

```powershell
.venv\Scripts\python.exe scripts\speech_evaluation.py .cache\multilingual --dry-run
```

2. When authorized WAVs are in place, run one live paired comparison (Whisper vs. Gemini with fallback disabled):

```powershell
.venv\Scripts\python.exe scripts\speech_evaluation.py .cache\multilingual --live
```

Use `--hints` for a separate planned pass after adding per-case `hint` codes (`hi-IN`, `hinglish`, `kn-IN`, `ta-IN`, `te-IN`). Preserve original outputs and avoid repeated runs to chase scores.

## Scoring procedure & result recording format

Each run writes `.cache/multilingual/speech-YYYYMMDD-HHMMSS-ffffff.json` containing an array of observation objects:

```json
{
  "file": "hinglish.wav",
  "language": "Hinglish",
  "reference": "...",
  "expected": "...",
  "sha256": "<source-wav-sha256>",
  "provider": "whisper | gemini",
  "model": "whisper-large-v3-turbo | gemini-3.5-flash-lite",
  "status": 200,
  "transcript": "<unedited output>",
  "warnings": [{"kind": "...", "label": "...", "matches": ["..."]}],
  "hint_used": "auto",
  "ms": 813,
  "entity_review": {
    "transcript_exact": false,
    "quantity_preserved": false,
    "currency_preserved": null,
    "pickup_preserved": true,
    "reviewer_notes": "Record actual field-by-field comparison."
  }
}
```

Scoring rules:
- Mark `quantity_preserved: true` for `hinglish.wav` **only** if both alternatives (`2` and `3` / `"do ya teen"`) and their uncertainty survive (never accept silent collapse or `"Do Yatine"`).
- Distinguish a `claim` (`₹500` advance) from verified money (`verified_paise` stays `0`), and a price question (`₹80 each?`) from an agreed booking.
- Record absent or misheard names/timings separately and keep `Regional-language speech accuracy`, `Physical microphone testing`, and `Native-speaker validation` as `PENDING` until scored.
