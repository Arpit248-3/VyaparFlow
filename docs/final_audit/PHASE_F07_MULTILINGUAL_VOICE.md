# Phase F7 — Multilingual UI, AI Interpretation & Voice Architecture Boundaries

**Status:** UI Translation & Guardrails Verified (`vitest` `5/5`, Chromium `5` languages, `pytest`); **Regional WAV Speech Accuracy, Physical Microphone, & Native-Speaker Validation remain `PENDING`**

---

## Distinction: UI Translation vs AI Interpretation vs Speech Accuracy

1. **Multilingual UI Localization (`src/language.ts`, `src/regional.ts`, `src/language.test.ts`)**:
   - Full UI translation parity verified automatically by Vitest (`language.test.ts`) across all 5 languages: English (`en`), Hindi (`hi`), Kannada (`kn`), Tamil (`ta`), and Telugu (`te`).
   - Verified in Chromium across locale switches & page reloads (`conversations.spec.ts`, `phase5-features.spec.ts`) without untranslated keys, broken layouts, or horizontal overflow.
2. **Multilingual AI & Deterministic Parsing (`backend/conversations.py`, `backend/pickup.py`, `backend/languages.py`)**:
   - Handles Unicode decimal numerals (`०-९`, `০-৯`, `೦-೯`, `௦-௯`, `౦-౯`), Hinglish terms (`aaj`, `kal`, `parso`, `subah`, `shaam`, `raat`, `baje`, `ki jagah`, `baaki sab same`, `confirm kar dena`, `ek aur`), and catalogue aliases across Devanagari/Kannada/Tamil/Telugu/Bengali scripts.
3. **Voice Pipeline (`backend/voice.py`, `src/Voice.tsx`)**:
   - Uses Groq Whisper primary (`temperature=0`, conditional ISO-639-1 hints only for non-Hinglish single-language selection, dynamic catalogue prompt `< 224` tokens) + Gemini fallback for eligible failures (`Unavailable` / `Transient`).
   - Rejects empty recordings, invalid base64 (`422`), corrupt headers, unsupported MIME types, oversized payloads (`> 1 MiB`), and preserves manual editability + cancellation + `currency_claim`/`ambiguous_quantity` warnings.
   - Ambiguous speech phrases (`"Do ya teen"`, `"Do Yatine Chocolate Cupcakes"`, `"2-3"`, `"ek ya do"`) trigger `AMBIGUOUS_QUANTITY` & `CLARIFICATION_REQUIRED`, blocking silent booking (`422`).
4. **Honest `PENDING` Scope (`GET /api/speech/status`)**:
   - `Regional-language speech accuracy (Hindi, Hinglish, Kannada, Tamil, Telugu)`: **PENDING authorized WAV recordings**.
   - `Physical microphone testing`: **PENDING**.
   - `Native-speaker validation`: **PENDING**.
   - No synthetic voices generated; historical Hinglish failure (`"do ya teen"` -> `"Do Yatine"`) explicitly preserved.
