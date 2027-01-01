# Theme system

Use the palette control in the header. Each choice previews its colors and marks the active theme. Select a palette to apply it immediately. Escape or Close returns focus to the opener. The choice is stored as `vf-theme` in localStorage and restored during module initialization before the React workspace mounts. A missing or unknown value selects Emerald Studio. Theme changes update the document root and preserve the current form, selected conversation and review.

|Theme|Character|Primary and chart colors|
|---|---|---|
|Emerald Studio|White panels on a pale green canvas with DM Sans and 18 px corners.|Deep emerald, jade and violet|
|Midnight Pro|Layered navy surfaces, cool borders, Segoe UI headings and dark native controls.|Sky blue and lilac|
|Baker’s Atelier|Cream surfaces, rounded corners and Georgia headings.|Terracotta, muted peach and plum|
|Lavender Flow|Violet panels with a soft background wash and Trebuchet headings.|Violet and rose|
|Arctic Blue|Crisp borders, smaller corners and Segoe UI typography.|Blue and teal|

The [token file](../src/themes.css) defines foreground, contrast, focus, input, chart, warning, success and danger colors. The theme switcher uses a native modal and labelled controls. The [browser tests](../tests/browser/themes.spec.ts) cover switching, reload, unsaved fields, approval and navigation. The [UI audit](UI_UX_AUDIT.md) records measured results.
