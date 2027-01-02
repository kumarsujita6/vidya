# Studio 0.5.0 accessibility and responsive review

Isolated headless Microsoft Edge, temporary user data and synthetic material. The test used the localhost app, generated PDFs and a fake sender. Screenshots remain in the ignored Studio verification directory.

## Evidence

- The Factory script exercised 23 destinations in light and dark themes at 1440×950, 1366×768, 1280×720, 1024×768, 768×1024, 390×844 and 360×800. It also used 1152×760, 960×633 and 720×475 for reflow. All 460 width checks passed. This checks page overflow, not every clipped descendant.
- Separate fresh Edge profiles used default zoom levels of 125%, 150% and 200% for Dashboard, Library, New job, AI Workspace and Settings. Observed device pixel ratios 1.25, 1.5 and 2 and inner widths 1131, 943 and 707. All fifteen checks had zero page overflow. The main matrix included 100%.
- Browser clicks covered book selection and clearing, editing a saved draft, preset limits, consent, pause, resume, retry, scheduled cancellation, library and comparison, bilingual order, backup creation and checksum verification. Drawer focus moved to Close menu. Job-name focus had a visible outline. The reader script also exercised search, optional resources, size, focus, theme and local continuation.
- Inspected the narrow navigation, dashboard, wizard, backups, mobile reader and side-by-side teaching copy. Caught missing class/book metadata and stale draft navigation while testing. The source pane stacks at narrow widths. Scrollable tables remain appropriate for wide academic content.
- Mixed-script fixture included ବିଜ୍ଞାନ, ଜ୍ଞାନ, ଶିକ୍ଷା, ପୃଥିବୀ, ପର୍ଯ୍ୟବେକ୍ଷଣ, କ୍ଷେତ୍ରଫଳ, ପରିବେଶ and ପରୀକ୍ଷଣ alongside 25 °C and 5 m². Visible Odia glyphs and text matching confirm rendering on this host only. Linguistic quality and all conjuncts need an Odia teacher.

## Remaining human checks

Use keyboard alone through all dialogs, native select menus, full screen and zoom. Check Windows high contrast, NVDA, Narrator and touch behaviour on a tablet. Confirm readable mixed-script tables, selection, meaningful image descriptions and very long filenames in actual lessons. Check reduced-motion and OS text scaling in person. Automated checks and screenshots do not establish WCAG 2.2 AA conformance.
