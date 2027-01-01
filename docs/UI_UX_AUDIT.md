# Local UI and accessibility audit

## Demonstration experience

Onboarding presents **Explore a sample week** and **Start a fresh workspace** as separate choices. In a fresh workspace the first-order card points to Intake and explains how to open the sample in a separate browser session. The Intake examples fill the customer, conversation, review type and source as applicable. They wait for the owner to choose **Review message**.

The desktop rail links to the catalogue, payments and reports, and Reliability Lab. On mobile those destinations are under **More**. The existing section anchors remain in use. On navigation, the active link reflects the addressed section and focus moves to that destination. In-session jumps keep the unsaved intake text. The catalogue filters the current bakery’s entries by name or size and shows the unit price and ingredient estimate. [Browser checks](../tests/browser/demo.spec.ts)

The five-theme Chromium probe again checked 320, 360, 390, 430, 768, 1024, 1440 and 1920 px. It found no sampled horizontal overflow, clipping, overlapping panels or undersized controls. The lowest sampled contrast remained 5.18:1. The regression suite checks chart entrance animation, reduced motion, exact tooltip amounts, theme persistence and approval across all five themes.

The production-mode Golden Day produced 18 local screenshots in `.cache/demo-golden-final`, including onboarding, the inbox, catalogue, voice, the blocked change, approval, claim verification and reconciliation. The earlier `demo-baseline` folder has 26 captures of the previous interface. [Golden Day results](FINAL_LOCAL_AUDIT.md#final-demonstration-and-implementation-freeze)

## Dashboard, charts and themes

The current workspace puts four daily figures above the weekly chart and exception queue. On a narrow screen, Needs attention appears above the weekly chart. At desktop widths the navigation moves to a left rail. The intake, editable proposal and approval remain in the same workspace so the owner can keep a draft open while changing the view or theme. [Design system](DESIGN_SYSTEM.md)

|View|Evidence|
|---|---|
|Weekly activity|Seven pairs of bars come from `/api/week`. The browser compares their relative heights to the API values and reads the exact rupee values from a keyboard-accessible tooltip. The seven-day report supplies dates and amounts in text. A failed request can be retried from the panel.|
|Day reconciliation|The ring uses the actual counts for the five stages. Text beside it supplies the same counts. The four daily figures link to reconciliation, weekly activity or the exception queue.|
|Stock and payments|Stock bars show available and reserved amounts alongside the ingredient figures. The mock payment bar shows net verified funds and outstanding balance when they sum to the current order total.|
|Theme and motion|The five themes preserve unsaved intake, the current quote and the approved order after reload in Chromium. Tests cover keyboard focus return, mobile navigation, hover and reduced motion. [Theme system](THEME_SYSTEM.md)|
|Technical evidence|At 320 px with 125% text sizing, the Reliability Lab keeps labels readable beside the values. The aligned columns now let the longer provider-token values wrap.|

Chromium checked each of the five themes at 320, 360, 390, 430, 768, 1024, 1440 and 1920 px. The 40 sampled layouts had no horizontal page overflow, measured clipping, panel overlaps or undersized controls. The lowest sampled text contrast was 5.18:1. The first load returned the expected 401 when no bakery session existed. A separate pass captured 13 workflow views at 390 and 1440 px in `.cache/premium/final`. The matching baseline is `.cache/premium/before`, and `.cache/premium/themes` holds two captures per theme. All captures use fictional sample records. Physical touch, microphone and assistive-technology trials remain in [manual verification](MANUAL_VERIFICATION.md).

## Frontend refinement baseline

The existing launcher served the app at 127.0.0.1:5173. Health and proxied readiness returned HTTP 200. Chromium captured 13 views at 390 and 1440 px with a fresh sample database and providers disabled. The local captures are in `.cache/premium/before`. The final timing probe matched both the order time and the kitchen slip. The screen captures had already completed.

The initial layout gives equal weight to financial totals, exceptions and form labels. Weekly values require opening a table. Stock and the technical report sit below the order history. On narrow screens the top navigation and long form push the approval action down. The planned interface uses a compact dashboard, direct navigation, a labelled chart with exact values, a distinct review surface and a dedicated recording state. Preserve the existing order, claim and approval rules.

The workspace uses a warm canvas, paper panels and forest-green controls. On smaller screens Today precedes intake, and the sticky workspace navigation reaches intake, order search and stock. At desktop widths the daily work and intake sit side by side. Customer text, proposed edits, warning messages and approved orders have distinct presentation. The Reliability Lab remains below the owner workspace.

## Evidence

|Check|Evidence|
|---|---|
|Viewport layouts|Playwright visited 360, 390, 430, 768, 1024 and 1440 px, opened the exception queue and voice controls, and measured no page-level horizontal overflow. Captures are local under `.cache/ui-audit`.|
|Keyboard and text scaling|320 and 1440 px tests used 125% text scaling and keyboard activation through review, source evidence, approval and exception navigation. Focus is visible and moves to the selected view.|
|Touch targets|Each primary navigation link measured at least 44 px tall at all six widths. Buttons and interactive summaries use 48 px and 44 px minimum heights respectively.|
|Contrast|Computed ratios were 11.85:1 for body ink, 9.71:1 for primary button text, 6.12:1 for muted text against the canvas, 7.87:1 for warning text, 3.77:1 for field boundaries and 4.49:1 for the focus ring against the canvas.|
|States and recovery|Browser tests exercised offline startup, manual voice alternatives, upload and permission errors, empty order filters, review, mock-receipt download and successful refresh.|
|Reduced motion|Browser emulation verified that the primary button loses its transition when reduced motion is enabled. The source highlight uses the same media preference.|

The visual review found an awkward single wrapped nav icon at 360 px and closely spaced controls in the expanded voice panel. The narrow navigation now uses consistent stacked icon and label pairs. The voice panel uses separate spacing and a quieter native-listening action. Tablet viewport space now accommodates the two-column workbench.

Use `$env:VYAPARFLOW_UI_CAPTURE='1'; npm.cmd run browser` to regenerate the viewport evidence. Browser role and label checks cover keyboard operation and accessible names. Physical-phone, on-screen keyboard and assistive-technology trials remain manual. [Manual verification](MANUAL_VERIFICATION.md)

## Independent Chromium inspection

At 360, 390, 430, 768, 1024 and 1440 CSS px with 900 px height, the local probe captured onboarding, Today with exceptions, reconciliation and weekly totals, voice, expanded order and slip, payments, inventory, Reliability Lab, review, approval and follow-up. The probe used fictional SQLite records and disabled providers. Each pass produced 66 images. The final measurements found no page overflow, control heights below 44 px among visible buttons, inputs, selects and summaries, or measured horizontal element overflow over 3 px in the inspected containers. These are sampled states.

|Finding|Change and evidence|
|---|---|
|An aligned quote scrolled under the sticky navigation at 390 px|Scroll margins and a shaded quote keep the total and action together. Compare `.cache/independent-ui/before/approval-390.png` with `.cache/independent-ui/after/approval-390.png`.|
|Fully paid pickups still appeared as due in the weekly view|Separate date, pickup value and received columns. Compare the corresponding `day-390.png` images. The browser test kept the panel open while a ₹100 claim became verified. The receipt column updated from ₹0 to ₹100 and pickup value stayed ₹600.|
|The manual editor offered a fifth line which the API would refuse|The add control stops at four. orders.spec.ts covers the boundary.|
|The kitchen slip showed a raw date-time separator and the file picker had little separation|The slip now shows IST and the upload button has extra spacing. Inspect `order-768.png` and `voice-360.png`.|

The [browser suite](../tests/browser/release.spec.ts) covers focus, reduced motion and responsive behavior. The local inspection harness is `.cache/run-ui.mjs` with `.cache/ui-check.mjs`. Run `node .cache/run-ui.mjs after` from this workspace to refresh the local captures. Its exact text selector distinguishes the order time from the matching kitchen slip. Technical results stay inside the footer disclosure.
