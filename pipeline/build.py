# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.67.0"]
# ///
"""Build `rnetonetmono`: JetBrains Mono's static fonts, renamed.

    sources/JetBrainsMono-Light.ttf        -> rnetonetmono/rnetonetmono-Regular.ttf
    sources/JetBrainsMono-LightItalic.ttf  -> rnetonetmono/rnetonetmono-Italic.ttf
    sources/JetBrainsMono-Regular.ttf      -> rnetonetmono/rnetonetmono-Bold.ttf
    sources/JetBrainsMono-Italic.ttf       -> rnetonetmono/rnetonetmono-BoldItalic.ttf

A rebranding and nothing else. Outlines, hinting (JetBrains' ttfautohint), ligatures, metrics,
copyright, trademark and licence are byte for byte JetBrains'. What changes:

- the names that identify the font (nameIDs 1, 2, 3, 4, 6); the typographic family names
  (16, 17) are removed, since the four files already make a complete Regular/Italic/Bold/Bold
  Italic family;
- the three fields operating systems use to tell those four styles apart, because the files
  come from other weights: the weight class (`OS/2.usWeightClass`: 400 for Regular, 700 for
  Bold, instead of Light's and Regular's own) and the Regular/Bold/Italic style bits
  (`OS/2.fsSelection`, `head.macStyle`). Without them Windows would see two "Regular" fonts.

`validate.py` checks that nothing else differs. The build is byte-reproducible: upstream's
`head` timestamps are kept.

Usage:
    uv run pipeline/build.py
"""

from __future__ import annotations

import os
import sys

from fontTools.ttLib import TTFont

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
    fs |= (FS_BOLD if bold else 0) | (FS_ITALIC if italic else 0) | (0 if bold or italic else FS_REGULAR)
    os2.fsSelection = fs
    font["head"].macStyle = (1 if bold else 0) | (2 if italic else 0)


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    for style, (source, weight, bold, italic) in STYLES.items():
        src = os.path.join(SRC_DIR, source)
        if not os.path.exists(src):
            sys.exit(f"missing {src}; run `uv run pipeline/update_sources.py`")
        font = TTFont(src, recalcTimestamp=False)  # upstream dates: reproducible build
        rebrand(font, style, weight, bold, italic)
        dest = os.path.join(OUT_DIR, f"{ps_name(style)}.ttf")
        font.save(dest)
        print(f"{source:<30} -> {FAMILY}/{os.path.basename(dest)}  ({FAMILY} {style}, weight {weight})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
