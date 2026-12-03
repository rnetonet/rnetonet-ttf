# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "fonttools==4.67.0",
#     "uharfbuzz==0.57.0",
#     "opentype-sanitizer==9.2.0",
#     "fontbakery==1.1.0",
# ]
# ///
"""Validate the built `rnetonetmono` family. Acceptance gate for `build.py`.

Five stages, each of which can fail the run (non-zero exit), so this doubles as a CI gate:

1. OTS (OpenType Sanitizer) must accept every output.

2. Build scope. `build.py` cuts the weight axis down to upstream's 325..375 (half a step above Light and SemiLight),
   relabels it 400..700 and rebrands the metadata. Nothing else. Restricting a variable axis legitimately rewrites `gvar`,
   `cvar`, `hmtx`/`hhea` and the variation stores in `GDEF`/`GPOS`, so the scope is proved by
   equivalence rather than byte identity:

     * **Outline equivalence across the axis.** Source at 325/350/375 and output at 400/550/700
       are instanced and every glyph's every coordinate is compared: at most one font unit
       (1/2048 em) apart, the rounding floor of rebasing the default onto 325.
     * **Positioning equivalence.** Every GPOS value is compared on the fully instanced tables, so
       mark records that no string can reach are covered too.
     * **Hinting identity.** `fpgm`, `prep`, `gasp`, `cmap`, `post` and every glyph's instruction
       bytecode byte-identical to the source; `cvt `/`cvar` still present.
     * **Layout parity.** Every GSUB/GPOS feature survives with the same lookup counts and types.
       A feature may only vanish if it had no lookups at the default and reached the font only
       through `FeatureVariations` records the cut can never satisfy -- proved, not assumed.

3. Shaping equivalence, via HarfBuzz: a corpus of operators, prose, accented and combining-mark
   text, RTL and box drawing, plus a `base + mark` probe for every combining mark, is shaped
   through source and output at both ends of the axis; glyph names must match exactly and
   positions within the one-unit floor. Then the ligature policy is asserted behaviourally:
   `rnetonetmono` must leave `-> => != ===` and friends as plain characters.

4. Structural / variable-font checks: `fvar` axis 400-400-700 with exactly two named instances
   (the default reusing nameIDs 2 and 6); `STAT` with Regular elided and linked to Bold plus the
   `ital` axis; RIBBI names, weight class and style bits; no Cascadia/Microsoft branding in the
   identity names and the trademark dropped; Windows-only names without NUL bytes; no DSIG;
   integer-PPEM bit; timestamps inherited from the source (reproducible build); monospace at both
   weights; vertical metrics unchanged and identical across both files.

5. fontbakery `check-universal`, per family. No FAIL is tolerated beyond the set inherited from
   upstream Cascadia (EXPECTED_FAILS).

Usage:
    uv run pipeline/validate.py
"""

import io
import json
import os
import re
import subprocess
import sys
import tempfile

import ots
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.varLib.models import normalizeValue, piecewiseLinearMap

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO, "sources")
# family: (roman source, italic source, ligates?)
FAMILIES = {
    "rnetonetmono": ("CascadiaMono.ttf", "CascadiaMonoItalic.ttf", False),
}

ITALIC, BOLD, REGULAR, USE_TYPO, WWS = 1 << 0, 1 << 5, 1 << 6, 1 << 7, 1 << 8
ELIDABLE = 0x2

SRC_REGULAR, SRC_BOLD = 325, 375   # Cascadia 325 -> our Regular, Cascadia 375 -> our Bold
UPSTREAM_MASTERS = (200, 400, 700)  # Cascadia's ExtraLight, Regular and Bold masters
OUT_REGULAR, OUT_BOLD = 400, 700

# Fractions of the cut span to compare source against output at: both ends and the middle.
PROBES = (0.0, 0.5, 1.0)

# Rounding floor, in font units at 2048 upem: the Regular is upstream's 325, an interpolation
# that is not on integer coordinates, so rebasing the default onto it rounds once.
UNIT_TOLERANCE = 1

# Must survive byte for byte. `cvt `/`cvar` are deliberately absent: they carry hinting control
# *values*, which follow the default. `glyf` is absent because instruction streams live in it
# alongside coordinates -- the streams are compared separately, glyph by glyph.
PRESERVED = ("fpgm", "prep", "gasp", "cmap", "post")

# DSIG is dropped (any edit invalidates it); nothing is added.
DROPPED_TABLES = {"DSIG"}

VERTICAL_METRICS = (
    ("head", "unitsPerEm"),
    ("OS/2", "sTypoAscender"), ("OS/2", "sTypoDescender"), ("OS/2", "sTypoLineGap"),
    ("OS/2", "usWinAscent"), ("OS/2", "usWinDescent"),
    ("hhea", "ascender"), ("hhea", "descender"), ("hhea", "lineGap"),
)

EXPECTED_FAILS = {
    "arabic_high_hamza",
    "case_mapping",
    "family/win_ascent_and_descent",
    "nested_components",
    "smart_dropout",
}

# Text shaped through both the source and the output. Operators exercise `calt`, the combining
# and RTL lines exercise `mark`/`mkmk` in GPOS, and the box drawing covers the glyphs a terminal
# actually leans on.
SHAPING_CORPUS = [
    "x -> y => z != w === v <=> u |> t :: s ?. r",
    "if (a >= b && c <= d) { return a <> b; } /* -- */ // ...",
    "The quick brown fox jumps over the lazy dog 0123456789",
    "Ação, coração, JOÃO -- 0O1lI |=| <!-- --> #{} $() @[] ~~>",
    "áëo̊ũņ ÁËṓ",
    "العربية אָלֶף",
    "┌──┬──┐ │ ▓▒░ █ "
    "←↑→↓ ⇒ ∀ ∈ ℝ ≠ ≤ ≥",
]

# Sequences the Mono family must leave alone and the Code family must ligate. Cascadia's
# ligatures are monospace-preserving -- in Cascadia Code `->` stays two glyph slots, it just uses
# `hyphen_start.seq` and `greater_hyphen_end.seq` instead of `hyphen` and `greater` -- so counting
# glyphs would prove nothing. The test is whether the shaped glyphs are still the plain
# per-character ones straight out of cmap.
LIGATURE_TESTS = ("->", "=>", "!=", "===", "<=>", "|>", "::", "?.", ">=", "<-")
# The subset Cascadia Code is known to ligate; rnetonetcode must ligate every one of these.
MUST_LIGATE = ("->", "=>", "!=", "===", "<=>", ">=", "<-")


def specs():
    out = {}
    for family, (roman, italic, ligates) in FAMILIES.items():
        out[f"{family}/{family}-Roman.ttf"] = dict(
            family=family, source=roman, subfamily="Regular", italic=False, prefix="Roman",
            ligates=ligates,
            instances=[("Regular", "Regular", OUT_REGULAR), ("Bold", "Bold", OUT_BOLD)])
        out[f"{family}/{family}-Italic.ttf"] = dict(
            family=family, source=italic, subfamily="Italic", italic=True, prefix="Italic",
            ligates=ligates,
            instances=[("Italic", "Italic", OUT_REGULAR), ("Bold Italic", "BoldItalic", OUT_BOLD)])
    return out


SPECS = specs()


class Report:
    """Collects PASS/FAIL lines and remembers whether anything failed."""

    def __init__(self):
        self.ok = True

    def check(self, condition, label, detail=""):
        mark = "PASS" if condition else "FAIL"
        if not condition:
            self.ok = False
        print(f"  [{mark}] {label}" + (f" -- {detail}" if detail and not condition else ""))
        return condition


def out_path(filename):
    return os.path.join(REPO, filename)


def src_path(spec):
    return os.path.join(SRC_DIR, spec["source"])


# ---------------------------------------------------------------------------- outline geometry

def pinned(path, wght):
    """The font pinned to one weight, round-tripped through a save so its coordinates have been
    rounded to integers the same way the shipped file's were. Without the round trip the source
    side compares as in-memory floats and every glyph looks like a mismatch."""
    font = instancer.instantiateVariableFont(TTFont(path), {"wght": wght}, optimize=False)
    buffer = io.BytesIO()
    font.save(buffer)
    buffer.seek(0)
    return TTFont(buffer)


def glyph_coordinates(font):
    """Every glyph's point coordinates (component offsets for composites)."""
    glyf = font["glyf"]
    out = {}
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        glyph.expand(glyf)
        if glyph.isComposite():
            out[name] = [(c.glyphName, getattr(c, "x", 0), getattr(c, "y", 0))
                         for c in glyph.components]
        elif glyph.numberOfContours:
            out[name] = list(glyph.coordinates)
        else:
            out[name] = []
    return out


def coordinate_drift(source, output):
    """(worst absolute deviation, points compared, structural mismatch) between two coordinate
    maps. A structural mismatch -- different glyphs, point counts or components -- is fatal and
    reported separately from a numeric drift."""
    if set(source) != set(output):
        return None, 0, "glyph sets differ"
    worst = points = 0
    for name, want in source.items():
        got = output[name]
        if len(want) != len(got):
            return None, points, f"{name}: {len(want)} points vs {len(got)}"
        for a, b in zip(want, got):
            points += 1
            if isinstance(a[0], str):                    # composite component
                if a[0] != b[0]:
                    return None, points, f"{name}: component {a[0]} vs {b[0]}"
                worst = max(worst, abs(a[1] - b[1]), abs(a[2] - b[2]))
            else:
                worst = max(worst, abs(a[0] - b[0]), abs(a[1] - b[1]))
    return worst, points, None


NUMERIC_VALUE = re.compile(r'value="(-?\d+)"')


def gpos_dump(font):
    """GPOS as XML. Only meaningful on a *fully instanced* font, where every Device/VariationIndex
    table has been resolved away -- on the variable originals the two sides carry different
    variation data and would never compare."""
    if "GPOS" not in font:
        return ""
    buffer = io.StringIO()
    font.saveXML(buffer, tables=["GPOS"])
    return buffer.getvalue()


def positioning_drift(source, output):
    """(worst absolute deviation, values differing, structural mismatch) between two GPOS dumps.

    Lines may differ only in a single numeric `value="N"`. Anything else -- a different tag, a
    different attribute, a different line count -- is a structural change and fails outright."""
    left, right = source.splitlines(), output.splitlines()
    if len(left) != len(right):
        return None, 0, f"{len(left)} lines vs {len(right)}"
    worst = differing = 0
    for a, b in zip(left, right):
        if a == b:
            continue
        got, want = NUMERIC_VALUE.search(a), NUMERIC_VALUE.search(b)
        if not (got and want) or NUMERIC_VALUE.sub("", a) != NUMERIC_VALUE.sub("", b):
            return None, differing, f"non-numeric difference: {a.strip()!r} vs {b.strip()!r}"
        worst = max(worst, abs(int(got.group(1)) - int(want.group(1))))
        differing += 1
    return worst, differing, None


def instruction_streams(font):
    glyf = font["glyf"]
    out = {}
    for name in font.getGlyphOrder():
        glyph = glyf[name]
        glyph.expand(glyf)
        program = getattr(glyph, "program", None)
        out[name] = program.getBytecode() if program is not None else b""
    return out


# ------------------------------------------------------------------------------ layout parity

def feature_shapes(font, tag, location=None):
    """{feature tag: (lookup count, lookup types)} -- enough to catch a feature losing lookups or
    having them swapped out, without depending on lookup *indices*, which legitimately shift when
    unreachable lookups are pruned.

    With `location` ({axis tag: normalised value}), FeatureVariations are applied first: the
    first record whose conditions all hold substitutes its feature tables, exactly as a shaper
    would. That compares what is *in effect* at a position, not how it is encoded -- restricting
    the axis may legitimately move a variation-only lookup into the default feature table (as
    upstream's `rvrn` does when the default sits inside one of its condition ranges)."""
    if tag not in font:
        return {}
    table = font[tag].table
    lookups = table.LookupList.Lookup if table.LookupList else []
    features = [record.Feature for record in table.FeatureList.FeatureRecord]
    variations = getattr(table, "FeatureVariations", None)
    if location is not None and variations:
        axes = [a.axisTag for a in font["fvar"].axes]
        for record in variations.FeatureVariationRecord:
            if all(c.FilterRangeMinValue <= location.get(axes[c.AxisIndex], 0.0) <= c.FilterRangeMaxValue
                   for c in record.ConditionSet.ConditionTable):
                features = list(features)
                for sub in record.FeatureTableSubstitution.SubstitutionRecord:
                    features[sub.FeatureIndex] = sub.Feature
                break
    out = {}
    for record, feature in zip(table.FeatureList.FeatureRecord, features):
        indices = list(feature.LookupListIndex)
        shape = (len(indices), tuple(lookups[i].LookupType for i in indices))
        out.setdefault(record.FeatureTag, set()).add(shape)
    return out


def cut_span_in_source_design_space(source):
    """Where the cut sits in the *source's* normalised design space, after `avar`.

    Feature-variation condition sets are expressed in exactly these coordinates, so this is what
    they have to be disjoint from for the cut to be unable to trigger them."""
    axis = next(a for a in source["fvar"].axes if a.axisTag == "wght")
    triple = (axis.minValue, axis.defaultValue, axis.maxValue)
    segments = source["avar"].segments.get("wght", {}) if "avar" in source else {}
    span = []
    for value in (SRC_REGULAR, SRC_BOLD):
        normalized = normalizeValue(value, triple)
        span.append(piecewiseLinearMap(normalized, segments) if segments else normalized)
    return min(span), max(span)


def unreachable_condition_sets(source, tag):
    """One bool per FeatureVariations record in `tag`: can the cut ever satisfy it?

    A condition set fires only when *all* its conditions hold, so a single condition whose range
    does not overlap the cut's span makes the whole set unreachable."""
    table = source[tag].table if tag in source else None
    variations = getattr(table, "FeatureVariations", None) if table else None
    if not variations:
        return []
    lo, hi = cut_span_in_source_design_space(source)
    axes = [a.axisTag for a in source["fvar"].axes]
    return [
        any(axes[c.AxisIndex] == "wght"
            and (c.FilterRangeMaxValue < lo or c.FilterRangeMinValue > hi)
            for c in record.ConditionSet.ConditionTable)
        for record in variations.FeatureVariationRecord
    ]


def variation_only_features(source, tag):
    """Feature tags that carry no lookups at the default and appear only via FeatureVariations --
    the only tags whose disappearance a range restriction can justify."""
    table = source[tag].table if tag in source else None
    if table is None:
        return set()
    empty = {r.FeatureTag for r in table.FeatureList.FeatureRecord
             if not r.Feature.LookupListIndex}
    variations = getattr(table, "FeatureVariations", None)
    substituted = set()
    if variations:
        for record in variations.FeatureVariationRecord:
            for sub in record.FeatureTableSubstitution.SubstitutionRecord:
                substituted.add(table.FeatureList.FeatureRecord[sub.FeatureIndex].FeatureTag)
    return empty & substituted


# ------------------------------------------------------------------------------------- shaping

def shape(path, text, wght):
    blob = hb.Blob.from_file_path(path)
    font = hb.Font(hb.Face(blob))
    font.set_variations({"wght": wght})
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(font, buffer)
    return [(font.get_glyph_name(info.codepoint), pos.x_advance, pos.x_offset, pos.y_offset)
            for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions)]


def mark_probes(font):
    """`base + combining mark` for every mark the font maps, so the shaping stage exercises GPOS
    anchors broadly instead of relying on whichever ones the prose corpus happens to touch.

    This exists because it was measured: the prose corpus alone reaches only a couple of mark
    anchors, and moving one of Cascadia's 319 mark records by 40 units went undetected. 53 marks
    are reachable through cmap; pairing each with two different bases covers them."""
    cmap = font.getBestCmap()
    gdef = font["GDEF"].table if "GDEF" in font else None
    classes = gdef.GlyphClassDef.classDefs if gdef and gdef.GlyphClassDef else {}
    codepoint = {}
    for cp, glyph in cmap.items():
        codepoint.setdefault(glyph, cp)
    marks = sorted(codepoint[g] for g, c in classes.items() if c == 3 and g in codepoint)
    return [base + chr(cp) for cp in marks for base in ("a", "O")]


def plain_glyph_names(font, text):
    """What `text` shapes to with no substitutions at all: one glyph per character, straight out
    of cmap. This is what an unligated font must produce."""
    cmap = font.getBestCmap()
    return [cmap.get(ord(character)) for character in text]


# -------------------------------------------------------------------------------------- stages

def stage_ots(report):
    print("\n== OTS sanitize ==")
    for filename in SPECS:
        result = ots.sanitize(out_path(filename), capture_output=True, text=True)
        detail = (result.stdout or "") + (result.stderr or "")
        report.check(result.returncode == 0, f"{filename} sanitizes", detail.strip())


def stage_scope(report):
    print("\n== Build scope (the cut is upstream's 325..375 span, relabelled) ==")
    for filename, spec in SPECS.items():
        font = TTFont(out_path(filename), lazy=True)
        source = TTFont(src_path(spec), lazy=True)
        out_tags = set(font.keys()) - {"GlyphOrder"}
        src_tags = set(source.keys()) - {"GlyphOrder"}

        report.check(not out_tags - src_tags, f"{filename}: no table added",
                     f"added {sorted(out_tags - src_tags)}")
        report.check(src_tags - out_tags == DROPPED_TABLES,
                     f"{filename}: only {sorted(DROPPED_TABLES)} dropped",
                     f"dropped {sorted(src_tags - out_tags)}")

        for tag in PRESERVED:
            if tag in src_tags:
                report.check(font.getTableData(tag) == source.getTableData(tag),
                             f"{filename}: {tag.strip()} byte-identical to source")

        report.check(font.getGlyphOrder() == source.getGlyphOrder(),
                     f"{filename}: glyph order unchanged")

        # Hinting: the program is untouched, only the control values it reads follow the default.
        full_out = TTFont(out_path(filename))
        full_src = TTFont(src_path(spec))
        streams_out = instruction_streams(full_out)
        streams_src = instruction_streams(full_src)
        differing = [g for g in streams_src if streams_src[g] != streams_out.get(g)]
        hinted = sum(1 for g in streams_src if streams_src[g])
        report.check(not differing,
                     f"{filename}: all {hinted} glyph instruction streams byte-identical",
                     f"{len(differing)} differ, e.g. {differing[:5]}")
        report.check(len(font.getTableData("cvt ")) > 0 and "cvar" in font,
                     f"{filename}: cvt/cvar present (hinting still varies with weight)")
        # The control values the hinting reads at Regular and at Bold -- upstream's two masters,
        # the reason this cut exists -- must be upstream's own, value for value.
        for src_w, out_w in ((SRC_REGULAR, OUT_REGULAR), (SRC_BOLD, OUT_BOLD)):
            want = list(instancer.instantiateVariableFont(TTFont(src_path(spec)), {"wght": src_w})["cvt "].values)
            got = list(instancer.instantiateVariableFont(TTFont(out_path(filename)), {"wght": out_w})["cvt "].values)
            worst = max(abs(a - b) for a, b in zip(want, got)) if len(want) == len(got) else None
            report.check(worst is not None and worst <= UNIT_TOLERANCE,
                         f"{filename}: all {len(want)} hinting control values at out {out_w} equal "
                         f"upstream's at {src_w} within {UNIT_TOLERANCE} unit (worst {worst})")

        # Outlines and positioning: the same slice of the same design space, under new labels.
        for fraction in PROBES:
            source_at = SRC_REGULAR + fraction * (SRC_BOLD - SRC_REGULAR)
            output_at = OUT_REGULAR + fraction * (OUT_BOLD - OUT_REGULAR)
            limit = 0 if fraction == 0.0 else UNIT_TOLERANCE
            source_pin = pinned(src_path(spec), source_at)
            output_pin = pinned(out_path(filename), output_at)

            drift, points, broken = coordinate_drift(glyph_coordinates(source_pin),
                                                     glyph_coordinates(output_pin))
            if broken:
                report.check(False, f"{filename}: outlines at src {source_at:g} / out {output_at:g}",
                             broken)
            else:
                report.check(drift <= limit,
                             f"{filename}: {points} coordinates at out {output_at:g} match src "
                             f"{source_at:g} within {limit} unit(s) (worst {drift})",
                             f"worst deviation {drift}")

            # Every GPOS value, compared on the fully instanced tables where no variation data is
            # left to explain a difference away. This covers all 319 mark records, including the
            # ~half that no shaping probe can reach -- `uniFBBC.comb` and the other Arabic
            # contextual marks have no cmap entry, so only a direct table comparison sees them.
            drift, values, broken = positioning_drift(gpos_dump(source_pin), gpos_dump(output_pin))
            if broken:
                report.check(False, f"{filename}: GPOS at src {source_at:g} / out {output_at:g}",
                             broken)
            else:
                report.check(drift <= limit,
                             f"{filename}: GPOS at out {output_at:g} matches src {source_at:g} "
                             f"within {limit} unit(s) ({values} values differ, worst {drift})",
                             f"worst deviation {drift}")

        # Layout: every feature keeps its lookups, and the only tag allowed to vanish is one that
        # was unreachable in this span to begin with.
        for tag in ("GSUB", "GPOS"):
            want = feature_shapes(full_src, tag)
            got = feature_shapes(full_out, tag)
            vanished = set(want) - set(got)
            justified = variation_only_features(full_src, tag)
            report.check(vanished <= justified,
                         f"{filename}: {tag} features kept ({len(got)}/{len(want)})",
                         f"lost {sorted(vanished - justified)}")
            # Lookups in effect at both ends of the axis: the source at its own normalised design
            # coordinates for 325 and 375, the output at 0.0 and 1.0.
            lo, hi = cut_span_in_source_design_space(full_src)
            for src_at, out_at, label_ in ((lo, 0.0, "Regular"), (hi, 1.0, "Bold")):
                want_at = feature_shapes(full_src, tag, {"wght": src_at})
                got_at = feature_shapes(full_out, tag, {"wght": out_at})
                changed = {t for t in set(want_at) & set(got_at) if want_at[t] != got_at[t]}
                report.check(not changed,
                             f"{filename}: {tag} lookups in effect at {label_} unchanged",
                             f"changed {sorted(changed)}")
            report.check(not set(got) - set(want), f"{filename}: {tag} gained no feature",
                         f"gained {sorted(set(got) - set(want))}")

            reachability = unreachable_condition_sets(full_src, tag) if vanished else []
            if reachability:
                lo, hi = cut_span_in_source_design_space(full_src)
                report.check(all(reachability),
                             f"{filename}: all {len(reachability)} {tag} feature-variation "
                             f"condition sets are disjoint from the cut "
                             f"[{lo:.5f}, {hi:.5f}]",
                             "a condition set overlaps the shipped range -- dropping it silently "
                             "would change shaping")


def stage_shaping(report):
    print("\n== Shaping (HarfBuzz: same glyphs, same positions, and the right ligature policy) ==")
    for filename, spec in SPECS.items():
        output, source = out_path(filename), src_path(spec)
        corpus = SHAPING_CORPUS + mark_probes(TTFont(output, lazy=True))
        for fraction in (0.0, 1.0):
            source_at = SRC_REGULAR + fraction * (SRC_BOLD - SRC_REGULAR)
            output_at = OUT_REGULAR + fraction * (OUT_BOLD - OUT_REGULAR)
            names_ok, worst, count = True, 0, 0
            for text in corpus:
                want = shape(source, text, source_at)
                got = shape(output, text, output_at)
                if [g[0] for g in want] != [g[0] for g in got]:
                    names_ok = False
                    break
                for a, b in zip(want, got):
                    count += 1
                    worst = max(worst, abs(a[1] - b[1]), abs(a[2] - b[2]), abs(a[3] - b[3]))
            # HarfBuzz interpolates the source's GPOS deltas itself, in floating point, and rounds
            # once; the output stores values the instancer already rounded at the new default. Off
            # an upstream master the two roundings can disagree by one unit, so exactness is only
            # required when the default is a master.
            limit = 0 if fraction == 0.0 and SRC_REGULAR in UPSTREAM_MASTERS else UNIT_TOLERANCE
            report.check(names_ok,
                         f"{filename}: shaping at out {output_at:g} picks the same {count} glyphs "
                         f"as src {source_at:g}")
            report.check(names_ok and worst <= limit,
                         f"{filename}: shaped positions at out {output_at:g} within {limit} "
                         f"unit(s) of src {source_at:g} (worst {worst})")

        font = TTFont(output, lazy=True)
        if spec["ligates"]:
            plain = []
            for text in MUST_LIGATE:
                expected = plain_glyph_names(font, text)
                for wght in (OUT_REGULAR, OUT_BOLD):
                    if [g[0] for g in shape(output, text, wght)] == expected:
                        plain.append((text, wght))
            report.check(not plain,
                         f"{filename}: ligates all {len(MUST_LIGATE)} programming sequences "
                         f"at both weights",
                         f"left plain: {plain}")
        else:
            ligated = []
            for text in LIGATURE_TESTS:
                expected = plain_glyph_names(font, text)
                for wght in (OUT_REGULAR, OUT_BOLD):
                    if [g[0] for g in shape(output, text, wght)] != expected:
                        ligated.append((text, wght))
            report.check(not ligated,
                         f"{filename}: leaves all {len(LIGATURE_TESTS)} sequences unligated "
                         f"at both weights",
                         f"ligated: {ligated}")


def stage_structure(report):
    print("\n== Structural / variable-font ==")
    metrics_seen = {}
    for filename, spec in SPECS.items():
        font = TTFont(out_path(filename), lazy=True)
        source = TTFont(src_path(spec), lazy=True)
        name, os2, head = font["name"], font["OS/2"], font["head"]
        FAMILY = spec["family"]  # noqa: N806

        report.check(name.getDebugName(1) == FAMILY, f"{filename}: nameID1 == '{FAMILY}'",
                     f"got {name.getDebugName(1)!r}")
        report.check(name.getDebugName(2) == spec["subfamily"],
                     f"{filename}: nameID2 == '{spec['subfamily']}'",
                     f"got {name.getDebugName(2)!r}")
        report.check(name.getDebugName(4) == f"{FAMILY} {spec['subfamily']}",
                     f"{filename}: nameID4 == '{FAMILY} {spec['subfamily']}'",
                     f"got {name.getDebugName(4)!r}")
        ps = name.getDebugName(6) or ""
        report.check(ps == f"{FAMILY}-{spec['subfamily'].replace(' ', '')}" and " " not in ps,
                     f"{filename}: PostScript name well-formed", f"got {ps!r}")
        prefix = name.getDebugName(25) or ""
        report.check(prefix == f"{FAMILY}{spec['prefix']}" and prefix.isalnum(),
                     f"{filename}: variations PostScript prefix (nameID 25) well-formed",
                     f"got {prefix!r}")

        # The identity strings must not still say Cascadia or Microsoft. The attribution strings
        # (0, 8, 9, 11-14) legitimately do and are left alone; 7 is the trademark and must go.
        branded = [i for i in (1, 2, 3, 4, 6, 25)
                   if re.search(r"cascadia|microsoft", name.getDebugName(i) or "", re.I)]
        report.check(not branded, f"{filename}: no Cascadia/Microsoft branding in identity names",
                     f"nameIDs {branded} still mention it")
        report.check(name.getDebugName(7) is None, f"{filename}: trademark (nameID 7) dropped")
        for name_id, what in ((0, "copyright"), (13, "license"), (14, "license URL"),
                              (8, "manufacturer"), (9, "designer")):
            kept = name.getDebugName(name_id)
            report.check(kept and kept == source["name"].getDebugName(name_id),
                         f"{filename}: {what} (nameID {name_id}) preserved verbatim",
                         f"got {kept!r}")

        nul = [r.nameID for r in name.names if "\x00" in str(r)]
        report.check(not nul, f"{filename}: no NUL bytes in name records",
                     f"nameIDs {sorted(set(nul))}")
        non_windows = [r for r in name.names if r.platformID != 3]
        report.check(not non_windows, f"{filename}: name records Windows-only",
                     f"{len(non_windows)} non-Windows records")

        # fvar: one axis, cut to the two shipped weights.
        fvar = font["fvar"]
        axis_tags = [a.axisTag for a in fvar.axes]
        report.check(axis_tags == ["wght"], f"{filename}: single wght axis", f"got {axis_tags}")
        axis = fvar.axes[0]
        report.check((axis.minValue, axis.defaultValue, axis.maxValue)
                     == (OUT_REGULAR, OUT_REGULAR, OUT_BOLD),
                     f"{filename}: wght axis {OUT_REGULAR}-{OUT_REGULAR}-{OUT_BOLD}",
                     f"got {axis.minValue}-{axis.defaultValue}-{axis.maxValue}")
        report.check(name.getDebugName(axis.axisNameID) == "Weight",
                     f"{filename}: wght axis name resolves",
                     f"got {name.getDebugName(axis.axisNameID)!r}")

        report.check(len(fvar.instances) == len(spec["instances"]),
                     f"{filename}: exactly {len(spec['instances'])} named instances",
                     f"got {len(fvar.instances)}")
        for instance, (style, ps_suffix, wght) in zip(fvar.instances, spec["instances"]):
            report.check(instance.coordinates == {"wght": wght}
                         and name.getDebugName(instance.subfamilyNameID) == style
                         and name.getDebugName(instance.postscriptNameID) == f"{FAMILY}-{ps_suffix}",
                         f"{filename}: instance '{style}' at wght {wght} "
                         f"-> {FAMILY}-{ps_suffix}",
                         f"got {name.getDebugName(instance.subfamilyNameID)!r} "
                         f"{instance.coordinates} "
                         f"ps={name.getDebugName(instance.postscriptNameID)!r}")
        default = fvar.instances[0]
        report.check((default.subfamilyNameID, default.postscriptNameID) == (2, 6),
                     f"{filename}: default instance reuses nameIDs 2 and 6",
                     f"got {default.subfamilyNameID}/{default.postscriptNameID}")

        # STAT: Regular elided and linked to Bold, plus the ital axis this file sits on.
        stat = font["STAT"].table
        stat_axes = [a.AxisTag for a in stat.DesignAxisRecord.Axis]
        report.check(stat_axes == ["wght", "ital"], f"{filename}: STAT axes wght+ital",
                     f"got {stat_axes}")
        values = {}
        for value in (stat.AxisValueArray.AxisValue if stat.AxisValueArray else []):
            values[name.getDebugName(value.ValueNameID)] = (
                stat_axes[value.AxisIndex], getattr(value, "Value", None),
                getattr(value, "LinkedValue", None), value.Flags)
        report.check(values.get("Regular") == ("wght", OUT_REGULAR, OUT_BOLD, ELIDABLE),
                     f"{filename}: STAT Regular at {OUT_REGULAR}, elided, linked to {OUT_BOLD}",
                     f"got {values.get('Regular')}")
        report.check(values.get("Bold") == ("wght", OUT_BOLD, None, 0),
                     f"{filename}: STAT Bold at {OUT_BOLD}", f"got {values.get('Bold')}")
        if spec["italic"]:
            report.check(values.get("Italic") == ("ital", 1, None, 0),
                         f"{filename}: STAT ital == 1 (Italic, not elided)",
                         f"got {values.get('Italic')}")
        else:
            report.check(values.get("Roman") == ("ital", 0, 1, ELIDABLE),
                         f"{filename}: STAT ital == 0 (Roman, elided, linked to Italic)",
                         f"got {values.get('Roman')}")

        # Weight class and style bits: the default instance is the Regular, so nothing is bold.
        report.check(os2.usWeightClass == OUT_REGULAR,
                     f"{filename}: usWeightClass == {OUT_REGULAR}", f"got {os2.usWeightClass}")
        selection = os2.fsSelection
        report.check(not selection & BOLD, f"{filename}: fsSelection BOLD clear (Bold is on the axis)")
        report.check(bool(selection & ITALIC) == spec["italic"],
                     f"{filename}: fsSelection ITALIC == {spec['italic']}")
        report.check(bool(selection & REGULAR) == (not spec["italic"]),
                     f"{filename}: fsSelection REGULAR correct")
        report.check(bool(selection & USE_TYPO), f"{filename}: fsSelection USE_TYPO_METRICS set")
        report.check(bool(selection & WWS), f"{filename}: fsSelection WWS set")
        report.check(not head.macStyle & 0b01, f"{filename}: macStyle bold bit clear")
        report.check(bool(head.macStyle & 0b10) == spec["italic"],
                     f"{filename}: macStyle italic bit == {spec['italic']}")

        # Cascadia is TrueType-hinted, so PPEM must round to integers or the instructions misfire.
        report.check(bool(head.flags & (1 << 3)), f"{filename}: head.flags integer-ppem bit set")
        report.check("DSIG" not in font, f"{filename}: no DSIG")
        report.check("gvar" in font, f"{filename}: still variable (gvar present)")

        # Timestamps come from the source rather than the wall clock. This is what makes the
        # build byte-reproducible -- `head.modified` was the only table that differed between two
        # runs before `build.py` started passing recalcTimestamp=False.
        for field in ("created", "modified"):
            report.check(getattr(head, field) == getattr(source["head"], field),
                         f"{filename}: head.{field} inherited from source (reproducible build)",
                         f"got {getattr(head, field)} vs {getattr(source['head'], field)}")

        for table, field in VERTICAL_METRICS:
            got, want = getattr(font[table], field), getattr(source[table], field)
            report.check(got == want, f"{filename}: {table}.{field} unchanged ({want})",
                         f"got {got}")
        metrics_seen[filename] = tuple(getattr(font[t], f) for t, f in VERTICAL_METRICS)

        # Monospace has to hold at both ends of the axis, not just at the default.
        for wght in (OUT_REGULAR, OUT_BOLD):
            instance = instancer.instantiateVariableFont(TTFont(out_path(filename)),
                                                         {"wght": wght}, optimize=False)
            widths = {w for w, _ in instance["hmtx"].metrics.values() if w > 0}
            report.check(len(widths) == 1,
                         f"{filename}: monospace at wght {wght} (uniform advance)",
                         f"widths={sorted(widths)}")

    report.check(len(metrics_seen) == len(SPECS), "roman + italic present for every family",
                 f"got {sorted(metrics_seen)}")
    report.check(len(set(metrics_seen.values())) == 1,
                 "vertical metrics identical across the family (stable line height)",
                 f"got {metrics_seen}")


def _check_id(check):
    match = re.search(r"<FontBakeryCheck:([^>]+)>", check["key"][1])
    return match.group(1) if match else check["key"][1]


def fontbakery_fails(fonts):
    """{check id: [filenames]} for every FAIL fontbakery check-universal reports on `fonts`."""
    with tempfile.TemporaryDirectory() as tmp:
        json_path = os.path.join(tmp, "fb.json")
        subprocess.run(
            [sys.executable, "-m", "fontbakery", "check-universal",
             "--loglevel", "FAIL", "--no-progress", "-C", "--json", json_path, *fonts],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        with open(json_path, encoding="utf-8") as handle:
            data = json.load(handle)
    fails = {}
    for section in data["sections"]:
        for check in section["checks"]:
            if check["result"] == "FAIL":
                fails.setdefault(_check_id(check), []).append(
                    os.path.basename(check.get("filename") or "<family>"))
    return fails, data["result"]


def stage_fontbakery(report):
    print("\n== fontbakery check-universal (FAIL level), per family ==")
    for family in FAMILIES:
        fonts = [out_path(f) for f, spec in SPECS.items() if spec["family"] == family]
        fails, counts = fontbakery_fails(fonts)
        print(f"  {family}: PASS={counts.get('PASS')} FAIL={counts.get('FAIL')} "
              f"WARN={counts.get('WARN')} SKIP={counts.get('SKIP')} INFO={counts.get('INFO')}")
        unexpected = {c: f for c, f in fails.items() if c not in EXPECTED_FAILS}
        for cid in sorted(set(fails) & EXPECTED_FAILS):
            print(f"    [expected FAIL] {cid} ({len(fails[cid])} files)")
        for cid in sorted(unexpected):
            print(f"    [UNEXPECTED FAIL] {cid}: {', '.join(unexpected[cid])}")
        report.check(not unexpected, f"{family}: no fontbakery FAIL beyond the inherited set")


def main():
    missing = [f for f in SPECS if not os.path.exists(out_path(f))]
    if missing:
        print(f"Outputs missing: {missing}\nRun `uv run pipeline/build.py` first.")
        return 1
    missing_src = [s["source"] for s in SPECS.values() if not os.path.exists(src_path(s))]
    if missing_src:
        print(f"Sources missing: {sorted(set(missing_src))}")
        return 1

    report = Report()
    stage_ots(report)
    stage_scope(report)
    stage_shaping(report)
    stage_structure(report)
    stage_fontbakery(report)

    print("\n" + ("ALL CHECKS PASSED" if report.ok else "VALIDATION FAILED"))
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
