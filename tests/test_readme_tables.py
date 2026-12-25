"""Tests for the README's section on December 2026: the README, results/readme_tables.md and the result
files say the same.

    pytest tests/test_readme_tables.py -v

The files read here are all in git: the README, the results of rule W and rule S, and Nigdi's model file.
Two tests at the end change a copy of a result file to see the script stop.
"""

import json
import re

import pandas as pd
import pytest

from aqi import frozen
from aqi.rule_s import rule_s
from aqi.rule_w import rule_w
from aqi.tools import readme_tables

W, S, N = readme_tables.tables().values()            # the weather test, the eight stations, the station that passes


def section():
    """The README's section on December 2026, from its heading to the next one of the same level."""
    text = readme_tables.README.read_text(encoding="utf-8")
    start = text.index("## December 2026")
    return text[start:text.index("\n## ", start + 1)]


def rows_of(table):
    """A Markdown table as a list of rows, each a list of cells, without the head and the rule under it."""
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in table.splitlines()[2:]]


def numbers_in(text):
    return {float(n) for n in re.findall(r"\d+\.\d+", text)}


# ------------------------------------------------------------------ the three agree
def test_the_tables_file_is_what_the_result_files_give():
    assert readme_tables.TABLES.read_text(encoding="utf-8") == readme_tables.render()


def test_the_readme_holds_every_table_exactly_as_the_script_writes_it():
    assert readme_tables.missing_from_readme() == []
    assert all(table in section() for table in (W, S, N))


def test_check_tells_a_stale_file_and_a_stale_readme_from_fresh_ones(tmp_path, monkeypatch, capsys):
    assert readme_tables.main(["--check"]) == 0
    assert "holds every table as written" in capsys.readouterr().out

    stale = tmp_path / "readme_tables.md"
    stale.write_text(readme_tables.render().replace("8.906", "8.806"), encoding="utf-8")
    monkeypatch.setattr(readme_tables, "TABLES", stale)
    assert readme_tables.main(["--check"]) == 1
    assert "NOT what the result files give" in capsys.readouterr().out
    assert "8.806" in stale.read_text(encoding="utf-8")                      # --check changes nothing

    monkeypatch.undo()
    edited = tmp_path / "README.md"
    edited.write_text(readme_tables.README.read_text(encoding="utf-8").replace("| 15.092 |", "| 15.0 |"), encoding="utf-8")
    monkeypatch.setattr(readme_tables, "README", edited)
    assert readme_tables.main(["--check"]) == 1
    assert "does NOT hold: The eight stations" in capsys.readouterr().out


def test_every_number_with_a_decimal_point_in_the_section_is_in_a_result_file():
    """No number in the README unless a script wrote it into results/: here, for every decimal of the section."""
    written = numbers_in(rule_w.REPORT.read_text(encoding="utf-8")) | numbers_in(rule_s.REPORT.read_text(encoding="utf-8")) \
        | numbers_in(readme_tables.TABLES.read_text(encoding="utf-8"))
    in_readme = numbers_in(section().replace("CC BY 4.0", ""))                # a licence's name is not a result
    assert len(in_readme) > 60 and in_readme - written == set()


# ------------------------------------------------------------------ the weather test
def test_the_weather_table_is_rule_ws_six_windows_and_their_mean():
    report = rule_w.REPORT.read_text(encoding="utf-8")
    rows = rows_of(W)
    assert len(rows) == 7 and rows[0][0].endswith("the winter window") and rows[-1][0] == "**Mean of the six windows**"
    assert f"mean of the windows: same as now {rows[-1][2]}, v2 {rows[-1][3]}, with weather {rows[-1][4]} ({rows[-1][5]})" in report
    for n, row in enumerate(rows[:6], start=1):                     # every window's line, as rule W printed it
        assert re.search(rf"^{n}\s.*\s{row[1].replace(',', '')}\s+{row[2]}\s+{row[3]}\s+{row[4]}\s", report, re.M)


def test_what_the_readme_says_about_the_weather_is_what_rule_w_found():
    report, text = rule_w.REPORT.read_text(encoding="utf-8"), section()
    better = sum(float(row[4]) < float(row[3]) for row in rows_of(W)[:6])
    assert f"better in {better}" in report and f"It is better in {better} of the 6 windows" in text
    assert "RULE W: the weather DOES NOT GO IN" in report and "the weather does not go in" in text
    assert f"mean MAE at most {rule_w.MEAN_AT_MOST}" in report and f"at most {rule_w.MEAN_AT_MOST}" in text
    assert "The mean is 8.906 against 8.911" in text and "at least 4 of the 6 windows" in text


def test_the_number_of_snapshots_is_the_live_checks_own():
    check = (readme_tables.ROOT / "results" / "weather_live_check.txt").read_text(encoding="utf-8")
    used, first, last = re.search(r"^snapshots used (\d+) \((\d{4}-\d\d-\d\d)T\S+ to (\d{4}-\d\d-\d\d)T", check, re.M).groups()
    assert f"a three-day check with {used} snapshots" in " ".join(section().split())
    assert (pd.Timestamp(last) - pd.Timestamp(first)).days == 3                 # 16 to 19 December


# ------------------------------------------------------------------ the eight stations
def test_every_stations_result_in_the_table_is_rule_ss():
    said = {name: verdict for name, _, verdict in readme_tables.VERDICT.findall(rule_s.REPORT.read_text(encoding="utf-8"))}
    rows = rows_of(S)
    assert [row[0] for row in rows] == list(said) and len(rows) == 8
    for row in rows:
        assert (row[-1] == "**passes**") == (said[row[0]] == "SERVED")
        assert row[-1] == "**passes**" or row[-1].startswith("fails: ")
    assert [row[0] for row in rows if row[-1] == "**passes**"] == ["Transport Nagar-Nigdi"]


def test_what_the_readme_counts_is_what_the_table_holds():
    rows = readme_tables.stations()
    mae = sum("the MAE" in r["fails"] for r in rows)
    band = sum(any(f.startswith("the band") for f in r["fails"]) for r in rows)
    band_alone = sum(bool(r["fails"]) and all(f.startswith("the band") for f in r["fails"]) for r in rows)
    assert (8 - mae, mae, 8 - band, band, band_alone) == (5, 3, 2, 6, 4)
    text = section()
    assert "Five beat" in text and "Three do not" in text and "two pass it and six fail" in text and "Four stations" in text
    assert all(r["hours"] >= rule_s.AT_LEAST for r in rows) and "All eight have enough hours" in text


def test_the_numbers_over_all_scored_hours_are_those_in_the_stations_model_file():
    row = rows_of(N)[0]
    file = json.loads((readme_tables.ROOT / "models" / "v3_12236457.json").read_text())["tiers"][0]["walk_forward"]
    assert row[0] == "Transport Nagar-Nigdi" and int(row[1].replace(",", "")) == file["n_served"]
    assert (float(row[2]), float(row[3]), float(row[5])) == (file["persistence_served"], file["mae_served"], file["coverage_served"])


def test_the_heading_the_live_page_links_to_is_there_once():
    assert section().count("\n### Eight more stations\n") == 1


# ------------------------------------------------------------------ what stops the script
def test_a_result_file_that_is_not_the_frozen_one_stops_the_script(monkeypatch, capsys):
    def changed(path):
        raise frozen.NotFrozen(f"{path.name} is not the frozen file")
    monkeypatch.setattr(frozen, "check", changed)
    assert readme_tables.main(["--check"]) == 1
    assert capsys.readouterr().out.startswith("stopped: rule_s_folds.csv is not the frozen file")


def test_windows_that_do_not_give_rule_ss_result_stop_the_script(tmp_path, monkeypatch):
    folds = pd.read_csv(rule_s.FOLDS)
    folds.loc[folds["station"] == "Gavalinagar", "mae"] += 1.0                  # made up: one station's model is worse
    folds.to_csv(tmp_path / "rule_s_folds.csv", index=False)
    monkeypatch.setattr(rule_s, "FOLDS", tmp_path / "rule_s_folds.csv")
    monkeypatch.setattr(frozen, "check", lambda path: "made-up sha256")
    with pytest.raises(readme_tables.Stop, match="Gavalinagar"):
        readme_tables.stations()
