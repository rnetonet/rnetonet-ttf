# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Copia o Cascadia Mono variável mais recente para `sources/cascadia/`.

Acha a maior tag `vAAMM.DD` de github.com/microsoft/cascadia-code com `git ls-remote` (sem
token), baixa o zip desse release e copia byte a byte as duas fontes variáveis usadas no build,
mais a licença da árvore da mesma tag:

    ttf/CascadiaMono.ttf    ttf/CascadiaMonoItalic.ttf    LICENSE

Usa as variáveis, não as estáticas do zip: as estáticas são hintadas com ttfautohint, e as
variáveis trazem o hinting VTT da Microsoft. Reescreve `sources/cascadia/SOURCES.md` com a versão
e o SHA-256 de cada arquivo.

Uso:
    uv run pipeline/cascadia/update_sources.py            # release mais recente
    uv run pipeline/cascadia/update_sources.py v2407.24   # uma tag específica
"""

from __future__ import annotations

import hashlib
import io
import pathlib
import re
import subprocess
import sys
import urllib.request
import zipfile

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC_DIR = REPO / "sources" / "cascadia"
UPSTREAM = "https://github.com/microsoft/cascadia-code"
FONTS = ("CascadiaMono.ttf", "CascadiaMonoItalic.ttf")
TAG = re.compile(r"^v(\d+)\.(\d+)$")


def latest_tag() -> str:
    out = subprocess.run(
        ["git", "ls-remote", "--tags", "--refs", UPSTREAM],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    tags = [line.rsplit("/", 1)[1] for line in out.splitlines()]
    releases = [t for t in tags if TAG.match(t)]
    return max(releases, key=lambda t: tuple(int(n) for n in TAG.match(t).groups()))  # type: ignore[union-attr]


def current_tag() -> str | None:
    path = SRC_DIR / "SOURCES.md"
    if not path.exists():
        return None
    match = re.search(r"Cascadia (v\d+\.\d+)", path.read_text(encoding="utf-8"))
    return match.group(1) if match else None


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=600) as response:
        return response.read()


def main() -> int:
    tag = sys.argv[1] if len(sys.argv) > 1 else latest_tag()
    if not TAG.match(tag):
        sys.exit(f"não é uma tag de release: {tag}")
    if tag == current_tag() and all((SRC_DIR / f).exists() for f in FONTS):
        print(f"sources/cascadia/ já tem o Cascadia {tag}: já está atualizado")
        return 0

    archive = zipfile.ZipFile(
        io.BytesIO(
            fetch(f"{UPSTREAM}/releases/download/{tag}/CascadiaCode-{tag[1:]}.zip")
        )
    )
    files = {name: archive.read(f"ttf/{name}") for name in FONTS}
    files["LICENSE"] = fetch(
        f"https://raw.githubusercontent.com/microsoft/cascadia-code/{tag}/LICENSE"
    )

    SRC_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, data in files.items():
        (SRC_DIR / name).write_bytes(data)
        rows.append(f"| `{name}` | `{hashlib.sha256(data).hexdigest()}` |")
    (SRC_DIR / "SOURCES.md").write_text(
        f"# Fontes de origem\n\nCascadia {tag}, copiado byte a byte de {UPSTREAM}/releases/tag/{tag}\n"
        f"(`CascadiaCode-{tag[1:]}.zip`, pasta `ttf/`) e da árvore da tag (`LICENSE`).\n"
        "Atualizado por `pipeline/cascadia/update_sources.py`; não edite à mão.\n\n"
        "| Arquivo | SHA-256 |\n|---|---|\n" + "\n".join(rows) + "\n",
        encoding="utf-8",
    )
    print(f"sources/cascadia/ agora tem o Cascadia {tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
