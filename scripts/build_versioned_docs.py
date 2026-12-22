from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD_ROOT = (ROOT / "docs" / "_build").resolve()
OUTPUT_DIR = (BUILD_ROOT / "versioned").resolve()
RELEASE_PATTERN = re.compile(r"v?\d+\.\d+\.\d+")


def _release_key(version: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in version.removeprefix("v").split("."))
    return major, minor, patch


def write_site_metadata() -> None:
    releases = [
        path.name
        for path in OUTPUT_DIR.iterdir()
        if path.is_dir()
        and (path / "index.html").is_file()
        and RELEASE_PATTERN.fullmatch(path.name)
    ]
    releases.sort(key=_release_key, reverse=True)
    versions = [
        {"version": "dev", "title": "Development (main)"},
        *[{"version": version, "title": version} for version in releases],
    ]
    (OUTPUT_DIR / "versions.json").write_text(
        json.dumps(versions, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (OUTPUT_DIR / ".nojekyll").touch()


def main() -> None:
    if BUILD_ROOT not in OUTPUT_DIR.parents:
        raise RuntimeError(
            f"Refusing to build outside the documentation output directory: {OUTPUT_DIR}"
        )
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True)

    subprocess.run(
        ["sphinx-multiversion", "docs", str(OUTPUT_DIR)],
        cwd=ROOT,
        check=True,
    )

    development_docs = OUTPUT_DIR / "main"
    if not development_docs.is_dir():
        generated = sorted(path.name for path in OUTPUT_DIR.iterdir() if path.is_dir())
        raise RuntimeError(
            "Sphinx did not build the main development documentation. "
            f"Generated versions: {generated}"
        )
    development_docs.rename(OUTPUT_DIR / "dev")
    (OUTPUT_DIR / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta http-equiv="refresh" content="0; url=dev/index.html">'
        "<title>dash-downloader documentation</title>"
        '<a href="dev/index.html">Open the development documentation</a>\n',
        encoding="utf-8",
        newline="\n",
    )
    write_site_metadata()


if __name__ == "__main__":
    main()
