# VIDYA Studio proposal

Studio will run separately from Android. No generator or AI credentials ship in the APK.

1. Python acquisition accepts authorized sources only. Record edition, license, digest and provenance in a private workspace.
2. Import PDF pages. Analyze layout and reading order. Apply OCR where needed and flag uncertain text, figures and tables for manual correction.
3. Inventory every source item with stable IDs and page coordinates. Reconcile the inventory with the original edition.
4. Draft detailed teaching blocks with optional external AI under human control. Link drafts to source items. Use a reviewed glossary for conceptual translation and flag stale copies on source changes.
5. Independently check academic accuracy and language. Validate schema, coverage in both directions, numerical consistency and rights. Resolve all gaps before teacher approval.
6. Freeze approved revisions into versioned packages with manifests, edition mappings, checksums, licenses, assets and migration mappings. Publish only by explicit owner decision. Android must verify packages and retain the last known working revision on import failure.

The current validator checks the demonstration structure only. See ../schemas/chapter-v1.json and ../docs/CONTENT_STANDARD.md.
