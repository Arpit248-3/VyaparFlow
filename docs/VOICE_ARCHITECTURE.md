# Voice architecture

With `SPEECH_PROVIDER=auto`, the backend selects Groq Whisper (`whisper-large-v3-turbo`) when configured and uses Gemini only for eligible transient service/network failures (`GEMINI_API_KEY`) or when Whisper is unconfigured. Text interpretation maintains separate provider routing (`providers.py`). The hosted transcription route uses the existing request budget. Local Wispr streaming has a 45-second session limit.

## Wispr Flow

Select `SPEECH_PROVIDER=wispr` and set `WISPR_FLOW_API_KEY` on the server. The existing `auto` selection continues to use configured Groq Whisper or Gemini. Wispr optionally uses one backup via `WISPR_SPEECH_FALLBACK=whisper` or `gemini` on an eligible service failure. The standard browser flow calls one primary per recording.

Wispr uploads accept 16 kHz mono PCM WAV. The browser normalizes supported compressed uploads, and a server with FFmpeg on PATH can convert other WAV, WebM and Ogg clips, including WhatsApp notes. Set a language hint when the speaker's language is known. Hinglish sends Hindi and English hints to Wispr. Auto omits hints. The other-language control accepts two-letter ISO language codes and optional region tags. Availability and quality vary by provider. See the [Wispr request schema](https://api-docs.wisprflow.ai/request_schema).

Local Wispr microphone recording streams PCM through the authenticated VyaparFlow WebSocket. The browser displays interim text when Wispr emits it and keeps the final output editable. The stream supports up to 45 seconds. Uploads retain the 15-second limit, including short recordings retried after a failed stream. Hosted environments use the upload path. The original transcript can be inspected after edits. See the [Wispr WebSocket protocol](https://api-docs.wisprflow.ai/websocket_api) and [voice evaluation protocol](VOICE_EVALUATION.md).

## Whisper determinism & safe bakery prompting

- `backend/voice.py` calls Groq Whisper with `temperature=0` to minimize non-deterministic drift on Indian currency and numbers.
- Single-language selections (`hi`, `kn`, `ta`, `te`, `en`, `mr`, `bn`) pass an explicit ISO-639-1 `language` hint; `Hinglish (Auto-detect)` omits `language` so mixed Hindi-English bakery phrasing is not forced into pure Devanagari or Latin corruption.
- `build_whisper_prompt()` constructs a compact dynamic bakery vocabulary prompt strictly capped under `224` tokens from active database catalogue SKUs plus Indian bakery essentials (`eggless`, `kg`, `half kg`, `box`, `cupcakes`, `rupees`, `INR`, `advance`, `UPI`, `aaj`, `kal`, `parso`, `subah`, `shaam`, `baje`, `do ya teen`).

## Human-in-the-loop safety & WhatsApp voice note routing

- In the UI (`src/Voice.tsx`), audio transcripts are never applied automatically: transcripts land in an editable review field with highlighted post-transcription warnings for quantities, INR amounts (`₹`), spoken alternatives (`do ya teen`, `2-3`, `ek ya do`, fused forms), customer names, and pickup timings. The owner can compare against the original text, edit, and explicitly click **Use transcript**.
- WhatsApp voice notes ingested via Meta Cloud API (`audio/ogg` / OPUS, `<= 25 MB` downloaded with `WHATSAPP_ACCESS_TOKEN`) or native `.zip` chat exports (`PTT-*.opus`) route through the exact same transcription service (`backend/voice.py`) and enter Inbox with `transcribed` status, still requiring explicit owner review (`Analyze with AI` -> AI Quality Guardian -> **Approve**).
- `backend/voice.py` validates base64/bytes size (1 MiB for transcription inputs. WhatsApp downloads have a separate transport limit), file signatures (PCM WAV duration/header, WebM, Ogg/Opus), and keeps browser recordings in memory rather than storing raw audio blobs in business order ledgers. External API retention requires independent policy review before real customer data is sent.
- Regional-language speech accuracy (`Hindi`, `Hinglish`, `Kannada`, `Tamil`, `Telugu`), physical microphone testing, and native-speaker validation remain **`PENDING`**. [Paired results & historical `"Do Yatine"` failure](recovery/PHASE_R05.md) · [Deferred sample procedure](MULTILINGUAL_SUPPORT.md)

## Qumi voice handoff

Run the updated Qumi desk locally and set `QUMI_VOICE_BRIDGE=true` in the local VyaparFlow environment. Use `QUMI_PORT` if Qumi listens on a port other than 8765. Configure the existing text extraction provider for VyaparFlow. The bridge is available in local mode.

For WhatsApp audio, choose **Review voice note for Qumi** and correct the transcript before sending it. The adapter uses the stored sender phone, original WhatsApp message ID and receipt date. For browser voice, choose **Use transcript**, provide the customer phone and send the reviewed text from the Qumi section. The review keeps its recording ID for retries while open.

The adapter reads Qumi's catalogue, extracts a Qumi proposal and submits it through `POST /api/inbox`. Retry the same reviewed text if a request times out. A replay returns the original inbox ID. Different reviewed text for an already submitted message returns 409. Open that inbox entry in Qumi to correct or approve the order. See the [Qumi JSON handoff](../qumi-app/docs/ai-handoff.md).

### Number recognition and owner review

The server normalizes Unicode decimal digits and uses a cached reverse index of the number spellings supplied by `indic-numtowords` for English, Hindi, Kannada, Tamil, Telugu, Bengali, Marathi, Gujarati, Malayalam, Punjabi, Urdu, Odia and Assamese. It covers the Qumi item count range of 1 through 999. Common romanizations and recognition variants are aliases for individual words. Other languages and dialects can contain words the index misses. Unrecognized speech is still subject to the extraction prompt and owner review.

The longest complete spelling wins. “Forty two” becomes one value. A run of numeric values such as “chaar paanch” or “३ 7 or 12” triggers clarification before extraction. The server maps spans back to the original text. The microphone editor displays the detected choices and accepts a correction, then checks the edited text again via `POST /api/voice/check`. This endpoint performs no AI calls or database writes. Separate numbers such as “2 cakes at 5 PM” prompt verification of the individual fields. Dates, decimal weights and explicit “from X to Y” changes have separate handling. The transcript remains editable. A speech provider that drops one of the alternatives can leave insufficient evidence to detect it.

### Qumi routing

With the local bridge enabled, use **Review message for Qumi** for typed input or **Review text for Qumi** for WhatsApp text. The final customer message in the editor is the source for browser submission. Both typed and voice paths use the same proposal validator. Existing VyaparFlow review and payment APIs keep their independent contracts.

| Request | Proposal | Owner sees |
| --- | --- | --- |
| New order | `create` with item counts | Dish names and requested counts |
| Increase or decrease | `change` with `add` or `subtract` | Increment or decrement |
| Set final quantity | `change` with `set` | New total |
| Remove a line | `change` with `remove` | Entire line removed |
| Swap | `change` with `replace` | Old and new dishes, partial or whole replacement |
| Edit date, slot or inscription | `change` with changed fields only | Requested values or explicit clearing |
| Cancel | `cancel` | Entire order cancellation request |
| Unresolved | `clarify` | Question, with drafting blocked |

The AI supplies a proposal including `summary_en`. The bridge validates the complete handoff schema and checks the catalogue, slots and affected dishes, then renders the English summary from those fields. This prevents conflicting model prose from directing the owner. Invalid proposals return 422. Only the adapter supplies sender metadata, original source ID and review digest. The AI has no write access to order, stage, payment or refund endpoints. All proposals go to `POST /api/inbox`. The desk handles order matching, revisions, availability and approval as described in the [owner API](../qumi-app/docs/owner-api.md).
