# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Copia os TTFs atuais do Intel One Mono para `sources/intel/`.

Resolve a ponta do branch `main` de github.com/intel/intel-one-mono com `git ls-remote` (sem
token) e baixa, byte a byte, desse commit exato os oito `fonts/intel-one-mono-ttf/*.ttf` e o
`OFL.txt`. Depois reescreve `sources/intel/SOURCES.md` com o commit e o SHA-256 de cada arquivo.

Uso:
    uv run pipeline/intel/update_sources.py           # main como está agora
    uv run pipeline/intel/update_sources.py <commit>  # um commit específico
"""

from __future__ import annotations

import hashlib
import pathlib
import re
import subprocess
import sys
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
SRC_DIR = REPO / "sources" / "intel"
UPSTREAM = "https://github.com/intel/intel-one-mono"
RAW = "https://raw.githubusercontent.com/intel/intel-one-mono"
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
FILES = {
    f"IntelOneMono-{s}.ttf": f"fonts/intel-one-mono-ttf/IntelOneMono-{s}.ttf"
    for s in STYLES
}
FILES["OFL.txt"] = "OFL.txt"


def main_commit() -> str:
    out = subprocess.run(
        ["git", "ls-remote", UPSTREAM, "refs/heads/main"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return out.split()[0]


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as response:
        return response.read()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_sources(commit: str, files: dict[str, bytes]) -> bool:
    """Grava os arquivos e o SOURCES.md; devolve True se algo mudou."""
    SRC_DIR.mkdir(exist_ok=True)
    changed = any(
        not (SRC_DIR / n).exists() or (SRC_DIR / n).read_bytes() != d
        for n, d in files.items()
    )
    for name, data in files.items():
        (SRC_DIR / name).write_bytes(data)
    rows = "\n".join(
        f"| `{name}` | `{FILES[name]}` | `{sha(data)}` |"
        for name, data in files.items()
    )
    (SRC_DIR / "SOURCES.md").write_text(
        "# Fontes de origem\n\n"
        f"Intel One Mono, copiado byte a byte de {UPSTREAM} no commit `{commit}`.\n"
        "Atualizado por `pipeline/intel/update_sources.py`; não edite à mão.\n\n"
        "| Arquivo | Caminho no original | SHA-256 |\n|---|---|---|\n" + rows + "\n",
        encoding="utf-8",
    )
    return changed


def main() -> int:
    commit = sys.argv[1] if len(sys.argv) > 1 else main_commit()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        sys.exit(f"não é um hash de commit completo: {commit}")
    files = {name: fetch(f"{RAW}/{commit}/{path}") for name, path in FILES.items()}
    changed = write_sources(commit, files)
    print(
        f"sources/intel/ agora tem o Intel One Mono em {commit}"
        if changed
        else "sources/intel/ já está atualizado"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
