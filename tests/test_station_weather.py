"""Tests for the stations' weather: each station at its own place and in its own folder, Pashan's left alone.

    pytest tests/test_station_weather.py -v

No internet and no waiting: requests.get gives prepared answers and time.sleep only writes down how long.
"""

from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

import weather
from aqi.rule_s import station_features
from aqi.rule_s import station_weather as sw
from tests.test_weather import answer_for

MHADA, THERGAON = 12236443, 12243017
LOG = Path(__file__).resolve().parent.parent / "docs" / "decisions.md"


@pytest.fixture
def archive(monkeypatch, tmp_path):
    """Two short months; every request is written down. Pashan's folder and table are in the same tmp place."""
    calls, sleeps = [], []

    def fake_get(url, params=None, timeout=None):
        calls.append(SimpleNamespace(url=url, params=params))
        body = answer_for(params["start_date"], params["end_date"])
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: body)

    monkeypatch.setattr(weather.requests, "get", fake_get)
    monkeypatch.setattr(weather.time, "sleep", sleeps.append)
    monkeypatch.setattr(weather, "DATA", tmp_path)
    monkeypatch.setattr(weather, "MONTHS", tmp_path / "weather")
    monkeypatch.setattr(sw, "FOLDER", tmp_path / "weather_stations")
    months = [(date(2025, 2, 25), date(2025, 2, 28)), (date(2025, 3, 1), date(2025, 3, 2))]
    monkeypatch.setattr(weather, "month_windows", lambda: months)
    return SimpleNamespace(calls=calls, sleeps=sleeps, folder=tmp_path)


def test_each_station_is_asked_at_its_own_place(archive):
    sw.save(MHADA)
    sw.save(THERGAON)
    places = [(c.params["latitude"], c.params["longitude"]) for c in archive.calls]
    assert places == [sw.PLACES[MHADA]] * 2 + [sw.PLACES[THERGAON]] * 2


def test_each_station_has_its_own_folder_and_table(archive):
    sw.save(MHADA)
    assert sorted(p.name for p in sw.months_of(MHADA).iterdir()) == ["2025-02-25_2025-02-28.json",
                                                                    "2025-03-01_2025-03-02.json"]
    assert sw.table_of(MHADA) == archive.folder / f"weather_gfs_{MHADA}.csv"
    assert weather.load(sw.table_of(MHADA)).equals(weather.build(sw.months_of(MHADA)))


def test_pashans_months_and_table_are_left_alone(archive):
    sw.save(MHADA)
    assert not (archive.folder / "weather").exists()
    assert not (archive.folder / "weather_gfs_pashan.csv").exists()


def test_without_a_place_the_request_is_pashans_as_before(archive):
    weather.ask(date(2025, 2, 25), date(2025, 2, 28))
    assert (archive.calls[0].params["latitude"], archive.calls[0].params["longitude"]) == (18.536457, 73.805454)


def test_a_saved_month_is_not_asked_again_and_a_table_is_written_once(archive):
    sw.save(MHADA)
    before = sw.table_of(MHADA).read_bytes()
    table, asked = sw.save(MHADA)
    assert asked == 0 and len(archive.calls) == 2
    assert sw.table_of(MHADA).read_bytes() == before


def test_a_table_that_its_months_do_not_give_stops_it(archive):
    sw.save(MHADA)
    table = weather.load(sw.table_of(MHADA))
    table.iloc[0, 0] += 1
    table.to_csv(sw.table_of(MHADA), date_format="%Y-%m-%dT%H:%M:%SZ")
    with pytest.raises(ValueError, match="not what the saved months give"):
        sw.save(MHADA)


def test_the_places_in_the_code_are_the_ones_written_in_the_log():
    entry = LOG.read_text(encoding="utf-8").split("## 2026-12-18 (9)")[1].split("\n## ")[0]
    for sensor, (latitude, longitude) in sw.PLACES.items():
        assert f"| {sensor} | " in entry and f"| {latitude} | {longitude} |" in entry
    assert len(sw.PLACES) == 8 and set(sw.PLACES) == set(sw.STATIONS)


def test_rows_without_complete_weather_are_counted_for_each_field(archive, monkeypatch):
    hours = pd.date_range("2025-02-26 00:30", "2025-02-27 23:30", freq="h", tz="UTC")
    f = pd.DataFrame({"value": 1.0, "y": 1.0, "was_filled": False}, index=hours)
    monkeypatch.setattr(station_features, "path_of", lambda sensor: archive.folder / "features.csv")
    f.to_csv(archive.folder / "features.csv", index_label="ts")
    table, _ = sw.save(MHADA)
    table.loc[table.index > pd.Timestamp("2025-02-28 12:00Z"), [c for c in table if c.endswith("day2")]] = float("nan")
    missing = sw.uncovered(MHADA, table)
    assert missing[1] == 0
    assert missing[2] == int((hours + weather.HORIZON + weather.HALF_HOUR > pd.Timestamp("2025-02-28 12:00Z")).sum())


def test_a_station_without_its_feature_file_counts_nothing_yet(archive, monkeypatch):
    monkeypatch.setattr(station_features, "path_of", lambda sensor: archive.folder / "not_there.csv")
    assert sw.uncovered(MHADA, None) == {}
