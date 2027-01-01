# Voice architecture

With `SPEECH_PROVIDER=auto`, the backend selects Groq Whisper (`whisper-large-v3-turbo`) when configured and uses Gemini only for eligible transient service/network failures (`GEMINI_API_KEY`) or when Whisper is unconfigured. Text interpretation maintains separate provider routing (`providers.py`). A clip consumes one budget unit (two when fallback is active).

## Whisper determinism & safe bakery prompting

- `backend/voice.py` calls Groq Whisper with `temperature=0` to minimize non-deterministic drift on Indian currency and numbers.
- Single-language selections (`hi`, `kn`, `ta`, `te`, `en`, `mr`, `bn`) pass an explicit ISO-639-1 `language` hint; `Hinglish (Auto-detect)` omits `language` so mixed Hindi-English bakery phrasing is not forced into pure Devanagari or Latin corruption.
- `build_whisper_prompt()` constructs a compact dynamic bakery vocabulary prompt strictly capped under `224` tokens from active database catalogue SKUs plus Indian bakery essentials (`eggless`, `kg`, `half kg`, `box`, `cupcakes`, `rupees`, `INR`, `advance`, `UPI`, `aaj`, `kal`, `parso`, `subah`, `shaam`, `baje`, `do ya teen`).

## Human-in-the-loop safety & WhatsApp voice note routing

- In the UI (`src/Voice.tsx`), audio transcripts are never applied automatically: transcripts land in an editable review field with highlighted post-transcription warnings for quantities, INR amounts (`₹`), spoken alternatives (`do ya teen`, `2-3`, `ek ya do`, fused forms), customer names, and pickup timings. The owner can compare against the original text, edit, and explicitly click **Use transcript**.
- WhatsApp voice notes ingested via Meta Cloud API (`audio/ogg` / OPUS, `<= 25 MB` downloaded with `WHATSAPP_ACCESS_TOKEN`) or native `.zip` chat exports (`PTT-*.opus`) route through the exact same transcription service (`backend/voice.py`) and enter Inbox with `transcribed` status, still requiring explicit owner review (`Analyze with AI` -> AI Quality Guardian -> **Approve**).
- `backend/voice.py` validates base64/bytes size (`<= 1 MiB` for browser/evaluation clips, `<= 25 MiB` for downloaded WhatsApp media), file signatures (PCM WAV duration/header, WebM, Ogg/Opus), and keeps browser recordings in memory rather than storing raw audio blobs in business order ledgers. External API retention requires independent policy review before real customer data is sent.
- Regional-language speech accuracy (`Hindi`, `Hinglish`, `Kannada`, `Tamil`, `Telugu`), physical microphone testing, and native-speaker validation remain **`PENDING`**. [Paired results & historical `"Do Yatine"` failure](recovery/PHASE_R05.md) · [Deferred sample procedure](MULTILINGUAL_SUPPORT.md)
