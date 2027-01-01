# AI interpretation

## Speech processing

The backend sends the submitted clip to Groq Whisper when the Groq key is available. Set `SPEECH_PROVIDER=gemini` for direct Gemini transcription or `SPEECH_PROVIDER=whisper` to require Whisper as the first choice. The default is `auto`. `GEMINI_SPEECH_FALLBACK=false` disables the single fallback on eligible service failures. Speech configuration is independent of text fallback. The editable transcript requires owner action before intake. [Evaluation and privacy scope](recovery/PHASE_R05.md)

## Text processing

Gemini is the primary provider. The default model is gemini-3.5-flash-lite. The authenticated model list and actual generation responses confirmed its availability. [Model and pricing](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) · [Structured output](https://aistudio.google.com/docs/structured-output) · [Thinking configuration](https://aistudio.google.com/docs/thinking)

Groq is optional. Its production catalogue lists openai/gpt-oss-20b with strict JSON schema support. The model identifier belongs to Groq's API and uses a Groq credential. [Groq models](https://console.groq.com/docs/models) · [Strict mode](https://console.groq.com/docs/structured-outputs)

## Request boundary

The Provider protocol in backend/providers.py accepts the system prompt, fictional source and output schema. Gemini uses generateContent with responseJsonSchema and a header key. Groq uses its chat completions endpoint with strict response_format. Only the message, catalogue labels and shop date are supplied. [Google API reference](https://aistudio.google.com/api-reference/generate-content) · [Groq API reference](https://console.groq.com/docs/api-reference)

The shared Pydantic model requires an intent, nullable SKU, nullable quantity, nullable pickup and notes. Unknown keys, invalid types, invalid calendar values, unsupported products and past pickup times are rejected. Nulls leave the proposal incomplete. Only the backend can calculate and commit the quote. A saved draft precedes inference. Retries perform no database writes. A successful interpretation updates the original draft once. Owner approval remains explicit and versioned.

## Failure policy

Each request uses a six-second HTTP timeout. Gemini retries once on network and timeout errors or HTTP 408, 500, 502, 503 and 504. HTTP 404 and 429 go directly to the optional fallback. Exhausted transient attempts can also use Groq. At most two Gemini calls and one Groq call occur per intake. Groq requires both an enabled flag and a key.

Missing primary credentials, authentication errors, refusals, safety blocks, malformed output and unclear requests retain the manual draft. These conditions never trigger fallback. No customer content, raw response or credential is recorded in provider logs. Both accounts passed the live check. A one-second delay precedes the single retry. Explicit AM/PM contradictions are rejected and dates without time evidence remain incomplete. See [evaluation](AI_EVALUATION.md).
