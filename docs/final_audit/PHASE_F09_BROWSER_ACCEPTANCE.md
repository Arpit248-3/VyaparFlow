# Phase F9 — Real Rendered Browser Acceptance Audit

**Status:** Passed (`60 / 60` Chromium Playwright checks + `Live Gemini Browser Flow` + DB assertions)  
**Protected Workspace:** Production-like local manual workspace `6551e436-a76f-4620-829e-5b32b77d6493` remained untouched; all tests ran against isolated temporary SQLite databases and ephemeral ports.

---

## 1. Automated Chromium Playwright Suite (`60 Passed, 0 Failed, 0 Skipped`)

Executed post-final-edit (`npm run browser`):

| Suite File | Coverage Summary | Verdict |
| :--- | :--- | :--- |
| `tests/browser/conversations.spec.ts` | Multi-turn workspace flows, locale switching (`en`/`hi`/`kn`/`ta`/`te`), copyable replies, promise warnings, voice intake | **Passed** |
| `tests/browser/demo.spec.ts` | Isolated demo workspace entry (`Explore a sample week`), catalogue browsing, kitchen & order workflows | **Passed** |
| `tests/browser/phase5-features.spec.ts` | Collapsible sidebar, workspace layout switcher, clickable Product Detail Drawer + BOM editing, all 5 themes, 21 product photos (`naturalWidth > 0`) | **Passed** |
| `tests/browser/razorpay.spec.ts` | Razorpay Local Deterministic Simulator modal (UPI `success@razorpay`, `failure@razorpay`, `pending@razorpay`, Card, Test Links, Refunds) | **Passed** |
| `tests/browser/release.spec.ts` | Full-viewport layout & overflow checks (`390px` mobile / desktop), keyboard accessibility, clean restart persistence | **Passed** |
| `tests/browser/whatsapp.spec.ts` | WhatsApp Connections panel, signed `SIMULATED INBOUND EVENT` Meta webhook delivery, `.txt`/`.zip` import & review (`WAHA` disabled) | **Passed** |
| `tests/browser/final-acceptance/acceptance.spec.ts` | `FA-GOLDEN-DAY`, `FA-DEFECT-CE-UI`, `FA-RESPONSIVE-THEMES-CATALOGUE` | **Passed (`3/3`)** |

---

## 2. Final Acceptance Parameterized Browser Scenarios (`acceptance.spec.ts`)

1. **`FA-GOLDEN-DAY` — End-to-End Multi-Customer Day & Reload Persistence**
   - Creates fresh workspace -> approves order (`₹800`) -> verifies ingredient reservation -> tests `1 kg -> 1.5 kg` upgrade (`₹1,200`) -> records `₹500` manual advance + owner verification (`₹700` remaining) -> completes `₹700` simulated Razorpay checkout (`₹0` due) -> advances preparation in Kitchen -> checks Orders, Customers, Payments, and Reports -> reloads browser page and asserts exact persisted DOM values.
2. **`FA-DEFECT-CE-UI` — Defect C & Defect E Real Browser Regression**
   - Submits `"Didi maine 500 rupees advance pay kar diye hain, baaki pickup ke time dunga."` -> asserts heading **`Review payment claim`** (never `"Review order"`), prefilled `500` amount in `Pending payment claim details`, single active order selection -> submits inline pending claim (`reported`) -> asserts balance stays unchanged until explicit owner receipt verification -> verifies claim -> checks updated balance.
3. **`FA-RESPONSIVE-THEMES-CATALOGUE` — Cross-Theme, Multi-Viewport & Accessibility Sweep**
   - Iterates across all 5 themes (`Saffron Patisserie`, `Berry Velvet`, `Emerald Bazaar`, `Royal Peacock`, `Midnight Ganache`), desktop `1440px` & mobile `390px` viewports, collapsible sidebar, product detail drawer, all `21` product thumbnails (`naturalWidth > 0`), Reliability Lab interactive category filter + JSON/CSV downloads, asserting zero console `pageerror`s and zero horizontal overflow.

---

## 3. Live AI Rendered Chromium + Direct SQLite Inspection (`LIVE_BROWSER_EVIDENCE.json`)

Executed against real local Gemini (`gemini-3.5-flash-lite`) + isolated temporary SQLite database (`.cache/live-f9-jEFiIL/live-f9.db`):

1. **Step 1 — Order Creation:** Hinglish message approved -> persisted `1 × Eggless chocolate cake · 1 kg`, `₹800`, `2027-01-03 · 17:00 IST`, `Happy Birthday Riya` (`Revision 1`).
2. **Step 2 — Weight Upgrade:** `"1 kg ki jagah 1.5 kg eggless chocolate cake kar dena, baaki sab same."` -> upgraded `Revision 2`, `₹1,200`, preserved pickup slot & inscription.
3. **Step 3 — Defect A Live AI:** `"Didi confirm kar dena mera kal 5 baje wala 1.5 kg eggless chocolate cake, Happy Birthday Riya."` -> Heading rendered **`Review confirmation enquiry`**, grounded reply shown, screenshot captured at [f9-defect-a-enquiry.png](../screenshots/f9-defect-a-enquiry.png).
4. **Step 4 — Defect B Live AI:** Explicit no-change enquiry -> rendered **`Review confirmation enquiry`**, copied contextual reply (`copied_reply: true`).
5. **Step 5 — Defect C Live AI + Verification:** `"Didi maine 500 rupees advance pay kar diye hain..."` -> prefilled `500` in inline claim card (screenshot: [f9-defect-c-claim.png](../screenshots/f9-defect-c-claim.png)), submitted claim -> verified via owner control (`live-adv-500`) -> SQLite asserted `orders: [('Eggless chocolate cake · 1.5 kg', 1, 120000, 3, 'confirmed', 'Happy Birthday Riya')]`, `payments: [(50000, 'verified', 'live-adv-500')]` ([f9-live-final-order.png](../screenshots/f9-live-final-order.png)).
   - *Observed console note:* Two initial unauthenticated session bootstrap checks (`401`) occurred prior to workspace creation during headless script startup; zero uncaught JS `pageerror`s occurred.

---

## 4. Boundaries Maintained Honestly

- Signed Meta webhook tests in `whatsapp.spec.ts` use clearly labeled **`SIMULATED INBOUND EVENT`** fixtures; prior genuine phone message (`LIVE META EVENT`) remains preserved in local workspace `6551e436-...`.
- Voice browser checks exercise headless synthetic MediaRecorder stream validation; physical device microphone hardware testing and regional-language WAV accuracy remain **`PENDING`**.
