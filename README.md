# rnetonetmono

A variable coding font, Microsoft's **Cascadia Mono** rebranded and shifted lighter. No ligatures:
`->`, `!=`, `===` stay plain characters.

```
sources/          upstream Cascadia Mono (newest release; see sources/SOURCES.md)
rnetonetmono/     rnetonetmono-Roman.ttf   rnetonetmono-Italic.ttf
```

Each file is variable on `wght` 400–700 with exactly two named instances:

| rnetonetmono | is upstream Cascadia Mono's |
|---|---|
| **Regular (400)** | **wght 333**, between Light (300) and SemiLight (350): about 17% more ink than Light |
| **Bold (700)** | **wght 380**, between SemiLight (350) and Regular (400) |

Cascadia's hinting program is the same at every weight; only its control values (`cvt `/`cvar`)
vary, set by hand at three masters (ExtraLight 200, Regular 400, Bold 700) and interpolated in
between in step with the outlines, so both weights run the full hinting. Bold carries 1.20× the
ink of Regular: a quiet bold on a light text weight. Everything between 400 and 700 stays
available to anything that can set a variation axis.

**Install:** the two `.ttf` files in `rnetonetmono/` are the deliverable, also published as a zip on
the [releases](../../releases) page. In VS Code: `"editor.fontFamily": "rnetonetmono"`.

## Building

```sh
uv run pipeline/update_sources.py   # newest Cascadia release -> sources/ (no-op if current)
uv run pipeline/build.py            # cut + rebrand -> rnetonetmono/
uv run pipeline/validate.py         # ~170 checks; non-zero exit on any failure
```

Nothing is redrawn and nothing is re-hinted: outlines, TrueType hinting and layout come from
upstream untouched. The build cuts the weight axis to upstream's 333..380, relabels it 400–700 and rebrands
the metadata. It is
byte-reproducible. See [`pipeline/README.md`](pipeline/README.md).

GitHub Actions: `release` rebuilds on every push to `main` that touches the sources, the pipeline or
the fonts, checks that the committed fonts are exactly what the build produces, validates, and
publishes a dated release (`vYYYY.MM.DD`). `update-sources` checks for a new Cascadia release every
Monday and opens a pull request when there is one.

Earlier builds live on branches: [`legado/rnetonet-340-385`](../../tree/legado/rnetonet-340-385)
(Regular = Cascadia 340, Bold = 385, release `v2026.12.03.6`), [`legado/rnetonet-325-375`](../../tree/legado/rnetonet-325-375)
(Regular = Cascadia 325, Bold = 375, release `v2026.12.03.5`), [`legado/rnetonet-300-350`](../../tree/legado/rnetonet-300-350)
(Regular = Cascadia Light, Bold = Cascadia SemiLight, release `v2026.12.03.4`),
[`legado/rnetonetcode-e-mono`](../../tree/legado/rnetonetcode-e-mono)
(rnetonetcode + rnetonetmono, release `v2026.12.03.3`), [`legado/rnetonet-300-400`](../../tree/legado/rnetonet-300-400)
(Regular = Cascadia Light, Bold = Cascadia Regular, release `v2026.12.03.2`),
[`legado/rnetonet-400-700`](../../tree/legado/rnetonet-400-700)
(Regular = Cascadia Regular, Bold = Cascadia Bold, release `v2026.12.03`) and
[`legado/rnetonet-325`](../../tree/legado/rnetonet-325) (single `rnetonet` family, Cascadia 325/350).

Cascadia is © Microsoft Corporation under the SIL OFL 1.1, with Reserved Font Name "Cascadia Code";
the family is renamed accordingly. The licence travels with the fonts (nameIDs 0, 13, 14, and
`LICENSE.txt` in the zip), along with the original author and vendor credits.
