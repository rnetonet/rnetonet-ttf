# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.67.0"]
# ///
"""Gera o `rnetonetmono-one`: os oito TTFs do Intel One Mono, renomeados.

    sources/intel/IntelOneMono-<Estilo>.ttf  ->  rnetonetmono-one/rnetonetmono-one-<Estilo>.ttf

Estilos: Light, Regular, Medium e Bold, cada um com itálico, como no original.

Só um rebranding. Em cada registro da tabela `name`, "Intel One Mono" e "IntelOneMono"
viram "rnetonetmono-one" (família, estilo, nome completo, nome PostScript, ID único,
família tipográfica). Copyright (0), licença (13) e URL da licença (14) ficam como estão, como a
OFL exige. A tabela `DSIG` sai: a assinatura digital da Intel deixa de valer assim que qualquer
byte muda, e uma assinatura inválida é pior do que nenhuma.

Contornos, hinting (VTT, feito à mão pela Intel), ligaduras, métricas, pesos e bits de estilo
ficam byte a byte iguais; `validate.py` confere. O build é reprodutível: as datas do `head`
são as do original.

A licença reserva o nome "Intel" (Reserved Font Name): nenhum nome da fonte pode mantê-lo, nem
como parte de outra palavra (por isso "-one", e não "-intelone").

Uso:
    uv run pipeline/intel/build.py
"""

from __future__ import annotations

import pathlib
import sys

from fontTools.ttLib import TTFont

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC_DIR = REPO / "sources" / "intel"
FAMILY = "rnetonetmono-one"
OUT_DIR = REPO / FAMILY
UPSTREAM_FAMILY, UPSTREAM_PS = "Intel One Mono", "IntelOneMono"
STYLES = (
    "Light",
    "LightItalic",
    "Regular",
    "Italic",
    "Medium",
    "MediumItalic",
    "Bold",
    "BoldItalic",
)
KEPT_NAMES = (0, 13, 14)  # copyright, licença, URL da licença


def source_path(style: str) -> pathlib.Path:
    return SRC_DIR / f"{UPSTREAM_PS}-{style}.ttf"


def output_path(style: str) -> pathlib.Path:
    return OUT_DIR / f"{FAMILY}-{style}.ttf"


def renamed(text: str) -> str:
    return text.replace(UPSTREAM_FAMILY, FAMILY).replace(UPSTREAM_PS, FAMILY)


def rebrand(font: TTFont) -> None:
    for record in font["name"].names:
        if record.nameID not in KEPT_NAMES:
            text = record.toUnicode()
            if renamed(text) != text:
                record.string = renamed(text)
    if "DSIG" in font:
        del font["DSIG"]


def main() -> int:
    OUT_DIR.mkdir(exist_ok=True)
    for style in STYLES:
        src = source_path(style)
        if not src.exists():
            sys.exit(f"falta {src}; rode `uv run pipeline/intel/update_sources.py`")
        font = TTFont(
            src, recalcTimestamp=False
        )  # datas do original: build reprodutível
        rebrand(font)
        font.save(output_path(style))
        print(
            f"{src.name:<30} -> {FAMILY}/{output_path(style).name}  ({font['name'].getDebugName(4)})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
