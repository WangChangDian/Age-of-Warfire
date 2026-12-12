# Warfire UI Font

- File: `WarfireUI-Regular.ttf`
- Upstream family: Noto Sans SC
- Copyright: 2014-2021 Adobe, with Reserved Font Name "Source"
- License: SIL Open Font License 1.1 (`OFL.txt`)
- Upstream: https://fonts.google.com/noto/specimen/Noto+Sans+SC
- Source repository: https://github.com/google/fonts/tree/main/ofl/notosanssc

`WarfireUI-Regular.ttf` is a generated Google Fonts subset for the current P1 UI.
`UI_FONT_CHARS.txt` records the exact requested glyph set. When visible Chinese
UI text changes, regenerate the subset and keep the OFL notice with the font.

Regenerate from the repository root:

```bash
.venv/bin/python tools/build_ui_font_subset.py
```

The bundled subset avoids relying on iOS system-font availability and keeps the
mobile package small while providing deterministic Chinese glyphs.
