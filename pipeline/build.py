# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.67.0"]
# ///
"""Build the `rnetonetcode` and `rnetonetmono` variable families by rebranding Cascadia.

Two families, two files each, from upstream Cascadia's variable fonts in `sources/`:

    sources/CascadiaCode.ttf        -> rnetonetcode/rnetonetcode-Roman.ttf
    sources/CascadiaCodeItalic.ttf  -> rnetonetcode/rnetonetcode-Italic.ttf
    sources/CascadiaMono.ttf        -> rnetonetmono/rnetonetmono-Roman.ttf
    sources/CascadiaMonoItalic.ttf  -> rnetonetmono/rnetonetmono-Italic.ttf

Cascadia Mono is Cascadia Code without the programming ligatures: upstream ships them as
separate files whose `glyf` and `cmap` are byte-identical, differing only in `calt`. So
`rnetonetcode` has the ligatures (`->`, `!=`, `===` as connected forms) and `rnetonetmono` keeps
them as plain characters.

This is a **rebranding pipeline**. Nothing is redrawn and nothing is re-hinted: outlines, the
TrueType hinting (`fpgm`/`prep`/`cvt `/`cvar` and every glyph's instruction stream) and the layout
tables come from upstream untouched. Two things happen.

1. THE WEIGHT AXIS IS CUT DOWN TO LIGHT..SEMILIGHT AND RELABELLED.

   Upstream's `wght` runs 200-400-700 with six named instances. Its hinting program (`fpgm`,
   `prep`, every glyph's instructions) is the same at every weight; only the control values in
   `cvt `/`cvar` vary, set by hand at three masters -- ExtraLight 200, Regular 400, Bold 700 --
   and interpolated in between, in step with the outlines. These families ship light:

       source wght 300 (Light, a named upstream instance)     -> output wght 400 (Regular, default)
       source wght 350 (SemiLight, a named upstream instance) -> output wght 700 (Bold)

   Both are weights Microsoft ships by name, between the ExtraLight and Regular masters, so both
   run the full hinting program with interpolated control values. Bold carries about 1.25x the
   ink of Regular: a quiet bold.

   Step one is `instancer.instantiateVariableFont(font, {"wght": (300, 300, 350)})`: the font
   stays variable, the axis is restricted to Light..SemiLight and the default moves onto Light,
   so `glyf` holds the Light outlines and `cvt ` the Light control values, rebased through
   `cvar`, with `gvar`/`cvar`/`HVAR`/`GDEF` carrying the deltas that reach SemiLight. Light is an
   interpolation, not drawn on integer coordinates, so rebasing the default onto it rounds to
   the nearest font unit (1/2048 em).

   Step two is the relabel: `fvar`'s endpoints 300/300/350 become 400/400/700. This cannot move
   an outline: variation data lives in normalised space and an `fvar` triple only decides how a
   user-space number is projected onto it. Both triples project their ends to 0.0 and 1.0 and
   their midpoints (325 and 550) to 0.5, so `wght=400` renders what source 300 did, `wght=700`
   what source 350 did, and anything between maps linearly. `validate.py` proves it by instancing
   both at matched positions.

2. THE METADATA IS REBRANDED. Family, subfamily, unique ID, full name, PostScript name and the
   variations PostScript prefix (nameID 25) are rewritten; `fvar` gets two named instances
   (Regular, Bold); `STAT` is rebuilt with a two-value `wght` axis and an `ital` axis; `OS/2` and
   `head` get the weight class and style bits that go with a Regular default.

OFL compliance: Cascadia ships under the SIL OFL 1.1 with Reserved Font Name "Cascadia Code".
The families are renamed, so the reserved name is not used. Copyright (nameID 0), licence (13),
licence URL (14) and the author/vendor acknowledgements (8, 9, 11, 12) are preserved verbatim;
the trademark line (7) is dropped, since these files are not Cascadia. `sources/LICENSE` travels
with the release zips.

Filenames avoid the `Family[wght].ttf` convention on purpose: a literal `[wght]` is a glob
bracket expression and quietly breaks shell and Python globbing.

Usage:
    uv run pipeline/build.py

Run `uv run pipeline/validate.py` afterwards to check the outputs.
"""

import os

from fontTools.otlLib.builder import buildStatTable
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._f_v_a_r import NamedInstance
from fontTools.varLib import instancer

# Repo root, resolved from this file so the pipeline runs from any working directory.
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO, "sources")
# family: (roman source, italic source)
FAMILIES = {
    "rnetonetcode": ("CascadiaCode.ttf", "CascadiaCodeItalic.ttf"),
    "rnetonetmono": ("CascadiaMono.ttf", "CascadiaMonoItalic.ttf"),
}
WINDOWS = (3, 1, 0x409)

ITALIC, BOLD, REGULAR, USE_TYPO, WWS = 1 << 0, 1 << 5, 1 << 6, 1 << 7, 1 << 8
ELIDABLE = 0x2

# The cut: upstream's Light as our Regular and upstream's SemiLight as our Bold. The span
# 300..350 is relabelled to 400..700 so the OS reads a Regular and a Bold.
SRC_REGULAR, SRC_BOLD = 300, 350   # Cascadia Light, Cascadia SemiLight (both named instances)
OUT_REGULAR, OUT_BOLD = 400, 700   # our Regular, our Bold

# Names that describe Cascadia and must not survive the rename. 1-6 are rewritten; 7 is the
# Microsoft trademark line; 16/17 are the typographic family/subfamily, redundant once 1/2 are
# RIBBI-correct; 18/20/21/22 are legacy name slots that must not describe the old family; 25 is
# the variations PostScript prefix and is rewritten. Everything 256+ that the layout tables do
# not point at goes too -- upstream's are all `fvar`/`STAT` labels, which are rebuilt below.
DROP_IDS = {1, 2, 3, 4, 5, 6, 7, 16, 17, 18, 20, 21, 22, 25}

# Where a feature can hide a UI label in the 256+ range. Cascadia's `ssXX` sets currently carry
# none, but a source update could add them, and blanket-dropping 256+ would leave the feature UI
# nameless. Collect whatever the layout tables reference and keep exactly those.
FEATURE_NAME_ATTRS = (
    "UINameID",
    "FeatUILabelNameID",
    "FeatUITooltipTextNameID",
    "SampleTextNameID",
    "FirstParamUILabelNameID",
)

REGULAR_WGHT = dict(value=OUT_REGULAR, name="Regular", flags=ELIDABLE, linkedValue=OUT_BOLD)
BOLD_WGHT = dict(value=OUT_BOLD, name="Bold")
ROMAN_ITAL = dict(value=0, name="Roman", flags=ELIDABLE, linkedValue=1)
ITALIC_ITAL = dict(value=1, name="Italic")

# One entry per output file. `instances` is (subfamily label, PostScript suffix, output wght);
# the first is the default instance and reuses nameIDs 2 and 6 rather than minting new records,
# which is what the OpenType spec asks for and what readers expect to find there.
def cuts(family, roman, italic):
    return [
        dict(family=family, source=roman, suffix="Roman", subfamily="Regular", ps_suffix="Regular",
             italic=False, prefix="Roman", stat_ital=ROMAN_ITAL,
             instances=[("Regular", "Regular", OUT_REGULAR), ("Bold", "Bold", OUT_BOLD)]),
        dict(family=family, source=italic, suffix="Italic", subfamily="Italic", ps_suffix="Italic",
             italic=True, prefix="Italic", stat_ital=ITALIC_ITAL,
             instances=[("Italic", "Italic", OUT_REGULAR), ("Bold Italic", "BoldItalic", OUT_BOLD)]),
    ]


CUTS = [cut for family, sources in FAMILIES.items() for cut in cuts(family, *sources)]


def referenced_name_ids(font):
    """nameIDs in the 256+ range that GSUB/GPOS feature parameters point at."""
    ids = set()
    for tag in ("GSUB", "GPOS"):
        if tag not in font:
            continue
        feature_list = font[tag].table.FeatureList
        if not feature_list:
            continue
        for record in feature_list.FeatureRecord:
            params = record.Feature.FeatureParams
            if params is None:
                continue
            for attr in FEATURE_NAME_ATTRS:
                value = getattr(params, attr, None)
                if value:
                    ids.add(value)
    return ids


def vendor_id(os2):
    """`achVendID` as text. Vendor IDs are NUL-padded to four bytes and str.strip() does not
    remove NULs -- left alone they end up embedded in nameID 3."""
    return os2.achVendID.replace("\x00", "").strip()


def label(name, string):
    """The nameID of a 256+ record holding exactly `string`, adding one if there is none.

    `fvar` and `STAT` both need names for the axis and for each named position, and left to
    themselves they mint a fresh record every time -- so a file ends up with "Weight" twice and
    "Bold" twice. Interning them keeps one record per string."""
    for record in name.names:
        if record.nameID >= 256 and record.platformID == WINDOWS[0] and str(record) == string:
            return record.nameID
    return name.addName(string, platforms=(WINDOWS,))


def build(cut):
    family = cut["family"]
    source = cut["source"]
    src_path = os.path.join(SRC_DIR, source)
    # recalcTimestamp=False makes the build byte-reproducible. fontTools stamps `head.modified`
    # with the wall clock on save, which is the only thing that differed between two runs of this
    # script -- verified by diffing every table across two builds. Inheriting the source's
    # timestamp instead means the committed binaries can be re-derived and compared byte for byte
    # against the sources plus this file, which is the whole point of a rebranding pipeline.
    font = TTFont(src_path, recalcTimestamp=False)

    # Probe the layout tables before instancing, on the untouched source: whatever feature UI
    # labels exist upstream are what must survive the 256+ purge.
    keep = referenced_name_ids(font)

    # 1. Cut the axis down to Light..SemiLight; the default moves onto Light.
    #
    # optimize=False turns off IUP delta re-optimization: it may drop deltas that interpolation
    # reproduces to within half a unit, and this pipeline promises that nothing is redrawn.
    instancer.instantiateVariableFont(
        font, {"wght": (SRC_REGULAR, SRC_REGULAR, SRC_BOLD)}, inplace=True,
        optimize=False, updateFontNames=False,
    )
    # fontTools packs GSUB/GPOS with HarfBuzz's repacker when uharfbuzz is importable, and the
    # bytes then differ (the content does not). Always use fontTools' own packer so the build is
    # byte-reproducible whatever happens to be installed.
    font.cfg["fontTools.ttLib.tables.otBase:USE_HARFBUZZ_REPACKER"] = False

    name, os2, head, fvar = font["name"], font["OS/2"], font["head"], font["fvar"]

    # Read the source's version and vendor before the purge removes the records they live in.
    version = name.getDebugName(5) or "Version 1.000"
    id3 = name.getDebugName(3) or ""
    ver_num = (id3.split(";")[0] if id3.split(";")[0]
               else version.replace("Version ", "").split(";")[0].strip())
    ps_name = f"{family}-{cut['ps_suffix']}"
    vend = vendor_id(os2)

    drop = DROP_IDS | {i for i in range(256, 32768) if i not in keep}
    name.names = [r for r in name.names if r.nameID not in drop]
    for name_id, value in (
        (1, family),
        (2, cut["subfamily"]),
        (3, f"{ver_num};{vend};{ps_name}"),
        (4, f"{family} {cut['subfamily']}"),
        (5, version),
        (6, ps_name),
        # nameID 25 prefixes the PostScript name of any instance that has none of its own, so it
        # must be alphanumeric and must not collide with nameID 6 for a different style.
        (25, f"{family}{cut['prefix']}"),
    ):
        name.setName(value, name_id, *WINDOWS)

    # 2. Name the axis and set the two named instances. Source and output user space coincide
    #    (400..700), so the endpoints are only asserted, not moved.
    axis = next(a for a in fvar.axes if a.axisTag == "wght")
    assert (axis.minValue, axis.defaultValue, axis.maxValue) == (SRC_REGULAR, SRC_REGULAR, SRC_BOLD)
    axis.minValue, axis.defaultValue, axis.maxValue = OUT_REGULAR, OUT_REGULAR, OUT_BOLD
    axis.axisNameID = label(name, "Weight")

    fvar.instances = []
    for index, (style, ps_suffix, wght) in enumerate(cut["instances"]):
        instance = NamedInstance()
        instance.coordinates = {"wght": wght}
        if index == 0:                       # the default instance: reuse nameIDs 2 and 6
            instance.subfamilyNameID = 2
            instance.postscriptNameID = 6
        else:
            instance.subfamilyNameID = label(name, style)
            instance.postscriptNameID = label(name, f"{family}-{ps_suffix}")
        fvar.instances.append(instance)

    # 3. Style bits. The default instance is the Regular (or the Regular Italic), so no file is
    #    "bold" at its default -- Bold lives on the axis, not in these flags.
    os2.usWeightClass = OUT_REGULAR
    os2.fsSelection = (os2.fsSelection & ~(ITALIC | BOLD | REGULAR)) | USE_TYPO | WWS
    os2.fsSelection |= ITALIC if cut["italic"] else REGULAR
    head.macStyle = (head.macStyle & ~0b11) | (0b10 if cut["italic"] else 0)

    # buildStatTable accepts a nameID wherever it accepts a name string, so every label here
    # is interned first and STAT ends up pointing at the same records `fvar` does.
    def interned(value):
        return dict(value, name=label(name, value["name"]))

    buildStatTable(
        font,
        [
            dict(tag="wght", name=axis.axisNameID, ordering=0,
                 values=[interned(REGULAR_WGHT), interned(BOLD_WGHT)]),
            dict(tag="ital", name=label(name, "Italic"), ordering=1,
                 values=[interned(cut["stat_ital"])]),
        ],
        elidedFallbackName=label(name, "Regular"),
    )

    # buildStatTable adds Mac-platform records for its own names and the sources ship Mac copies
    # of everything; strip both so the name table stays Windows-only.
    name.names = [r for r in name.names if r.platformID != 1]

    if "DSIG" in font:                       # invalidated by any edit; instancer drops it already
        del font["DSIG"]

    out = f"{family}-{cut['suffix']}.ttf"
    out_dir = os.path.join(REPO, family)
    os.makedirs(out_dir, exist_ok=True)
    font.save(os.path.join(out_dir, out))
    print(
        f"{source:<26} -> {family}/{out:<26} "
        f"wght={axis.minValue:.0f}-{axis.defaultValue:.0f}-{axis.maxValue:.0f} "
        f"w={os2.usWeightClass} "
        f"inst={[name.getDebugName(i.subfamilyNameID) for i in fvar.instances]} "
        f"typo={'Y' if os2.fsSelection & USE_TYPO else 'n'} "
        f"win={os2.usWinAscent}/{os2.usWinDescent} upem={head.unitsPerEm} "
        f"names={len(name.names)} ui_labels={sorted(keep)}"
    )


def main():
    for cut in CUTS:
        build(cut)


if __name__ == "__main__":
    main()
