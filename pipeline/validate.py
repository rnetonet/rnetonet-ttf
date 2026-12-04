# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.67.0", "ttfautohint-py==0.6.1"]
# ///
"""Validate the built `rnetonetmono` against the JetBrains Mono sources it was made from.

For each of the four files, fails (non-zero exit) unless:

1. every table except `name`, `OS/2`, `head` and the re-hinted `glyf`/`loca`/`prep` is
   byte-identical to the source: layout and ligatures (`GSUB`, `GPOS`, `GDEF`), metrics (`hhea`,
   `hmtx`, `maxp`, `post`), `cmap`, and the rest of the hinting (`fpgm`, `cvt `, `gasp`);
   in `glyf`, every glyph has exactly the source's outline (points, on/off-curve flags, contour
   ends, components, bounding box): only its instructions differ, and every glyph upstream
   hints is hinted; `prep` is not empty;
2. in `OS/2` only `usWeightClass` and `fsSelection` differ, and in `head` only `macStyle` and
   the checksum (recomputed on save); timestamps are upstream's;
3. the identity names are right: family "rnetonetmono", RIBBI subfamily, full and PostScript
   names, no typographic family names left, and no "JetBrains" in any of them; copyright,
   trademark, designer, URLs and licence names (0, 7-14) are upstream's, untouched; the version
   (5) keeps upstream's number, followed by ttfautohint's own version as ttfautohint writes it;
4. weight class and style bits match the style (400/700, Regular/Bold/Italic bits).

Usage:
    uv run pipeline/validate.py
"""

from __future__ import annotations

import os
import sys

from fontTools.ttLib import TTFont

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "pipeline"))
from build import (
    FAMILY,
    FS_BOLD,
    FS_ITALIC,
    FS_REGULAR,
    OUT_DIR,
    SRC_DIR,
    STYLES,
    ps_name,
)

KEPT_NAMES = (0, 7, 8, 9, 10, 11, 12, 13, 14)
REHINTED = {"glyf", "loca", "prep"}


def hinted(glyph) -> bool:
    return hasattr(glyph, "program") and bool(glyph.program.getBytecode())


def outline_problems(src: TTFont, out: TTFont) -> list[str]:
    problems = []
    a, b = src["glyf"], out["glyf"]
    if a.keys() != b.keys():
        return ["glyph sets differ"]
    unhinted = 0
    for name in a:
        ga, gb = a[name], b[name]
        if ga.isComposite() != gb.isComposite():
            problems.append(f"glyph {name!r}: composite/simple differs")
        elif ga.isComposite():
            if [(c.glyphName, c.x, c.y, c.flags & ~0x0200) for c in ga.components] != [
                (c.glyphName, c.x, c.y, c.flags & ~0x0200)
                for c in gb.components  # 0x0200: USE_MY_METRICS
            ]:
                problems.append(f"glyph {name!r}: components differ")
        elif ga.numberOfContours > 0:
            same = (
                list(ga.coordinates) == list(gb.coordinates)
                and [f & 1 for f in ga.flags] == [f & 1 for f in gb.flags]
                and list(ga.endPtsOfContours) == list(gb.endPtsOfContours)
            )
            if not same:
                problems.append(f"glyph {name!r}: outline differs")
            if hinted(ga) and not hinted(
                gb
            ):  # upstream leaves the shade blocks unhinted too
                unhinted += 1
        if (ga.numberOfContours or ga.isComposite()) and (
            ga.xMin,
            ga.yMin,
            ga.xMax,
            ga.yMax,
        ) != (gb.xMin, gb.yMin, gb.xMax, gb.yMax):
            problems.append(f"glyph {name!r}: bounding box differs")
    if unhinted:
        problems.append(f"{unhinted} glyphs with contours have no instructions")
    if not out["prep"].program.getBytecode():
        problems.append("prep is empty")
    return problems[:20]


def names(font: TTFont) -> dict[tuple[int, int, int, int], str]:
    return {
        (r.platformID, r.platEncID, r.langID, r.nameID): r.toUnicode()
        for r in font["name"].names
    }


def check_one(
    style: str, source: str, weight: int, bold: bool, italic: bool
) -> list[str]:
    src = TTFont(os.path.join(SRC_DIR, source))
    out = TTFont(os.path.join(OUT_DIR, f"{ps_name(style)}.ttf"))
    problems = []

    tags = set(src.reader.keys()) | set(out.reader.keys())
    for tag in sorted(tags - {"name", "OS/2", "head"} - REHINTED):
        if (
            tag not in src.reader
            or tag not in out.reader
            or src.reader[tag] != out.reader[tag]
        ):
            problems.append(f"table {tag!r} differs")
    problems += outline_problems(src, out)

    for table, allowed in (
        ("OS/2", {"usWeightClass", "fsSelection"}),
        ("head", {"macStyle", "checkSumAdjustment"}),
    ):
        a, b = src[table], out[table]
        for key in vars(a):
            if key in allowed | {"tableTag"}:
                continue
            va, vb = getattr(a, key), getattr(b, key)
            va, vb = (vars(va), vars(vb)) if hasattr(va, "__dict__") else (va, vb)
            if va != vb:
                problems.append(f"{table}.{key} differs")

    want = {1: FAMILY, 2: style, 4: f"{FAMILY} {style}", 6: ps_name(style)}
    got = out["name"]
    for nid, text in want.items():
        if got.getDebugName(nid) != text:
            problems.append(f"nameID {nid} is {got.getDebugName(nid)!r}, want {text!r}")
    if not (got.getDebugName(3) or "").endswith(f";{ps_name(style)}"):
        problems.append(f"nameID 3 is {got.getDebugName(3)!r}")
    for nid in (16, 17, 21, 22, 25):
        if got.getDebugName(nid) is not None:
            problems.append(f"nameID {nid} should be gone")
    for record in got.names:
        if (
            record.nameID in (1, 2, 3, 4, 6)
            and "jetbrains" in record.toUnicode().lower()
        ):
            problems.append(f"nameID {record.nameID} still says JetBrains")
    version = (src["name"].getDebugName(5) or "").split(";")[0]  # "Version 2.305"
    if not (got.getDebugName(5) or "").startswith(version + ";"):
        problems.append(
            f"nameID 5 is {got.getDebugName(5)!r}, want {version!r}; + ttfautohint"
        )
    src_names, out_names = names(src), names(out)
    for key, text in src_names.items():
        if key[3] in KEPT_NAMES and out_names.get(key) != text:
            problems.append(f"nameID {key[3]} changed")

    os2, head = out["OS/2"], out["head"]
    if os2.usWeightClass != weight:
        problems.append(f"usWeightClass {os2.usWeightClass}, want {weight}")
    bits = (
        bool(os2.fsSelection & FS_BOLD),
        bool(os2.fsSelection & FS_ITALIC),
        bool(os2.fsSelection & FS_REGULAR),
    )
    if bits != (bold, italic, not (bold or italic)):
        problems.append(f"fsSelection bold/italic/regular = {bits}")
    if head.macStyle != (1 if bold else 0) | (2 if italic else 0):
        problems.append(f"macStyle {head.macStyle}")
    return problems


def main() -> int:
    failed = False
    for style, (source, weight, bold, italic) in STYLES.items():
        problems = check_one(style, source, weight, bold, italic)
        mark = "PASS" if not problems else "FAIL"
        print(
            f"[{mark}] {ps_name(style)}.ttf <- {source}"
            + "".join(f"\n       - {p}" for p in problems)
        )
        failed |= bool(problems)
    print("VALIDATION FAILED" if failed else "ALL CHECKS PASSED")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
