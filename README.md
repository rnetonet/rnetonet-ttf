# rnetonetmono

**rnetonetmono** is [JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) renamed and
re-hinted for Windows, with a lighter pairing of its static fonts:

| rnetonetmono | JetBrains Mono file |
|---|---|
| **Regular** | `JetBrainsMono-Light.ttf` |
| **Italic** | `JetBrainsMono-LightItalic.ttf` |
| **Bold** | `JetBrainsMono-Regular.ttf` |
| **Bold Italic** | `JetBrainsMono-Italic.ttf` |

```
sources/          upstream JetBrains Mono files (see sources/SOURCES.md)
rnetonetmono/     rnetonetmono-Regular.ttf  -Italic.ttf  -Bold.ttf  -BoldItalic.ttf
```

**Install:** the four `.ttf` files in `rnetonetmono/` are the deliverable, also published as a zip
on the [releases](../../releases) page. In VS Code: `"editor.fontFamily": "rnetonetmono"` (ligatures:
`"editor.fontLigatures": true`).

## What changes

Outlines, ligatures, metrics, copyright, trademark and licence are JetBrains', byte for byte. Only
these change:

- the hinting. JetBrains uses ttfautohint's defaults; the build strips that and runs the same
  ttfautohint with two options, for sharper text on Windows (VS Code, Notepad, DataGrip):
  - `--x-height-snapping-exceptions="6-"`: the x-height goes to the nearest pixel instead of being
    rounded up, so lowercase and capitals stay within half a pixel of the design at every size
    (the default is up to ~1 px off; at 20 px it draws capitals 0.6 px short);
  - `--stem-width-mode=sss` (strong for grayscale, GDI and DirectWrite): horizontal strokes snap to
    whole pixels; by default only GDI does this. Crisper bars, a little more "pixel" in look.

  ttfautohint only hints the vertical axis, so character widths, spacing and the horizontal shape
  of every glyph are untouched; only the glyph programs and `prep` differ from upstream;
- the names that identify the font (family, style, full name, PostScript name, unique ID); the
  typographic family names are removed, since the four files form a complete family;
- the weight class (400 Regular, 700 Bold) and the Regular/Bold/Italic style bits, because the files
  come from other weights and Windows would otherwise see two "Regular" fonts.

`pipeline/validate.py` fails if anything else differs, glyph outlines included.

## Building

```sh
uv run pipeline/update_sources.py   # JetBrains Mono master -> sources/
uv run pipeline/build.py            # re-hint + rename -> rnetonetmono/
uv run pipeline/validate.py         # non-zero exit if anything beyond hinting/names/style bits changed
```

The build is byte-reproducible (ttfautohint pinned via `ttfautohint-py==0.6.1`). GitHub Actions:
`release` rebuilds on every push to `main` that
touches the sources, the pipeline or the fonts, checks the committed fonts against a fresh build,
validates and publishes a dated release (`vYYYY.MM.DD`); `update-sources` checks JetBrains Mono every
Monday and opens a pull request when its fonts change.

## Earlier builds

The pure rebrand with JetBrains' own hinting (release `v2026.12.04`) is on
[`legado/jetbrains-rebrand`](../../tree/legado/jetbrains-rebrand).
The Cascadia Mono-based rnetonetmono (variable, Regular = Cascadia wght 333, Bold = 380) and its
earlier cuts live on branches: [`legado/cascadia-333-380`](../../tree/legado/cascadia-333-380)
(release `v2026.12.03.7`), `legado/rnetonet-340-385`, `legado/rnetonet-325-375`,
`legado/rnetonet-300-350`, `legado/rnetonet-300-400`, `legado/rnetonetcode-e-mono`,
`legado/rnetonet-400-700` and `legado/rnetonet-325`.

## Licence

SIL Open Font License 1.1, as JetBrains Mono, which reserves no font name. `sources/OFL.txt`
travels with the fonts in every release zip.
