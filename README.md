# rnetonet-ttf

Two variable coding-font families, rebranded from Microsoft's **Cascadia**, Regular to Bold:

| Family | From | Ligatures |
|---|---|---|
| **rnetonetcode** | Cascadia Code | yes: `->`, `!=`, `===`… join up |
| **rnetonetmono** | Cascadia Mono | no: every character stays itself |

```
sources/          upstream Cascadia (newest release; see sources/SOURCES.md)
rnetonetcode/     rnetonetcode-Roman.ttf   rnetonetcode-Italic.ttf
rnetonetmono/     rnetonetmono-Roman.ttf   rnetonetmono-Italic.ttf
```

Each file is variable on `wght` 400–700 with exactly two named instances, **Regular (400)** and
**Bold (700)**: upstream's own Regular and Bold masters, the two weights whose TrueType hinting has
control values of its own (Cascadia's hinting is tuned at ExtraLight, Regular and Bold; every weight
in between reads interpolated values). Everything between 400 and 700 stays available to anything
that can set a variation axis.

**Install:** the `.ttf` files in `rnetonetcode/` and `rnetonetmono/` are the deliverable, also
published as one zip per family on the [releases](../../releases) page. In VS Code:
`"editor.fontFamily": "rnetonetcode"` (with `"editor.fontLigatures": true`) or `"rnetonetmono"`.

## Building

```sh
uv run pipeline/update_sources.py   # newest Cascadia release -> sources/ (no-op if current)
uv run pipeline/build.py            # cut + rebrand -> rnetonetcode/, rnetonetmono/
uv run pipeline/validate.py         # ~330 checks; non-zero exit on any failure
```

Nothing is redrawn and nothing is re-hinted: outlines, TrueType hinting and layout come from
upstream untouched. The build cuts the weight axis to 400–700 and rebrands the metadata. It is
byte-reproducible. See [`pipeline/README.md`](pipeline/README.md).

GitHub Actions: `release` rebuilds on every push to `main` that touches the sources, the pipeline or
the fonts, checks that the committed fonts are exactly what the build produces, validates, and
publishes a dated release (`vYYYY.MM.DD`). `update-sources` checks for a new Cascadia release every
Monday and opens a pull request when there is one.

The previous single `rnetonet` family (Regular at Cascadia wght 325, Bold at 350) lives on the
[`legado/rnetonet-325`](../../tree/legado/rnetonet-325) branch.

Cascadia is © Microsoft Corporation under the SIL OFL 1.1, with Reserved Font Name "Cascadia Code";
the families are renamed accordingly. The licence travels with the fonts (nameIDs 0, 13, 14, and
`LICENSE.txt` in each zip), along with the original author and vendor credits.
