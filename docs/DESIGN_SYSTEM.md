# VyaparFlow design system

The interface uses a compact bakery workbench. The home view pairs today’s figures and exception actions with the weekly chart. The intake form remains reachable from the top action and navigation. Each review retains the customer message, source details, editable lines, stock and pickup checks and the final price. Confirmations and receipt verification still require owner action.

## Foundations

|Decision|Implementation|
|---|---|
|Typography|DM Sans Variable with local system fallbacks, including Devanagari. Headings use the selected theme’s font. Numeric values use tabular figures for comparisons.|
|Spacing|Fluid gaps of 14–22 px and padding of 16–26 px. A compact form grid places the product and quantity together on wide screens.|
|Surfaces|Canvas, raised panels and inset controls use distinct tokens. Radius and shadow vary by theme. The intake and ledger stay in the same document to preserve unsaved input.|
|Actions|Filled primary buttons, quiet secondary actions, red rejection text and a separate warning treatment for blocked decisions. Existing Lucide icons accompany labels.|
|Navigation|Five primary destinations sit above the mobile safe area. A desktop rail adds a direct Reliability Lab link. Native anchors and focus targets preserve keyboard navigation.|
|Feedback|Status text and a temporary save confirmation accompany requests. Errors retain recovery actions. A native modal handles theme selection.|
|Motion|Short CSS transitions and disclosure entrances. Fine-pointer tilt writes two CSS properties on the card. Reduced motion turns off transforms, transitions and chart entrances.|
|Assets|The onboarding photograph was generated for this project and encoded as a 900 × 1125 WebP. The single new dependency is the local DM Sans variable font through Fontsource.|

See [theme tokens](../src/themes.css), [layout](../src/style.css), [dashboard](../src/dashboard.css) and [visualization details](UI_UX_AUDIT.md#dashboard-charts-and-themes).
