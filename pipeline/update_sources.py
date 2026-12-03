# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Fetch the newest Cascadia release into `sources/`.

Finds the highest `vYYMM.DD` tag of github.com/microsoft/cascadia-code with `git ls-remote`
(no API token needed), downloads that release's zip and copies out exactly the four variable
fonts the build uses, plus the licence:

    ttf/CascadiaCode.ttf        ttf/CascadiaCodeItalic.ttf
    ttf/CascadiaMono.ttf        ttf/CascadiaMonoItalic.ttf
    LICENSE (from the tagged source tree)

and rewrites `sources/SOURCES.md` with the version and SHA-256 of each file. The files are
copied byte for byte; nothing is converted.

Usage:
    uv run pipeline/update_sources.py            # newest release
    uv run pipeline/update_sources.py v2407.24   # a specific tag

Exit status 0 with "already up to date" when `sources/` already holds that release.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import subprocess
import sys
import urllib.request
import zipfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO, "sources")
UPSTREAM = "https://github.com/microsoft/cascadia-code"
FONTS = ("CascadiaCode.ttf", "CascadiaCodeItalic.ttf", "CascadiaMono.ttf", "CascadiaMonoItalic.ttf")
TAG = re.compile(r"^v(\d+)\.(\d+)$")


def latest_tag() -> str:
    out = subprocess.run(
        ["git", "ls-remote", "--tags", "--refs", UPSTREAM], check=True, capture_output=True, text=True
    ).stdout
    tags = [line.rsplit("/", 1)[1] for line in out.splitlines()]
    releases = [t for t in tags if TAG.match(t)]
    return max(releases, key=lambda t: tuple(int(n) for n in TAG.match(t).groups()))


def current_tag() -> str | None:
    path = os.path.join(SRC_DIR, "SOURCES.md")
    if not os.path.exists(path):
        return None
    match = re.search(r"Cascadia (v\d+\.\d+)", open(path, encoding="utf-8").read())
    return match.group(1) if match else None


def fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as response:
        return response.read()


def main() -> int:
    tag = sys.argv[1] if len(sys.argv) > 1 else latest_tag()
    if not TAG.match(tag):
        sys.exit(f"not a release tag: {tag}")
    if tag == current_tag() and all(os.path.exists(os.path.join(SRC_DIR, f)) for f in FONTS):
        print(f"sources/ already holds Cascadia {tag}: already up to date")
        return 0

    archive = zipfile.ZipFile(io.BytesIO(fetch(f"{UPSTREAM}/releases/download/{tag}/CascadiaCode-{tag[1:]}.zip")))
    files = {name: archive.read(f"ttf/{name}") for name in FONTS}
    files["LICENSE"] = fetch(f"https://raw.githubusercontent.com/microsoft/cascadia-code/{tag}/LICENSE")

    os.makedirs(SRC_DIR, exist_ok=True)
    rows = []
    for name, data in files.items():
        with open(os.path.join(SRC_DIR, name), "wb") as handle:
            handle.write(data)
        rows.append(f"| `{name}` | `{hashlib.sha256(data).hexdigest()}` |")
    with open(os.path.join(SRC_DIR, "SOURCES.md"), "w", encoding="utf-8") as handle:
        handle.write(
            f"# Upstream sources\n\nCascadia {tag}, copied byte for byte from {UPSTREAM}/releases/tag/{tag}\n"
            f"(`CascadiaCode-{tag[1:]}.zip`, folder `ttf/`) and the tagged source tree (`LICENSE`).\n"
            "Refreshed by `pipeline/update_sources.py`; do not edit by hand.\n\n"
            "| File | SHA-256 |\n|---|---|\n" + "\n".join(rows) + "\n"
        )
    print(f"sources/ now holds Cascadia {tag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
