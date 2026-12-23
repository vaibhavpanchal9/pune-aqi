"""Tests that a push of the frontend in web/ cannot build or deploy the API.

    pytest tests/test_web_paths.py -v

Render builds and deploys the API when a push touches one of the paths under buildFilter in render.yaml. The
frontend's work goes to main stage by stage (docs/decisions.md, 2026-12-24 (3)), so no file of web/ may be one
of those paths, or be named like one.
"""

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
NOT_IN_GIT = {"node_modules", "dist", "pictures"}          # the packages, the build, the pictures of the browser look


def web_files():
    """Every file of web/ that git holds, as paths from the top of the repository."""
    found = []
    for folder, folders, files in os.walk(WEB):
        folders[:] = [name for name in folders if name not in NOT_IN_GIT]
        found += [(Path(folder) / name).relative_to(ROOT) for name in files]
    return found


def render_paths():
    """The paths under buildFilter in render.yaml: a push that touches one of them builds and deploys the API."""
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    return re.findall(r"^\s+- (\S+)", text[text.index("buildFilter"):text.index("envVars")], re.M)


def test_render_builds_the_api_for_eleven_paths_and_none_of_them_is_in_web():
    paths = render_paths()
    assert len(paths) == 11 and {"Dockerfile", ".dockerignore", "render.yaml", "models/**", "tests/test_api.py"} <= set(paths)
    assert [path for path in paths if path.startswith("web")] == []


def test_nothing_in_web_is_named_like_a_path_that_makes_render_build_the_api():
    """Read strictly: no file or folder anywhere in web/ has the name of one of Render's paths, so even a
    filter that looked at names alone would not match."""
    names = {Path(path.replace("/**", "")).name for path in render_paths()}      # Dockerfile, app.py, models, ...
    files = web_files()
    assert len(files) > 20 and "models" in names and "app.py" in names
    assert [str(file) for file in files if names & set(file.parts)] == []
