# R5 · Speech recovery

## Implementation and verification status

|Scope|Status|
|---|---|
|Voice provider integration|Implemented and verified for the tested scope. Groq Whisper (`temperature=0`, dynamic `<224`-token catalogue prompt, ISO-639-1 hints for single languages, auto-detect for Hinglish) is primary and Gemini handles eligible failures.|
|English synthetic transcription|Verified on the labelled clip, a noisy variant and a synthetic Chromium microphone.|
|Hinglish ambiguity handling|Safeguard implemented (`CLARIFICATION_REQUIRED` + transcript guardrail highlights). The historical `"Do Yatine"` / `"Duolingo"` transcription failures below remain preserved.|
|Regional-language speech accuracy (Hindi, Hinglish, Kannada, Tamil, Telugu)|**PENDING** authorized WAV recordings.|
|Physical microphone testing|**PENDING**.|
|Native-speaker validation|**PENDING**.|

Regional speech accuracy is a separate acceptance item. Schema `0011` and Phase 2 WhatsApp inbound `.ogg`/`.opus` voice ingestion reuse this same Groq Whisper primary (`whisper-large-v3-turbo`) + Gemini fallback path with mandatory human review; regional speech accuracy, physical microphone testing, and native-speaker validation remain **PENDING** authorized WAV recordings. [Speech architecture](../VOICE_ARCHITECTURE.md) · [Sample procedure](../MULTILINGUAL_SUPPORT.md)

## Paired evaluation

The [comparison runner](../../scripts/speech_evaluation.py) sent the same two labelled synthetic recordings to each provider, with fallback disabled. All four calls returned HTTP 200. The observation file is `.cache/speech-20270101-094835-385023.json`. The timings below include the network call. The reference for each quantity comes from the original script.

|Input|Groq Whisper Large V3 Turbo|Gemini 3.5 Flash Lite|Entity review|
|---|---|---|---|
|English, three cupcakes at 17:00|“3 chocolate cupcakes for pickup at 5 in the evening.” · 860 ms|“Three chocolate cupcakes for pickup at 5:00 in the evening.” · 2,453 ms|Both preserved the count, item and time. A date is still needed.|
|Hinglish, two or three cupcakes at 17:00|“Do Yatine Chocolate Cupcakes Chahi, pick up at 5 p.m.” · 813 ms|“Duolingo chocolate cupcakes chahai pick up at 5:00 p.m.” · 5,500 ms|Both preserved the item and time. Both lost the quantity choice.|

Each provider preserved one of two quantity expressions and both pickup times. This sample cannot establish which provider is more accurate across languages. Keep Whisper first with Gemini for eligible service failures. The observed Whisper times were shorter. The backend now requires clarification for spoken alternatives, common ranges and the observed fused “do ya” wording. A missing or unsupported quantity still requires review. Transcription cannot recover omitted words reliably. The owner must compare the transcript against the spoken request before applying it.

Five authorized private voices were created. Sound returned the Hindi and Hinglish takes, but the session had no supported local file transfer. One recovery lookup per take returned the same file references. Sound blocked the Kannada clip. Generation stopped before the Tamil and Telugu takes. The five planned scripts and expected business fields are in `.cache/multilingual/labels.json`. These are reference labels, not observed results.

|Fixture|Fictional scenario|Expected business fields|
|---|---|---|
|hi.wav|मीरा के लिए कल शाम पाँच बजे दो चॉकलेट कपकेक चाहिए।|Meera, two chocolate cupcakes, tomorrow at 17:00.|
|hinglish.wav|Riya ke order mein do ya teen brownies add kar do, pickup kal shaam chhe baje.|Riya, add two or three brownies, tomorrow at 18:00. Ask which quantity.|
|kn.wav|ನನ್ನ ಹೆಸರು ಅನಿತಾ. ಕೇಕ್ ಆರ್ಡರ್‌ಗೆ ಐನೂರು ರೂಪಾಯಿ ಮುಂಗಡ ಕಳುಹಿಸಿದ್ದೇನೆ.|Anita, ₹500 advance claim for a cake. Require verification.|
|ta.wav|என் பெயர் காவ்யா. நாளை காலை பத்து மணிக்கான கேக் ஆர்டரை ரத்து செய்யுங்கள்.|Kavya, cancel tomorrow's 10:00 cake order with owner confirmation.|
|te.wav|నా పేరు లత. రేపు సాయంత్రం ఐదు గంటలకు మూడు కప్ కేకులు కావాలి. ఒక్కోటి ఎనభై రూపాయలా?|Latha, three cupcakes tomorrow at 17:00. ₹80 each is a price question.|

To resume with authorized fictional recordings, place the WAVs beside that label file using the filenames listed there. Verify the scripts against the recorded words and revise the labels for any different recordings. The runner saves separate results for every run and leaves the entity review field open for manual comparison.

```powershell
.venv/Scripts/python.exe scripts/speech_evaluation.py .cache/multilingual --live
```

**Deferred speech acceptance.** Native-script speech, names, monetary expressions and cancellations lack paired live evidence. Physical microphones and native-speaker accuracy remain unverified. These items remain open during independent recovery.

**Partial verification.** Groq Whisper is the automatic first choice when the Groq credential is configured. Gemini remains available as a direct selection or one fallback after eligible service failures. The owner can select a language hint, retry a failed clip, see the original text after editing and explicitly apply the result. Clips stay in memory. The app forwards fictional audio to an external service. Provider storage and retention need separate review before any real customer use.

On 1 January 2027 IST, the configured Groq account returned a valid transcript using `whisper-large-v3-turbo` with fallback disabled. The [Chromium synthetic microphone probe](../../scripts/voice_audit.mjs) returned HTTP 200, checked that the message was empty before Use transcript, and confirmed zero orders. The English input was “Three chocolate cupcakes for pickup at five in the evening.”

|Synthetic input|Response|Entity check|Direct API wall time|
|---|---|---|---:|
|English WAV|3 chocolate cupcakes for pickup at 5 in the evening.|Item, count and time matched|1.81 s|
|Same WAV with seeded additive noise|3 chocolate cupcakes for pickup at 5 in the evening.|Item, count and time matched|0.94 s|
|Hinglish WAV, “Do ya teen chocolate cupcakes chahiye, pickup at five PM.”|Do Yatine Chocolate Cupcakes Chahi, pick up at 5 p.m.|Item and time matched. The two-or-three choice was lost.|1.31 s|

The English variants share one source. They are not independent samples. There is no population accuracy estimate. The Hinglish result requires owner correction before interpretation. Native Hindi, Kannada, Tamil and Telugu speech samples are outstanding. The available Windows voices are English only. The optional Wispr Flow API was reviewed and remains disabled without an authorized key. Its editing behavior would require independent checks for names, quantities and times. [Groq speech formats](https://console.groq.com/docs/speech-to-text) · [Rate limits](https://console.groq.com/docs/rate-limits) · [Wispr Flow](https://api-docs.wisprflow.ai/introduction)

The published free-tier limits are 10 requests per minute, 100 per day, 1,800 audio seconds per hour and 7,200 per day. Account-specific limits are unverified. The app enforces a 1 MiB decoded limit, 15 seconds for browser recording and PCM WAV duration validation. WebM and Ogg use signature and size checks. The [API tests](../../tests/backend/test_assistant.py) simulate success, empty transcript, malformed output, quota and timeout. Only quota and timeout in those tests trigger fallback.
