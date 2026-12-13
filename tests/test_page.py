"""Tests for the live page: docs/index.html is built from page/, never edited by hand.

    pytest tests/test_page.py -v

GitHub Pages serves docs/index.html as it is in the repository, so a wrong file there is a wrong page
for every visitor a few minutes after the push. Three things are pinned down here: the built page and
its sources agree, the saved copy inside the page is the three real answers kept in page/, and the
page asks the service the three addresses it is meant to ask. No database and no network.
"""

import json
import re
import shutil

import pytest

import build_page

PAGE = build_page.PAGE
SOURCES = build_page.SOURCES


def page_text():
    return PAGE.read_text(encoding="utf-8")


def test_the_live_page_is_exactly_what_its_sources_build():
    assert build_page.render().encode("utf-8") == PAGE.read_bytes(), (
        "docs/index.html and page/ disagree. Edit page/template.html, then run: python build_page.py")


def test_check_tells_an_up_to_date_page_from_a_stale_one(tmp_path, capsys):
    assert build_page.main(["--check"]) == 0
    assert "up to date" in capsys.readouterr().out

    stale = tmp_path / "index.html"
    stale.write_bytes(PAGE.read_bytes() + b"\n<!-- edited by hand -->")
    assert build_page.main(["--check", "--out", str(stale)]) == 1
    assert "NOT what page/ builds" in capsys.readouterr().out
    assert build_page.main(["--check", "--out", str(tmp_path / "missing.html")]) == 1


def test_building_writes_the_same_page_again(tmp_path):
    out = tmp_path / "index.html"
    assert build_page.main(["--out", str(out)]) == 0
    assert out.read_bytes() == PAGE.read_bytes()


def test_nothing_is_left_to_fill_in():
    text = page_text()
    assert "/*FONTS*/" not in text and "/*SAVED*/" not in text
    assert text.count("@font-face{") == len(build_page.FONTS)          # every typeface is inside the file
    assert "fonts.googleapis.com" not in text and "<link rel=\"stylesheet\"" not in text


def test_the_saved_copy_inside_the_page_is_the_three_saved_answers():
    inside = json.loads(re.search(r'<script type="application/json" id="saved-copy">(.*?)</script>',
                                  page_text(), re.S).group(1))
    kept = json.loads((SOURCES / "saved_answers.json").read_text(encoding="utf-8"))
    assert {name: inside[name] for name in ("health", "stats", "forecast")} == kept
    assert inside["saved_at"] == kept["forecast"]["generated_at"]       # the page says when the copy was taken
    assert all(row["lower"] <= row["point"] <= row["upper"] for row in kept["forecast"]["forecasts"])


def test_the_page_asks_status_stats_and_forecast_and_never_health():
    # Content blockers stop a page from asking any address that starts with onrender.com/health:
    # on its first day the page did not work in Brave because of that. /status is the same answer.
    text = page_text()
    api = re.search(r'const API = "([^"]+)"', text).group(1)
    asks = dict(re.findall(r'(\w+): "(/[a-z]+)"', re.search(r"const ASK = \{(.*?)\}", text).group(1)))
    assert api == "https://pune-aqi-api.onrender.com"
    assert asks == {"health": "/status", "stats": "/stats", "forecast": "/forecast"}


def test_a_template_without_the_place_for_the_saved_copy_is_refused(tmp_path, monkeypatch):
    shutil.copytree(SOURCES, tmp_path / "page")
    template = tmp_path / "page" / "template.html"
    template.write_text(template.read_text(encoding="utf-8").replace("/*SAVED*/", ""), encoding="utf-8")
    monkeypatch.setattr(build_page, "SOURCES", tmp_path / "page")
    with pytest.raises(ValueError, match="SAVED"):
        build_page.render()
