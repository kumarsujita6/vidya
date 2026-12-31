# Bundled font licences

VIDYA bundles the following variable TrueType fonts offline in `app/src/main/res/font/` so typography never requires network access. All three are licensed under the SIL Open Font License, Version 1.1 (OFL-1.1).

| Resource | Family | Role | Axes | Licence file |
|---|---|---|---|---|
| `plus_jakarta_sans.ttf` | Plus Jakarta Sans | Latin UI and English reading | `wght` 200–800 | `app/src/main/assets/licenses/OFL_PlusJakartaSans.txt` |
| `noto_sans_oriya.ttf` | Noto Sans Oriya | Odia body, UI and tables | `wdth` 62.5–100, `wght` 100–900 | `app/src/main/assets/licenses/OFL_NotoSansOriya.txt` |
| `noto_serif_oriya.ttf` | Noto Serif Oriya | Odia chapter and section headings | `wght` 400–700 | `app/src/main/assets/licenses/OFL_NotoSerifOriya.txt` |

Source repository: Google Fonts (`https://github.com/google/fonts`).

- **Plus Jakarta Sans** — Copyright 2020 The Plus Jakarta Sans Project Authors (Tokotype).
- **Noto Sans Oriya** — Copyright 2022 The Noto Project Authors (Google).
- **Noto Serif Oriya** — Copyright 2022 The Noto Project Authors (Google).

English serif headings use the platform offline serif fallback (`FontFamily.Serif`).
Device verification of Odia conjunct shaping and combining marks on API 26–36 remains required before claiming complete visual sign-off.
