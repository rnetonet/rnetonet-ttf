# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.67.0", "ttfautohint-py==0.6.1"]
# ///
"""Build `rnetonetmono`: JetBrains Mono's static fonts, renamed and re-hinted.

    sources/JetBrainsMono-Light.ttf        -> rnetonetmono/rnetonetmono-Regular.ttf
    sources/JetBrainsMono-LightItalic.ttf  -> rnetonetmono/rnetonetmono-Italic.ttf
    sources/JetBrainsMono-Regular.ttf      -> rnetonetmono/rnetonetmono-Bold.ttf
    sources/JetBrainsMono-Italic.ttf       -> rnetonetmono/rnetonetmono-BoldItalic.ttf

Outlines, ligatures, metrics, copyright, trademark and licence are byte for byte JetBrains'.
What changes:

- the hinting: JetBrains hints with ttfautohint's defaults; this build strips that and runs the
  same ttfautohint again with two options (`HINTING`), sharper on Windows without moving
  anything horizontally:
  - `x_height_snapping_exceptions="6-"`: the x-height goes to the nearest pixel instead of being
    rounded up, so lowercase and capital heights stay within half a pixel of the design (the
    default pushes them up to ~1 px off, e.g. capitals 0.6 px short at 20 px);
  - strong stem width mode for grayscale, GDI ClearType and DirectWrite ClearType: horizontal
    strokes snap to whole pixels (by default only GDI does). Crisper bars in VS Code and
    DataGrip.
  ttfautohint only hints the y axis, so advance widths and horizontal positions never change;
  only the glyph programs and `prep` differ from upstream;
- the names that identify the font (nameIDs 1, 2, 3, 4, 6); the typographic family names
  (16, 17) are removed, since the four files already make a complete Regular/Italic/Bold/Bold
  Italic family;
- the three fields operating systems use to tell those four styles apart, because the files
  come from other weights: the weight class (`OS/2.usWeightClass`: 400 for Regular, 700 for
  Bold, instead of Light's and Regular's own) and the Regular/Bold/Italic style bits
  (`OS/2.fsSelection`, `head.macStyle`). Without them Windows would see two "Regular" fonts.

`validate.py` checks that nothing else differs. The build is byte-reproducible: ttfautohint is
pinned and upstream's `head` timestamps are kept.

Usage:
    uv run pipeline/build.py
"""

from __future__ import annotations

import io
import os
import sys

import ttfautohint
from fontTools.ttLib import TTFont
from ttfautohint.options import StemWidthMode

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO, "sources")
FAMILY = "rnetonetmono"
OUT_DIR = os.path.join(REPO, FAMILY)

# style: (source file, weight class, bold, italic)
STYLES = {
    "Regular": ("JetBrainsMono-Light.ttf", 400, False, False),
    "Italic": ("JetBrainsMono-LightItalic.ttf", 400, False, True),
    "Bold": ("JetBrainsMono-Regular.ttf", 700, True, False),
    "Bold Italic": ("JetBrainsMono-Italic.ttf", 700, True, True),
}
FS_ITALIC, FS_BOLD, FS_REGULAR = 1 << 0, 1 << 5, 1 << 6
REMOVED = (16, 17, 21, 22, 25)
HINTING = {
    "no_info": True,  # don't append the option list to the version string (nameID 5)
    "x_height_snapping_exceptions": "6-",
    "gray_stem_width_mode": StemWidthMode.STRONG,
    "gdi_cleartype_stem_width_mode": StemWidthMode.STRONG,
    "dw_cleartype_stem_width_mode": StemWidthMode.STRONG,
}


def rehint(path: str) -> bytes:
    bare = ttfautohint.ttfautohint(in_file=path, dehint=True)
    return ttfautohint.ttfautohint(in_buffer=bare, **HINTING)


def ps_name(style: str) -> str:
    return f"{FAMILY}-{style.replace(' ', '')}"


def rebrand(font: TTFont, style: str, weight: int, bold: bool, italic: bool) -> None:
    name = font["name"]
    unique = name.getDebugName(3) or ""
    prefix = unique.rsplit(";", 1)[0] if ";" in unique else ""  # "2.305;JB"
    new = {
        1: FAMILY,
        2: style,
        3: f"{prefix};{ps_name(style)}" if prefix else ps_name(style),
        4: f"{FAMILY} {style}",
        6: ps_name(style),
    }
    for nid in REMOVED:
        name.removeNames(nameID=nid)
    for record in name.names:
        if record.nameID in new:
            record.string = new[record.nameID]

    os2 = font["OS/2"]
    os2.usWeightClass = weight
    fs = os2.fsSelection & ~(FS_ITALIC | FS_BOLD | FS_REGULAR)
    fs |= (
        (FS_BOLD if bold else 0)
        | (FS_ITALIC if italic else 0)
        | (0 if bold or italic else FS_REGULAR)
    )
    os2.fsSelection = fs
    font["head"].macStyle = (1 if bold else 0) | (2 if italic else 0)


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    for style, (source, weight, bold, italic) in STYLES.items():
        src = os.path.join(SRC_DIR, source)
        if not os.path.exists(src):
            sys.exit(f"missing {src}; run `uv run pipeline/update_sources.py`")
        font = TTFont(io.BytesIO(rehint(src)), recalcTimestamp=False)
        upstream = TTFont(src)[
            "head"
        ]  # ttfautohint stamps the current time; keep upstream's
        font["head"].created, font["head"].modified = (
            upstream.created,
            upstream.modified,
        )
        rebrand(font, style, weight, bold, italic)
        dest = os.path.join(OUT_DIR, f"{ps_name(style)}.ttf")
        font.save(dest)
        print(
            f"{source:<30} -> {FAMILY}/{os.path.basename(dest)}  ({FAMILY} {style}, weight {weight})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
