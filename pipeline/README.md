# Build pipeline

Three scripts, each runnable with `uv run` (dependencies are declared inline, PEP 723).

| Script | Does |
|---|---|
| `update_sources.py` | Finds the newest `vYYMM.DD` tag of microsoft/cascadia-code (`git ls-remote`, no token), downloads that release's zip and copies `ttf/CascadiaCode.ttf`, `ttf/CascadiaCodeItalic.ttf`, `ttf/CascadiaMono.ttf`, `ttf/CascadiaMonoItalic.ttf` and the `LICENSE` into `sources/` byte for byte, recording version and SHA-256 in `sources/SOURCES.md`. |
| `build.py` | Cuts the weight axis and rebrands: four sources in, four fonts out. |
| `validate.py` | Proves the build did only that. |

## What `build.py` does

| Source | Output | wght |
|---|---|---|
| `CascadiaCode.ttf` | `rnetonetcode/rnetonetcode-Roman.ttf` | 400–400–700 |
| `CascadiaCodeItalic.ttf` | `rnetonetcode/rnetonetcode-Italic.ttf` | 400–400–700 |
| `CascadiaMono.ttf` | `rnetonetmono/rnetonetmono-Roman.ttf` | 400–400–700 |
| `CascadiaMonoItalic.ttf` | `rnetonetmono/rnetonetmono-Italic.ttf` | 400–400–700 |

**1. The cut.** Upstream's `wght` runs 200–400–700. Its hinting program is the same at every
weight; the control values (`cvt `/`cvar`) are set at three masters, ExtraLight 200, Regular 400
(the default) and Bold 700, and interpolated in between. The build keeps upstream's **Light (300)**
as our Regular and upstream's **Regular (400)** as our Bold:
`instantiateVariableFont(font, {"wght": (300, 300, 400)}, optimize=False)` restricts the axis and
moves the default onto Light, so `glyf` and `cvt ` hold the Light outlines and control values,
and `gvar`/`cvar`/`HVAR`/`GDEF` the deltas that reach upstream's Regular master. Light is an
interpolation, so rebasing onto it rounds to the nearest font unit. `optimize=False` keeps every
delta (no IUP re-optimisation).

**Relabel.** `fvar` 300/300/400 becomes 400/400/700. Variation data lives in normalised space,
which both triples project identically (ends to 0.0 and 1.0, midpoints 350 and 550 to 0.5), so no
outline moves: `wght=400` renders upstream's 300, `wght=700` upstream's 400. Bold carries 1.50×
the ink of Regular (roman; 1.49× italic), and Regular a third less ink than upstream's Regular.

**2. The rebrand.** Family, subfamily, unique ID, full name, PostScript name and the variations
PostScript prefix (nameID 25) are rewritten; `fvar` gets two named instances (Regular/Bold, Italic/
Bold Italic), the default one reusing nameIDs 2 and 6; `STAT` gets a two-value `wght` axis (Regular
elided and linked to Bold) and an `ital` axis; `OS/2` and `head` get the Regular weight class and
style bits (Bold lives on the axis). The trademark line (nameID 7) is dropped; copyright, licence,
author and vendor names are kept verbatim. Name records are Windows-only.

**Reproducibility.** `recalcTimestamp=False` keeps upstream's `head` dates, and the GSUB/GPOS packer
is pinned to fontTools' own (HarfBuzz's repacker, used when `uharfbuzz` happens to be installed,
writes different bytes for the same content). Two builds give identical files on any machine; the
`release` workflow checks the committed fonts against a fresh build.

**What necessarily changes.** `glyf`/`cvt ` are rebased onto Light; `gvar`, `cvar`, `HVAR`, `GDEF`
and `GPOS` variation data keep only the Light..Regular span; `hmtx`/`hhea` bearings follow the
Light outlines. Upstream's `rvrn` (required variation alternates) moves the lookup
that its condition set applies at the default into the default feature table; the lookups *in
effect* at Regular and at Bold are unchanged, which the validator checks.

## What `validate.py` checks

About 330 checks in five stages; non-zero exit on any failure.

1. **OTS** — every output sanitizes.
2. **Build scope** — no table added; only `DSIG` dropped; `fpgm`, `prep`, `gasp`, `cmap`, `post`
   and every glyph instruction stream byte-identical to the source; the 161 hinting control values
   at 400 and 700 equal upstream's at 300 and 400 (measured: identical); outlines at 400/550/700
   against upstream's 300/350/400 within one unit (62 279 points roman, 49 492 italic; measured
   worst: 0 at both ends, 1 in the middle); every GPOS value equal on fully instanced tables; GSUB/GPOS lookups in effect at Regular
   and at Bold unchanged (source evaluated at its own design coordinates for 300 and 400).
3. **Shaping** — a corpus (operators, prose, accents, combining marks, RTL, box drawing, plus a
   `base + mark` probe per combining mark) shaped with HarfBuzz through source and output at both
   ends: same glyphs, same positions. Ligature policy: `rnetonetcode` ligates `-> => != === <=> >= <-`
   at both weights; `rnetonetmono` leaves `-> => != === <=> |> :: ?. >= <-` as plain characters.
4. **Structure** — names, `fvar`, `STAT`, weight class, style bits, no branding in identity names,
   integer-PPEM flag, inherited timestamps, monospace at both weights, vertical metrics unchanged
   and identical across all four files.
5. **fontbakery `check-universal`**, per family — no FAIL beyond those inherited from upstream:
   `arabic_high_hamza`, `case_mapping`, `family/win_ascent_and_descent`, `nested_components`,
   `smart_dropout` (Cascadia is VTT-hinted; its `prep` doesn't carry ttfautohint's smart-dropout
   sequence). Totals per family: PASS=172 FAIL=9.

## Licensing

Cascadia ships under the SIL OFL 1.1 with Reserved Font Name "Cascadia Code". The families are
renamed, so the reserved name is not used (clause 3); copyright (nameID 0), licence (13), licence URL
(14) and acknowledgements (8, 9, 11, 12) are preserved (clause 4); the licence text travels with the
release zips and is unaltered (clause 5).
