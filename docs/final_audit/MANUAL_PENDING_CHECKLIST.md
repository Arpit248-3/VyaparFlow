# Manual & External Pending Verification Checklist

This checklist isolates items that require external human recordings, physical hardware, live third-party approvals, or future hosted deployment — kept explicitly **`PENDING`** without fabricated passes.

| Category | Item | Why External / Remaining Prerequisite | Status |
| :--- | :--- | :--- | :--- |
| **R5 Voice Accuracy** | Hindi, Hinglish, Kannada, Tamil & Telugu WAV speech accuracy scoring | Requires authorized native-speaker WAV recordings + reference transcripts run via `scripts/speech_evaluation.py` | **PENDING** |
| **Hardware Audio** | Real physical microphone capture across Android/desktop mics | Requires human operator speaking into physical device mic (`FA` Chromium tests cover synthetic MediaRecorder API only) | **PENDING** |
| **Native Linguistics** | Independent native-speaker accuracy & naturalness grading (`hi`, `kn`, `ta`, `te`, `hi-Latn`) | Requires bilingual human evaluators | **PENDING** |
| **Meta WhatsApp App** | Live customer handset messages when Meta app is in Development vs Published mode | Requires Meta Business App review / Production phone onboarding if external customers beyond test numbers will message | **OPTIONAL / PENDING HOSTING** |
| **Razorpay Test / Live** | External Razorpay Checkout popup with hosted merchant Test Keys (`rzp_test_`) | Optional `rzp_test_` credentials in `.env`; live payments (`rzp_live_`) strictly out of scope & blocked locally | **OPTIONAL INTEGRATION** |
| **External Hosting & UAT** | Production VPS/Vercel deploy + independent baker field evaluation + final 2–3 min demo screen recording | Future stage explicitly outside local-only release freeze | **PENDING / FUTURE SCOPE** |
