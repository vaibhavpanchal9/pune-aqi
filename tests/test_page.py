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


# ---------------------------------------------------------------- the stations (docs/decisions.md, 2026-12-23 (2))
PASHAN, NIGDI = 12238693, 12236457


def stations_in(text):
    return json.loads(re.search(r'<script type="application/json" id="stations">(.*?)</script>', text, re.S).group(1))


def words(text=None):
    """The page's text with every run of blanks and line breaks as one blank, so a sentence can be looked for."""
    return " ".join((page_text() if text is None else text).split())


def test_the_page_lists_pashan_first_then_nigdi_each_with_the_tiers_of_its_model():
    assert "/*STATIONS*/" not in page_text()
    assert stations_in(page_text()) == [{"sensor_id": PASHAN, "name": "Pashan", "tiers": 3},
                                        {"sensor_id": NIGDI, "name": "Transport Nagar-Nigdi", "tiers": 1}]
    assert '<p class="chooser" id="chooser" hidden>' in page_text() and "if (STATIONS.length > 1)" in page_text()


def test_the_page_lists_every_served_station_with_the_default_first(monkeypatch):
    import modelfile
    serve = {12236443: "models/a.json", PASHAN: "models/v2.json", 12243017: "models/b.json"}
    real = modelfile.load_model
    monkeypatch.setattr(modelfile, "live_models", lambda: {"serve": serve, "run": list(serve.values())})
    monkeypatch.setattr(modelfile, "load_model",                         # the two made-up files hold one tier each
                        lambda path=modelfile.DEFAULT_MODEL: real(path) if path == "models/v2.json" else {"tiers": [{"name": "full"}]})
    listed = stations_in(build_page.render())
    assert [(s["name"], s["tiers"]) for s in listed] == [("Pashan", 3), ("Mhada Colony", 1), ("Thergaon", 1)]


def test_for_pashan_the_page_asks_exactly_the_three_addresses_it_always_asked():
    text = page_text()
    assert 'station === STATIONS[0] ? path : path + "?sensor_id=" + station.sensor_id' in text
    assert "[forStation(ASK.health), forStation(ASK.stats), forStation(ASK.forecast)]" in text


def test_every_part_for_one_station_belongs_to_a_served_station_and_nigdis_start_hidden():
    text = page_text()
    marked = re.findall(r'<(\w+)([^>]*?)data-station="(\d+)"([^>]*)>', text)
    served = {s["sensor_id"] for s in stations_in(text)}
    assert {int(sensor) for _, _, sensor, _ in marked} == served == {PASHAN, NIGDI}
    for _, before, sensor, after in marked:                               # Pashan is shown first: only its parts start visible
        assert ("hidden" in before + after) == (int(sensor) != PASHAN)
    assert 'part.hidden = part.dataset.station !== String(station.sensor_id)' in text


def test_pashans_own_sentences_are_still_there_and_only_for_pashan():
    text = words()
    assert ('<p class="note" data-station="12238693">The live miss is larger than the test\'s because these are weeks of dirty '
            'winter air. The test covers 48 weeks, most of them with clean air.</p>') in text
    assert ('<p data-station="12238693">In the test it lost to “same as now” in the winter weeks, and in the hours that turned '
            'out worst.') in text
    assert "The model knows two things: this station's own past readings, and the clock. It has no weather." in text


def test_every_test_number_says_which_kind_it_is():
    text = words()
    assert 'const over = "over all " + thousands(test.n_served) + " scored hours";' in text      # under "In the test", twice
    assert text.count('"In the test", over, ') == 2 and "In the test before it went live" not in text
    assert "judged the mean of the six test windows: " in text and "As the mean of the six windows the range held " in text
    assert "As the mean of the six windows, the average miss was" in text      # the weather test's two numbers


# ---------------------------------------------------------------- the fixed numbers in the page's text
# Every number that can change comes from the service. These few are fixed text, and each is held to the file it comes from.
def test_the_weather_tests_numbers_are_rule_ws():
    from aqi.tools import readme_tables
    from aqi.rule_w import rule_w
    report = rule_w.REPORT.read_text(encoding="utf-8")
    _, without, with_weather, _ = readme_tables.MEAN.findall(report)[0]
    better = re.search(r"better in (\d)$", report, re.M).group(1)
    text = words()
    assert (f"the average miss was {with_weather} with the weather and {without} without it, and the weather was better in "
            f"{better} of the 6 windows") in text
    assert f"asked for {rule_w.MEAN_AT_MOST} or less and for {rule_w.BETTER_IN} windows" in text
    assert "RULE W: the weather DOES NOT GO IN" in report and "So the weather is not used." in text
    assert "The test was made at Pashan only. By the rule its answer holds for the other stations too" in text


def test_the_stations_paragraph_counts_what_rule_s_and_the_audit_found():
    from aqi.tools import readme_tables
    rows = readme_tables.stations()
    mae = sum("the MAE" in r["fails"] for r in rows)
    band = sum(any(f.startswith("the band") for f in r["fails"]) for r in rows)
    both = sum("the MAE" in r["fails"] and any(f.startswith("the band") for f in r["fails"]) for r in rows)
    passed = [r["station"] for r in rows if r["served"]]
    collected = int(re.search(r"spike/dropout.*?\((\d+) rows\)", (build_page.ROOT / "results" / "quality_report_2026-10-30.txt")
                              .read_text(encoding="utf-8"), re.S).group(1))
    assert (collected, len(rows), passed, mae, band, both) == (13, 8, ["Transport Nagar-Nigdi"], 3, 6, 2)
    assert collected - 1 - len(rows) == 4 and len(rows) - len(passed) == 7 and mae + band - both == 7
    text = words()
    for sentence in ("The service collects readings from 13 stations in the Pune area.",
                     "Four of the others have more than a quarter of their hours missing and were left out.",
                     "The remaining eight were tested in December 2026", "One passed: Transport Nagar-Nigdi.",
                     "The other seven are not shown here.", "For three of them the forecast did not beat “same as now” by enough.",
                     "For six the range did not hold what it promises.", "Two failed on both."):
        assert sentence in text


def test_nigdis_two_windows_are_rule_ss_to_one_decimal_from_the_file_itself():
    import pandas as pd
    from aqi.rule_s import rule_s
    from aqi.rule_w import rule_w
    folds = pd.read_csv(rule_s.FOLDS)
    nigdi = folds[folds["sensor"] == NIGDI].set_index("fold")
    winter, worst = nigdi.loc[rule_w.WINTER], nigdi.loc[nigdi["mae"].idxmax()]
    assert nigdi["mae"].idxmax() == 6 and winter["mae"] > winter["mae_same_as_now"]
    text = words()
    assert f"in the winter window: {winter['mae']:.1f} against {winter['mae_same_as_now']:.1f}." in text
    assert f"{worst['mae']:.1f} on average, against {worst['mae_same_as_now']:.1f} for “same as now”." in text
    pashan = re.search(r"^1\s+\S+\s+\S+\s+\d+\s+([\d.]+)\s+([\d.]+)\s", rule_w.REPORT.read_text(encoding="utf-8"), re.M)
    assert float(pashan.group(2)) > float(pashan.group(1)) and "Pashan's model lost in its winter window too." in text


def test_what_a_forecast_needs_is_what_the_code_and_nigdis_model_file_use():
    import dataset
    spec = json.loads((build_page.ROOT / "models" / f"v3_{NIGDI}.json").read_text())
    [tier] = spec["tiers"]
    lags = list(dataset.LAGS)
    assert [f for f in tier["features"] if f == "value" or f.startswith("lag_")] == ["value"] + [f"lag_{k}" for k in lags]
    text = words()
    assert 1 + len(lags) == 10 and "from ten readings of this station" in text
    assert f"and those {', '.join(map(str, lags[:-1]))} and {lags[-1]} hours earlier" in text
    assert f"A gap of up to {dataset.MAX_FILL} hours is bridged" in text
    days = sorted({(lag + dataset.HORIZON) // 24 for lag in lags if lag >= 24})          # a forecast is for 24 hours after its start
    assert days == [2, 3, 7, 8] and "on the next day, and again 2, 3, 7 and 8 days after the gap" in text


def test_the_weeks_the_range_was_cut_from_are_the_model_files():
    from datetime import datetime, timedelta
    tier = json.loads((build_page.ROOT / "models" / f"v3_{NIGDI}.json").read_text())["tiers"][0]
    last = datetime.fromisoformat(tier["trained_on"]["through"])
    first = last - timedelta(weeks=tier["band"]["calibration_weeks"]) + timedelta(hours=1)
    assert (f"the last {tier['band']['calibration_weeks']} weeks it learned from, {first.day} {first:%B} to "
            f"{last.day} {last:%B %Y}") in words()


def test_the_cost_of_the_early_saved_hours_is_the_measured_one():
    measured = (build_page.ROOT / "results" / "early_hours.txt").read_text(encoding="utf-8")
    rows = re.findall(r"^== (.+?) \(\d+\).*?^saved within 72 h of the hour\s+[\d.]+\s+[\d.]+\s+([\d.]+)\s+([\d.]+)", measured, re.S | re.M)
    assert [name for name, _, _ in rows][0] == "Pashan" and len(rows) == 3
    assert all(0.45 <= float(share) <= 0.55 for _, share, _ in rows)                  # "about half", at every station measured
    text = words()
    assert "the hourly job often saves it before all four have arrived" in text       # "often": about half of them
    assert "For about half of the hours the job has saved, the final value is a little different" in text
    assert f"(at Pashan, {float(rows[0][2]):.1f} µg/m³ on average)" in text


def test_the_link_to_the_eight_stations_points_at_a_heading_of_the_readme():
    assert '<a href="https://github.com/vaibhavpanchal9/pune-aqi#eight-more-stations">' in page_text()
    assert "\n### Eight more stations\n" in (build_page.ROOT / "README.md").read_text(encoding="utf-8")
