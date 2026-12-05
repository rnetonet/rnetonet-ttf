# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.67.0", "freetype-py==2.5.1", "uharfbuzz==0.53.3", "numpy"]
# ///
"""Confere a família estática `rnetonetmono-cascadia` contra a fonte variável de origem.

As comparações usam a variável com o ss19 ligado: no estático, o glifo `zero` tem de ser o
`zero.zero` da variável e vice-versa (ver `build.freeze`). Para cada um dos quatro arquivos, falha (saída diferente de zero) se:

1. o hinting não for o da Microsoft: `fpgm`, `prep` e `gasp` têm de ser byte a byte os da
   variável, e o programa de cada glifo também (com os glifos do ss19 trocados); o `cvt ` tem de
   ser o que o `varLib.mutator` (implementação antiga e separada do instanciador usado no build)
   calcula para o mesmo peso;
2. a renderização com hinting divergir: cada caractere do `cmap` é renderizado pelo FreeType no
   estático e na variável no peso de origem (o FreeType aplica `gvar` e `cvar` por conta própria,
   sem passar pelo fontTools), em vários tamanhos, em tons de cinza e em ClearType. O estático
   guarda os contornos em unidades inteiras (1/2048 em) e o FreeType interpola a variável com
   frações, então pequenas diferenças de cobertura são esperadas; nenhum pixel pode diferir mais
   que `MAX_PIXEL_DIFF` (de 255). Quando um ponto cai quase exatamente na metade de um pixel, o
   arredondamento para unidade inteira pode virar o arredondamento do hinting e deslocar uma
   borda em 1 px (diferença ~255); isso é inerente a qualquer instância estática e aceito em até
   `MAX_FLIPS` das renderizações. Um `cvt ` ou um contorno errados afetariam muito mais;
3. o shaping divergir: o HarfBuzz monta textos de amostra no estático e na variável no mesmo
   peso com ss19; glifos têm de ser os mesmos e posições a no máximo 1 unidade (1/2048 em);
   e o ss19 e o recurso `zero` têm de estar vazios no estático;
4. `cmap` ou larguras de avanço mudarem;
5. os nomes não forem exatamente os esperados (família, estilo, ID, nome completo, PostScript),
   ou se copyright, versão, designer, fabricante e licença não forem os da origem, ou se o nome
   reservado "Cascadia Code" aparecer fora do copyright e da licença;
6. peso (`usWeightClass`) e bits de estilo não forem os de um Regular/Italic/Bold/Bold Italic;
7. sobrar alguma tabela de fonte variável (`fvar`, `gvar`, `cvar`, `avar`, `HVAR`, `STAT`) ou a
   `DSIG`.

Uso:
    uv run pipeline/cascadia/validate.py
"""

from __future__ import annotations

import pathlib
import sys
import warnings

import freetype as ft
import numpy as np
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib import mutator

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build import EMPTIED_FEATURES, KEPT_NAMES, Cut, cuts, frozen_swaps, gsub_features

PPEMS = (11, 13, 15, 16, 17, 18, 20, 21, 22, 24, 28)
MODES = {
    "cinza": (ft.FT_LOAD_TARGET_NORMAL, ft.FT_RENDER_MODE_NORMAL),
    "cleartype": (ft.FT_LOAD_TARGET_LCD, ft.FT_RENDER_MODE_LCD),
}
MAX_PIXEL_DIFF = 64  # de 255: diferença de cobertura aceita sem contar como divergência
MAX_FLIPS = 0.001  # fração máxima de renderizações (glifo × tamanho × modo) acima disso
SAMPLES = (
    "EM_CURSO = status; if (x >= 10) return -1;",
    "Hamburgefonstiv 0O1lI {}[]() #include <ab> -> => != === <= >= ::",
    "ação, coração, não; Ünïcödé: ŀl ĳ ǆ ẞ ç ã õ é ê í ó ô ú",
)
VAR_TABLES = ("fvar", "gvar", "cvar", "avar", "HVAR", "MVAR", "STAT", "DSIG")


def bitmap(face: ft.Face, gid: int, mode: str) -> tuple[int, int, np.ndarray]:
    load, render = MODES[mode]
    face.load_glyph(gid, ft.FT_LOAD_NO_AUTOHINT | load)
    face.glyph.render(render)
    b = face.glyph.bitmap
    a = (
        np.array(b.buffer, dtype=int).reshape(b.rows, b.pitch)[:, : b.width]
        if b.rows
        else np.zeros((0, 0), int)
    )
    return (
        face.glyph.bitmap_left * (3 if mode == "cleartype" else 1),
        face.glyph.bitmap_top,
        a,
    )


def max_diff(a: tuple[int, int, np.ndarray], b: tuple[int, int, np.ndarray]) -> int:
    """Maior diferença de pixel entre dois bitmaps, alinhados numa tela comum."""
    (ax, ay, aa), (bx, by, ba) = a, b
    left, top = min(ax, bx), max(ay, by)
    right = max(ax + aa.shape[1], bx + ba.shape[1])
    bottom = min(ay - aa.shape[0], by - ba.shape[0])
    canvas = np.zeros((2, top - bottom, right - left), int)
    for i, (x, y, arr) in enumerate(((ax, ay, aa), (bx, by, ba))):
        canvas[
            i, top - y : top - y + arr.shape[0], x - left : x - left + arr.shape[1]
        ] = arr
    return int(np.abs(canvas[0] - canvas[1]).max()) if canvas.size else 0


def render_problems(cut: Cut, pairs: list[tuple[int, int, int]]) -> list[str]:
    """`pairs`: (código, glifo no estático, glifo correspondente na variável)."""
    static = ft.Face(str(cut.output))
    var = ft.Face(str(cut.source))
    var.set_var_design_coords((cut.source_wght,))
    total, flips = 0, []
    for ppem in PPEMS:
        static.set_pixel_sizes(0, ppem)
        var.set_pixel_sizes(0, ppem)
        for mode in MODES:
            for char, sgid, vgid in pairs:
                total += 1
                if (
                    max_diff(bitmap(static, sgid, mode), bitmap(var, vgid, mode))
                    > MAX_PIXEL_DIFF
                ):
                    flips.append(f"U+{char:04X}@{ppem}px/{mode}")
    if len(flips) > MAX_FLIPS * total:
        return [
            f"renderização: {len(flips)} de {total} divergem da variável (ex.: {', '.join(flips[:5])})"
        ]
    return (
        [
            f"(info) {len(flips)} de {total} renderizações com borda arredondada para o outro pixel: {', '.join(flips)}"
        ]
        if flips
        else []
    )


def shape(
    path: pathlib.Path, text: str, wght: int | None
) -> list[tuple[str, int, int, int]]:
    face = hb.Face(path.read_bytes())
    font = hb.Font(face)
    if wght is not None:
        font.set_variations({"wght": wght})
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"ss19": True} if wght is not None else {})
    order = TTFont(path).getGlyphOrder()
    return [
        (order[i.codepoint], p.x_advance, p.x_offset, p.y_offset)
        for i, p in zip(buf.glyph_infos, buf.glyph_positions, strict=True)
    ]


def shaping_problems(cut: Cut, swaps: dict[str, str]) -> list[str]:
    problems = []
    for text in SAMPLES:
        a, b = shape(cut.output, text, None), shape(cut.source, text, cut.source_wght)
        if [swaps.get(g[0], g[0]) for g in a] != [g[0] for g in b]:
            problems.append(f"shaping: glifos diferentes em {text[:20]!r}")
        elif (
            max(
                (
                    max(abs(x - y) for x, y in zip(ga[1:], gb[1:], strict=True))
                    for ga, gb in zip(a, b, strict=True)
                ),
                default=0,
            )
            > 1
        ):
            problems.append(f"shaping: posições a mais de 1 unidade em {text[:20]!r}")
    return problems


def check(cut: Cut) -> list[str]:
    src, out = TTFont(cut.source), TTFont(cut.output)
    problems = [f"tabela {t!r} ainda presente" for t in VAR_TABLES if t in out]
    for tag in ("fpgm", "prep", "gasp"):
        if src.getTableData(tag) != out.getTableData(tag):
            problems.append(f"tabela {tag!r} diferente da variável")
    swaps = frozen_swaps(src)
    swaps |= {b: a for a, b in swaps.items()}
    if not swaps:
        problems.append("ss19 não encontrado na origem")

    def program(glyph: object) -> bytes:
        return glyph.program.getBytecode() if hasattr(glyph, "program") else b""

    with (
        warnings.catch_warnings()
    ):  # o mutator é antigo de propósito: é a segunda opinião
        warnings.simplefilter("ignore", UserWarning)
        expected = mutator.instantiateVariableFont(
            TTFont(cut.source), {"wght": cut.source_wght}
        )
    if list(expected["cvt "].values) != list(out["cvt "].values):
        problems.append("cvt diferente do calculado pelo mutator")

    sg, og = src["glyf"], out["glyf"]
    bad = [
        n for n in src.getGlyphOrder() if program(sg[n]) != program(og[swaps.get(n, n)])
    ]
    if bad:
        problems.append(f"{len(bad)} glifos com instruções diferentes (ex.: {bad[:3]})")
    if src["cmap"].getBestCmap() != out["cmap"].getBestCmap():
        problems.append("cmap diferente")
    if {w for w, _ in src["hmtx"].metrics.values()} != {
        w for w, _ in out["hmtx"].metrics.values()
    }:
        problems.append("larguras de avanço diferentes")
    if any(f.LookupListIndex for f in gsub_features(out, EMPTIED_FEATURES)):
        problems.append(f"{EMPTIED_FEATURES} não estão vazios")
    if src.getGlyphOrder() != out.getGlyphOrder():
        problems.append("ordem dos glifos mudou")

    name = out["name"]
    want = {
        1: cut.family,
        2: cut.style,
        3: f"{(src['name'].getDebugName(5) or '').removeprefix('Version ').split(';')[0]};{cut.ps_name}",
        4: cut.family if cut.style == "Regular" else f"{cut.family} {cut.style}",
        6: cut.ps_name,
    }
    for nid, text in want.items():
        if name.getDebugName(nid) != text:
            problems.append(
                f"nameID {nid}: {name.getDebugName(nid)!r}, esperado {text!r}"
            )
    for nid in KEPT_NAMES:
        if name.getDebugName(nid) != src["name"].getDebugName(nid):
            problems.append(f"nameID {nid} mudou")
    for record in name.names:
        if (
            record.nameID not in (0, 13, 14)
            and "cascadia code" in record.toUnicode().lower()
        ):
            problems.append(
                f"nameID {record.nameID} usa o nome reservado: {record.toUnicode()!r}"
            )
    if any(r.nameID == 7 for r in name.names):
        problems.append("marca registrada (nameID 7) ainda presente")

    os2, fs = out["OS/2"], out["OS/2"].fsSelection
    if os2.usWeightClass != (700 if cut.bold else 400):
        problems.append(f"usWeightClass {os2.usWeightClass}")
    if (
        bool(fs & 1) != cut.italic
        or bool(fs & 32) != cut.bold
        or bool(fs & 64) != (not cut.bold and not cut.italic)
    ):
        problems.append(f"fsSelection {fs:#x}")
    if out["head"].macStyle != (1 if cut.bold else 0) | (2 if cut.italic else 0):
        problems.append(f"macStyle {out['head'].macStyle}")
    for k in ("created", "modified", "unitsPerEm", "flags"):
        if getattr(src["head"], k) != getattr(out["head"], k):
            problems.append(f"head.{k} mudou")

    problems += shaping_problems(cut, swaps)
    order = out.getGlyphOrder()
    pairs = [
        (c, order.index(n), order.index(swaps.get(n, n)))
        for c, n in sorted(out["cmap"].getBestCmap().items())
    ]
    problems += render_problems(cut, pairs)
    return problems


def main() -> int:
    failed = False
    for cut in cuts():
        notes = check(cut)
        problems = [p for p in notes if not p.startswith("(info)")]
        print(
            f"[{'OK' if not problems else 'FALHOU'}] {cut.output.name} (wght {cut.source_wght})"
            + "".join(f"\n       - {p}" for p in notes)
        )
        failed |= bool(problems)
    print("VALIDAÇÃO FALHOU" if failed else "TUDO CONFERE")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
