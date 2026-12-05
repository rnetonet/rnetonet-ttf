# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.67.0"]
# ///
"""Gera a família estática `rnetonetmono-cascadia`, a partir do Cascadia Mono variável.

Quatro arquivos (Regular, Italic, Bold, Bold Italic), instanciados da fonte variável do Cascadia
Mono em `sources/cascadia/` em pesos que a Microsoft nomeia:

    Regular = SemiLight (wght 350)      Bold = Regular (wght 400)

Os itálicos saem de `CascadiaMonoItalic.ttf` nos mesmos pesos. O zero cortado (ss19) vem ligado.

Por que a variável: o hinting dela é o VTT da Microsoft. O programa de hinting (`fpgm`, `prep`
e as instruções de cada glifo) é o mesmo em todos os pesos; só os valores de controle (`cvt `)
variam, ajustados à mão nos mestres 200, 400 e 700 e interpolados pelo `cvar`. O instanciador
do fontTools aplica o `gvar` aos contornos e o `cvar` ao `cvt `, então cada estático leva o
hinting da Microsoft no peso exato. (As estáticas do zip da Microsoft usam ttfautohint.)

Depois de instanciar, o ss19 é fixado: o Cascadia troca `zero` (zero com ponto) por `zero.zero`
(zero cortado) no ss19 e no recurso `zero`. O build troca os dois glifos de lugar (contorno,
instruções de hinting e largura juntos), então o zero cortado passa a ser o padrão em qualquer
programa, mesmo sem suporte a recursos OpenType, e tudo o que aponta para `zero` (outros recursos,
`aalt`) continua funcionando. O ss19 e o `zero` ficam vazios, já que trocariam de volta.

Fora isso, só metadados mudam:
- nomes: família (1), estilo (2), ID único (3), nome completo (4) e PostScript (6) passam a ser
  do rnetonetmono; a versão (5), o copyright (0), designer, fabricante e URLs (8, 9, 11, 12) e a
  licença (13, 14) ficam; saem a marca registrada da Microsoft (7), a família tipográfica e os
  rótulos de eixos e instâncias (16, 17, 25 e 256+ que nenhum recurso usa), que não valem
  mais num estático. A licença reserva o nome "Cascadia Code", que não aparece em nenhum nome;
- `OS/2.usWeightClass` = 400 ou 700 e os bits de estilo (`fsSelection`, `head.macStyle`), para o
  Windows agrupar os quatro arquivos como uma família Regular/Italic/Bold/Bold Italic;
- sai a `STAT` (descreve eixos que não existem mais) e a `DSIG` (deixa de valer).

`validate.py` confere tudo contra a fonte variável, inclusive a renderização com hinting.
O build é reprodutível: datas do `head` mantidas e o reempacotador do HarfBuzz desligado.

Uso:
    uv run pipeline/cascadia/build.py
"""

from __future__ import annotations

import pathlib
import sys
from dataclasses import dataclass

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC_DIR = REPO / "sources" / "cascadia"
SOURCES = {False: "CascadiaMono.ttf", True: "CascadiaMonoItalic.ttf"}  # itálico?
FAMILIES = {
    "rnetonetmono-cascadia": (350, 400)
}  # família: (peso de origem do Regular, do Bold)
FROZEN_FEATURES = ("ss19",)  # conjuntos estilísticos ligados de fábrica
EMPTIED_FEATURES = ("ss19", "zero")  # passariam a desfazer a troca
KEPT_NAMES = (0, 5, 8, 9, 11, 12, 13, 14)
FS_ITALIC, FS_BOLD, FS_REGULAR = 1 << 0, 1 << 5, 1 << 6
FEATURE_NAME_ATTRS = (
    "UINameID",
    "FeatUILabelNameID",
    "FeatUITooltipTextNameID",
    "SampleTextNameID",
    "FirstParamUILabelNameID",
)


@dataclass(frozen=True)
class Cut:
    family: str
    style: str  # "Regular", "Italic", "Bold", "Bold Italic"
    source_wght: int
    bold: bool
    italic: bool

    @property
    def source(self) -> pathlib.Path:
        return SRC_DIR / SOURCES[self.italic]

    @property
    def ps_name(self) -> str:
        return f"{self.family}-{self.style.replace(' ', '')}"

    @property
    def output(self) -> pathlib.Path:
        return REPO / self.family / f"{self.ps_name}.ttf"


def cuts() -> list[Cut]:
    out = []
    for family, (regular, bold) in FAMILIES.items():
        out += [
            Cut(family, "Regular", regular, False, False),
            Cut(family, "Italic", regular, False, True),
            Cut(family, "Bold", bold, True, False),
            Cut(family, "Bold Italic", bold, True, True),
        ]
    return out


def referenced_name_ids(font: TTFont) -> set[int]:
    ids: set[int] = set()
    for tag in ("GSUB", "GPOS"):
        if tag in font and font[tag].table.FeatureList:
            for record in font[tag].table.FeatureList.FeatureRecord:
                params = record.Feature.FeatureParams
                ids |= {
                    getattr(params, a)
                    for a in FEATURE_NAME_ATTRS
                    if params and getattr(params, a, None)
                }
    return ids


def gsub_features(font: TTFont, tags: tuple[str, ...]) -> list:
    return [
        r.Feature
        for r in font["GSUB"].table.FeatureList.FeatureRecord
        if r.FeatureTag in tags
    ]


def frozen_swaps(font: TTFont) -> dict[str, str]:
    """Pares glifo -> alternativo das substituições simples dos recursos em `FROZEN_FEATURES`."""
    lookups = font["GSUB"].table.LookupList.Lookup
    swaps: dict[str, str] = {}
    for feature in gsub_features(font, FROZEN_FEATURES):
        for index in feature.LookupListIndex:
            for sub in lookups[index].SubTable:
                sub = getattr(sub, "ExtSubTable", sub)
                if not hasattr(sub, "mapping"):
                    sys.exit(
                        f"lookup {index} não é substituição simples; não sei fixar"
                    )
                swaps.update(sub.mapping)
    return swaps


def freeze(font: TTFont) -> dict[str, str]:
    swaps = frozen_swaps(font)
    glyf, hmtx = font["glyf"], font["hmtx"]
    for a, b in swaps.items():
        glyf.glyphs[a], glyf.glyphs[b] = glyf.glyphs[b], glyf.glyphs[a]
        hmtx.metrics[a], hmtx.metrics[b] = hmtx.metrics[b], hmtx.metrics[a]
    for feature in gsub_features(font, EMPTIED_FEATURES):
        feature.LookupListIndex = []
        feature.LookupCount = 0
    return swaps


def instantiate(cut: Cut) -> TTFont:
    font = TTFont(cut.source, recalcTimestamp=False)
    font.cfg["fontTools.ttLib.tables.otBase:USE_HARFBUZZ_REPACKER"] = (
        False  # reprodutível
    )
    return instancer.instantiateVariableFont(font, {"wght": cut.source_wght})


def rebrand(font: TTFont, cut: Cut) -> None:
    name = font["name"]
    keep = set(KEPT_NAMES) | referenced_name_ids(font)
    name.names = [r for r in name.names if r.nameID in keep]
    version = (name.getDebugName(5) or "").removeprefix("Version ").split(";")[0]
    family_style = "Regular" if cut.style == "Regular" else cut.style
    for nid, text in {
        1: cut.family,
        2: family_style,
        3: f"{version};{cut.ps_name}",
        4: cut.family if cut.style == "Regular" else f"{cut.family} {cut.style}",
        6: cut.ps_name,
    }.items():
        name.setName(text, nid, 3, 1, 0x409)
        name.setName(text, nid, 1, 0, 0)

    os2 = font["OS/2"]
    os2.usWeightClass = 700 if cut.bold else 400
    fs = os2.fsSelection & ~(FS_ITALIC | FS_BOLD | FS_REGULAR)
    fs |= (FS_ITALIC if cut.italic else 0) | (FS_BOLD if cut.bold else 0)
    os2.fsSelection = fs if (cut.bold or cut.italic) else fs | FS_REGULAR
    font["head"].macStyle = (1 if cut.bold else 0) | (2 if cut.italic else 0)
    for tag in ("STAT", "DSIG"):
        if tag in font:
            del font[tag]


def main() -> int:
    for cut in cuts():
        if not cut.source.exists():
            sys.exit(
                f"falta {cut.source}; rode `uv run pipeline/cascadia/update_sources.py`"
            )
        font = instantiate(cut)
        freeze(font)
        rebrand(font, cut)
        cut.output.parent.mkdir(exist_ok=True)
        font.save(cut.output)
        print(
            f"{cut.source.name} wght {cut.source_wght:<3} -> {cut.output.relative_to(REPO)}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
