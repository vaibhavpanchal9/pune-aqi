"""Tests for the check of the weather values. Made-up tables, no files.

    pytest tests/test_weather_quality.py -v
"""

import numpy as np
import pandas as pd
import pytest

import weather
from aqi.rule_w import weather_quality as wq


@pytest.fixture
def table():
    """Three days that look like weather: warmest at 09:00 UTC, everything moving, nothing impossible."""
    hours = pd.date_range("2026-01-10", periods=72, freq="h", tz="UTC", name="valid_utc")
    warm = 25 + 5 * np.cos(2 * np.pi * (hours.hour - 9) / 24) + np.arange(72) / 1000
    one = {"temperature_2m": warm, "relative_humidity_2m": 90 - warm, "precipitation": 0.0, "cloud_cover": 100.0,
           "surface_pressure": 900 + warm, "wind_speed_10m": warm / 3, "wind_direction_10m": warm * 5}
    return pd.DataFrame({f"{v}_previous_day{d}": one[v] for d in weather.DAYS for v in weather.VARIABLES}, index=hours)


def test_good_weather_has_no_impossible_value(table):
    assert wq.impossible(wq.one_day(table, 1)).empty


@pytest.mark.parametrize("variable, value", [
    ("cloud_cover", 101), ("cloud_cover", -1), ("relative_humidity_2m", 100.5), ("precipitation", -0.1),
    ("wind_speed_10m", -2), ("wind_direction_10m", 361)])
def test_an_impossible_value_is_listed_with_its_hour(table, variable, value):
    table.loc[table.index[7], f"{variable}_previous_day1"] = value
    odd = wq.impossible(wq.one_day(table, 1))
    assert odd.values.tolist() == [[table.index[7], variable, value]]
    assert wq.impossible(wq.one_day(table, 2)).empty


def test_the_limits_themselves_are_possible(table):
    table.iloc[0, table.columns.get_loc("cloud_cover_previous_day1")] = 0
    table.iloc[1, table.columns.get_loc("wind_direction_10m_previous_day1")] = 360
    assert wq.impossible(wq.one_day(table, 1)).empty


def test_a_stuck_stretch_is_counted_in_hours():
    assert wq.longest_still(pd.Series([1, 2, 2, 2, 3, 2])) == 3
    assert wq.longest_still(pd.Series([1, 2, 3])) == 1
    assert wq.longest_still(pd.DataFrame({"a": [1, 1, 1], "b": [1, 1, 2]})) == 2     # still only if all stand still


def test_the_report_shows_a_clock_that_is_off(table):
    assert "Hottest hour of the day on average 09:00 UTC = 14:30 in India" in wq.report(table, "x")
    late = table.set_axis(table.index + pd.Timedelta("6h"))
    assert "Hottest hour of the day on average 15:00 UTC = 20:30 in India" in wq.report(late, "x")


def test_the_report_counts_empty_values_and_hours_that_are_not_there(table):
    table.iloc[5, 0] = np.nan
    text = wq.report(table.drop(table.index[[20, 21]]), "x")
    assert "empty values 1, hours twice 0, hours not there 2" in text


def test_the_report_names_the_file_it_is_about_and_changes_nothing(table):
    before = table.copy()
    assert "sha256 abc123" in wq.report(table, "abc123")
    pd.testing.assert_frame_equal(table, before)


# ------------------------------------------------------------------ the eight stations' tables
def test_every_station_table_gets_pashans_checks_and_a_line_in_the_overview(table):
    other = table.copy()
    other.iloc[3, other.columns.get_loc("relative_humidity_2m_previous_day1")] = 101.0
    text = wq.stations_report({1: ("One", table, "sha-one"), 2: ("Two", other, "sha-two")})
    assert text.count("== A. Empty values, hours twice, hours not there") == 2
    assert "######## One (1)" in text and "data/weather_gfs_2.csv, sha256 sha-two" in text
    overview = text.split("== Overview")[1].split("########")[0]
    assert [line.split()[0] for line in overview.splitlines()[3:5]] == ["One", "Two"]
    assert wq.summary_row("Two", other)["impossible, day1"] == 1 and wq.summary_row("One", table)["impossible, day1"] == 0


def test_the_stations_report_is_written_once(table, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(wq, "STATIONS", {1: "One"})
    monkeypatch.setattr(wq, "STATION_RESULT", tmp_path / "station_weather_quality.txt")
    monkeypatch.setattr(wq.station_weather, "table_of", lambda sensor: tmp_path / "table.csv")
    monkeypatch.setattr(wq.frozen, "check", lambda path: "made-up sha256")
    table.to_csv(tmp_path / "table.csv", date_format="%Y-%m-%dT%H:%M:%SZ")
    assert wq.main(["--stations"]) == 0
    before = wq.STATION_RESULT.read_bytes()
    assert wq.main(["--stations"]) == 1
    assert "written once" in capsys.readouterr().out and wq.STATION_RESULT.read_bytes() == before


def test_a_station_table_that_is_not_frozen_is_not_checked(table, tmp_path, monkeypatch):
    monkeypatch.setattr(wq, "STATION_RESULT", tmp_path / "station_weather_quality.txt")
    def refuse(path):
        raise wq.frozen.NotFrozen("not frozen")
    monkeypatch.setattr(wq.frozen, "check", refuse)
    assert wq.main(["--stations"]) == 1
    assert not wq.STATION_RESULT.exists()


def test_pashans_report_is_still_the_one_in_results():
    """Both files are in git: the split into heading and checks changed nothing for Pashan."""
    text = wq.report(weather.load(), weather.fingerprint(weather.TABLE))
    assert text == wq.RESULT.read_text(encoding="utf-8")
