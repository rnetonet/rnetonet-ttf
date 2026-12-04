# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Fetch the current JetBrains Mono static fonts into `sources/`.

Resolves the head of github.com/JetBrains/JetBrainsMono `master` with `git ls-remote` (no API
token needed) and downloads, byte for byte, from that exact commit:

    fonts/ttf/JetBrainsMono-Light.ttf        fonts/ttf/JetBrainsMono-LightItalic.ttf
    fonts/ttf/JetBrainsMono-Regular.ttf      fonts/ttf/JetBrainsMono-Italic.ttf
    OFL.txt

then rewrites `sources/SOURCES.md` with the commit and the SHA-256 of each file.

Usage:
    uv run pipeline/update_sources.py           # master as it is now
    uv run pipeline/update_sources.py <commit>  # a specific commit
"""

from __future__ import annotations

import hashlib
import os
import pathlib
import re
import subprocess
import sys
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO, "sources")
UPSTREAM = "https://github.com/JetBrains/JetBrainsMono"
RAW = "https://raw.githubusercontent.com/JetBrains/JetBrainsMono"
FILES = {
    "JetBrainsMono-Light.ttf": "fonts/ttf/JetBrainsMono-Light.ttf",
    "JetBrainsMono-LightItalic.ttf": "fonts/ttf/JetBrainsMono-LightItalic.ttf",
    "JetBrainsMono-Regular.ttf": "fonts/ttf/JetBrainsMono-Regular.ttf",
    "JetBrainsMono-Italic.ttf": "fonts/ttf/JetBrainsMono-Italic.ttf",
    "OFL.txt": "OFL.txt",
}


def master_commit() -> str:
    out = subprocess.run(
        ["git", "ls-remote", UPSTREAM, "refs/heads/master"],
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


def main() -> int:
    commit = sys.argv[1] if len(sys.argv) > 1 else master_commit()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        sys.exit(f"not a full commit hash: {commit}")

    files = {name: fetch(f"{RAW}/{commit}/{path}") for name, path in FILES.items()}
    os.makedirs(SRC_DIR, exist_ok=True)
    unchanged = all(
        os.path.exists(os.path.join(SRC_DIR, name))
        and sha(pathlib.Path(SRC_DIR, name).read_bytes()) == sha(data)
        for name, data in files.items()
    )
    for name, data in files.items():
        with open(os.path.join(SRC_DIR, name), "wb") as handle:
            handle.write(data)
    rows = "\n".join(
        f"| `{name}` | `{FILES[name]}` | `{sha(data)}` |"
        for name, data in files.items()
    )
    with open(os.path.join(SRC_DIR, "SOURCES.md"), "w", encoding="utf-8") as handle:
        handle.write(
            "# Upstream sources\n\n"
            f"JetBrains Mono, copied byte for byte from {UPSTREAM} at commit `{commit}`.\n"
            "Refreshed by `pipeline/update_sources.py`; do not edit by hand.\n\n"
            "| File | Upstream path | SHA-256 |\n|---|---|---|\n" + rows + "\n"
        )
    print(
        "sources/ already up to date"
        if unchanged
        else f"sources/ now holds JetBrains Mono at {commit}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
