# Reading interface
Use feature/Design.kt as the token source. Indigo marks actions, dark teal marks secondary labels, white surfaces sit on slate and dark mode uses navy. Use Material on-colours for tinted panels. A geometric split book forms the V in the launcher and splash.

Use serif headings, system body text and Android offline script fallback. Avoid fixed line heights for educational copy. Keep Odia combining marks together. Reading starts at 18 sp with 14–30 sp controls and 1.6× leading. Limit content to 720 dp. Use 22 dp gutters, 16 dp spacing, 20 dp corners, flat surfaces, 24 dp icons and 200 ms fades. Keep action targets at least 48 dp.

Check small phones, landscape, tablets, display and font scaling, screen readers and dark mode. Inspect ଓଡ଼ିଆ, ମିଶ୍ରଣ and ସ୍ଫଟିକ on API 26 and 36 devices. Check glyph joining, marks above and below lines and paired table scrolling. Record device evidence before declaring coverage.

## Studio classroom interface

Studio layers `app/static/classroom.css` over the existing Studio stylesheet. Use semantic CSS variables for background, paper, ink, secondary text, border, success, warning and danger. Indigo #4F46E5 denotes the main action, #4338CA hover and teal #0F766E secondary emphasis on light surfaces. The dark canvas uses #0B1120 and #111827. Use labelled state text alongside colour.

Use 4, 8, 12, 16, 20, 24, 32, 40 and 48 px spacing. Control and panel corners use 10 and 16 px. Limit desktop work to 1480 px and teaching copy to 64, 72 or 84 ch. Use Segoe UI for controls, Georgia for sustained reading, Nirmala UI and Noto Sans Oriya fallbacks for Odia. Allow tall conjuncts and wrapping. Counts use tabular figures. Equations keep original text.

Use labelled controls, actual progress values, indeterminate activity for unknown fractions, native details and dialogs, a skip link and the visible 3 px focus outline. Default transitions are 160 ms with reduced motion support. Preserve focus while polling. Keep the mobile drawer dismissible and stack comparison panes on narrow screens. Use the in-project SVG paths and generated book spines. See the [responsive checks](V050_ACCESSIBILITY_REVIEW.md) and [asset inventory](../studio/README.md).
