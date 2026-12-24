from __future__ import annotations

import os
import sys
from pathlib import Path

import tomllib

VERSION_SOURCE_DIR = os.environ.get("SPHINX_MULTIVERSION_SOURCEDIR")
VERSION_NAME = os.environ.get("SPHINX_MULTIVERSION_NAME")
ROOT = (
    Path(VERSION_SOURCE_DIR).resolve().parent
    if VERSION_SOURCE_DIR
    else Path(__file__).resolve().parents[1]
)
sys.path.insert(0, str(ROOT / "src"))

project_metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]

project = "dash-downloader"
author = "Ravi Sharma"
copyright = f"2026, {author}"
package_version = project_metadata["version"]
release = "dev" if VERSION_NAME == "main" or not VERSION_SOURCE_DIR else package_version
version = release

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx_multiversion",
    "sphinx_copybutton",
]

autosummary_generate = True
autodoc_typehints = "description"
autodoc_member_order = "bysource"
autodoc_inherit_docstrings = True
nitpicky = True

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]
root_doc = "index"

html_theme = "furo"
html_title = f"{project} {release}"
html_static_path = ["_static"]
html_theme_options = {
    "source_repository": "https://github.com/rakrsh/dash-downloader/",
    "source_branch": "main",
    "source_directory": "docs/",
    "top_of_page_buttons": ["view", "edit"],
    "navigation_with_keys": True,
}

if VERSION_SOURCE_DIR:
    html_css_files = ["version-switcher.css"]
    html_js_files = ["version-switcher.js"]

smv_tag_whitelist = r"^v?\d+\.\d+\.\d+$"
smv_branch_whitelist = r"^main$"
smv_released_pattern = r"^refs/tags/v?\d+\.\d+\.\d+$"
smv_latest_version = "main"
smv_outputdir_format = "{ref.name}"

nitpick_ignore = [
    ("py:class", "Path"),
    ("py:class", "pathlib.Path"),
    ("py:class", "collections.abc.Callable"),
    ("py:class", "collections.abc.Iterator"),
    ("py:class", "collections.abc.Iterable"),
    ("py:class", "collections.abc.Mapping"),
    ("py:class", "flask.blueprints.Blueprint"),
]

copybutton_prompt_text = r">>> |\.\.\. |\$ |# "
copybutton_prompt_is_regexp = True
