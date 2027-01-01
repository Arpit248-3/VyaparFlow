# Manual QA

The Gemini migration repeat audit used a fresh SQLite browser database with both provider keys disabled. Eleven browser cases passed. The opt-in live check stopped at the missing Gemini credential.

Phase 1 automated Chromium tests checked order entry, editing, approval and reload at 320, 390 and 1440 px. The manual configuration check found only .env.example. Physical device and owner trials are pending.

Windows loopback HTTP smoke returned ok from port 8000 and ready through the Vite proxy at port 5173. An initial five-second proxy request timed out during browser startup. A subsequent curl request with a 15-second limit succeeded. Browser evidence is recorded in the phase reports.
