# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.67.0"]
# ///
"""Confere o `rnetonetmono-one` gerado contra o Intel One Mono de origem.

Para cada um dos oito arquivos, falha (saída diferente de zero) se:

1. alguma tabela além de `name`, `head` e `DSIG` não for byte a byte igual à do original:
   contornos e hinting (`glyf`, `loca`, `fpgm`, `prep`, `cvt `, `gasp`), ligaduras e layout
   (`GSUB`, `GPOS`, `GDEF`), métricas, `OS/2`, `cmap`, `post`...;
2. no `head` mudar algo além do checksum (recalculado ao salvar); as datas são as do original;
3. a `DSIG` continuar na fonte;
4. algum registro de nome não for exatamente o do original com "Intel One Mono" e
   "IntelOneMono" trocados por "rnetonetmono-one", ou se os registros 0, 13 e 14 (copyright e
   licença) mudarem;
5. "Intel" (nome reservado pela licença) aparecer em algum nome fora do copyright e da licença,
   ou se família, nome completo e nome PostScript não começarem por "rnetonetmono-one".

Uso:
    uv run pipeline/intel/validate.py
"""

from __future__ import annotations

import pathlib
import sys

from fontTools.ttLib import TTFont

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build import FAMILY, KEPT_NAMES, STYLES, output_path, renamed, source_path


def records(font: TTFont) -> dict[tuple[int, int, int, int], str]:
    return {
        (r.platformID, r.platEncID, r.langID, r.nameID): r.toUnicode()
        for r in font["name"].names
    }


def check(style: str) -> list[str]:
    src, out = TTFont(source_path(style)), TTFont(output_path(style))
    problems = []

    for tag in sorted(
        (set(src.reader.keys()) | set(out.reader.keys())) - {"name", "head", "DSIG"}
    ):
        if (
            tag not in src.reader
            or tag not in out.reader
            or src.reader[tag] != out.reader[tag]
        ):
            problems.append(f"tabela {tag!r} diferente")
    a, b = src["head"], out["head"]
    problems += [
        f"head.{k} diferente"
        for k in vars(a)
        if k not in ("checkSumAdjustment", "tableTag")
        and getattr(a, k) != getattr(b, k)
    ]
    if "DSIG" in out.reader:
        problems.append("DSIG ainda presente")

    want = {
        k: (v if k[3] in KEPT_NAMES else renamed(v)) for k, v in records(src).items()
    }
    got = records(out)
    if want != got:
        for key in sorted(set(want) | set(got)):
            if want.get(key) != got.get(key):
                problems.append(
                    f"nameID {key[3]} {key[:3]}: {got.get(key)!r}, esperado {want.get(key)!r}"
                )
    for key, text in got.items():
        if key[3] not in KEPT_NAMES and "intel" in text.lower():
            problems.append(f"nameID {key[3]} ainda cita Intel: {text!r}")
    for nid in (1, 4, 6):
        if not (out["name"].getDebugName(nid) or "").startswith(FAMILY):
            problems.append(
                f"nameID {nid} não começa por {FAMILY}: {out['name'].getDebugName(nid)!r}"
            )
    return problems


def main() -> int:
    failed = False
    for style in STYLES:
        problems = check(style)
        print(
            f"[{'OK' if not problems else 'FALHOU'}] {output_path(style).name}"
            + "".join(f"\n       - {p}" for p in problems)
        )
        failed |= bool(problems)
    print("VALIDAÇÃO FALHOU" if failed else "TUDO CONFERE")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
