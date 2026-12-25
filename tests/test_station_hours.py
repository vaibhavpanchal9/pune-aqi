"""Tests for the download of the eight stations' final values.

    pytest tests/test_station_hours.py -v

No internet, no key and no database: iter_sensor_hours gives prepared pages.
"""

from types import SimpleNamespace

import pandas as pd
import pytest

from aqi.rule_s import station_hours as sh
from openaq_client import OpenAQError


def hour(stamp, value, quarters=4):
    """One hour as OpenAQ's API sends it."""
    end = (pd.Timestamp(stamp) + pd.Timedelta("1h")).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"value": value, "coverage": {"observedCount": quarters},
            "period": {"datetimeFrom": {"utc": stamp}, "datetimeTo": {"utc": end}}}


@pytest.fixture
def openaq(monkeypatch, tmp_path):
    """Every station has the same hours, two to a page. Like OpenAQ, it answers with the hours that END after
    the start and not after the end of what was asked. An exception in `fails` lets a sensor fail."""
    fake = SimpleNamespace(asked=[], fails={}, hours=[
        hour("2025-02-18T20:30:00Z", 95.2), hour("2025-02-18T19:30:00Z", 102.0, 2),
        hour("2025-02-28T23:30:00Z", 60.0), hour("2026-11-12T23:30:00Z", 41.0)])

    def pages(sensor, start, end):
        fake.asked.append((sensor, start, end))
        if sensor in fake.fails:
            raise fake.fails[sensor]
        found = [h for h in fake.hours if start < h["period"]["datetimeTo"]["utc"] <= end]
        for i in range(0, len(found), 2):
            yield {"results": found[i:i + 2]}

    monkeypatch.setattr(sh, "iter_sensor_hours", pages)
    monkeypatch.setattr(sh.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(sh, "FOLDER", tmp_path / "stations")
    return fake


def test_the_eight_stations_are_the_ones_of_the_plan_and_pashan_is_not_one_of_them():
    assert len(sh.STATIONS) == 8 and 12238693 not in sh.STATIONS


def test_every_page_is_kept_and_the_stamp_is_the_start_of_the_hour(openaq):
    table = sh.ask(12236443)
    assert [f"{t:%Y-%m-%d %H:%M}" for t in table.index] == [
        "2025-02-18 19:30", "2025-02-18 20:30", "2025-02-28 23:30", "2026-11-12 23:30"]
    assert table["value"].tolist() == [102.0, 95.2, 60.0, 41.0] and table["quarters"].tolist() == [2, 4, 4, 4]


def test_openaq_is_asked_month_by_month_without_a_hole(openaq):
    sh.ask(12236443)
    starts, ends = [a[1] for a in openaq.asked], [a[2] for a in openaq.asked]
    assert len(openaq.asked) == 22 and starts[0] == "2025-02-18T00:00:00Z" and ends[-1] == "2026-11-14T00:00:00Z"
    assert starts[1:] == ends[:-1]


def test_the_last_hour_is_the_target_of_rule_s_last_row():
    assert sh.LAST - pd.Timedelta("24h") == pd.Timestamp("2026-11-11T23:30Z")


def test_nothing_after_the_last_hour_is_kept(openaq):
    openaq.hours = [hour("2026-11-12T23:30:00Z", 41.0), hour("2026-11-13T00:30:00Z", 43.0)]
    assert sh.ask(12236443)["value"].tolist() == [41.0]


def test_values_are_kept_as_they_came_the_odd_ones_too(openaq):
    openaq.hours = [hour("2026-01-01T00:30:00Z", -19.9), hour("2026-01-01T01:30:00Z", 0.0),
                    hour("2026-01-01T02:30:00Z", 1180.0), hour("2026-01-01T03:30:00Z", None)]
    assert sh.ask(12237996)["value"].tolist() == [-19.9, 0.0, 1180.0]          # an empty hour is no hour


def test_a_saved_station_is_read_back_the_same(openaq):
    written = sh.save(12236443)
    pd.testing.assert_frame_equal(sh.load(12236443), written, check_freq=False)


def test_a_saved_station_is_not_asked_for_again(openaq, capsys):
    assert sh.main() == 0 and len(openaq.asked) == 8 * 22
    before = {p.name: p.read_bytes() for p in sh.FOLDER.iterdir()}
    assert sh.main() == 0 and len(openaq.asked) == 8 * 22
    assert before == {p.name: p.read_bytes() for p in sh.FOLDER.iterdir()}


def test_a_failure_stops_there_names_the_station_and_the_next_run_goes_on(openaq, capsys):
    openaq.fails[12237996] = OpenAQError("429")
    assert sh.main() == 1
    assert "stopped at Park Street Wakad (12237996)" in capsys.readouterr().out
    assert len(list(sh.FOLDER.iterdir())) == 2
    openaq.fails.clear()
    assert sh.main() == 0 and len(list(sh.FOLDER.iterdir())) == 8


def test_a_station_without_hours_stops_the_work(openaq, capsys):
    openaq.hours = []
    assert sh.main() == 1
    assert "no hours for Mhada Colony" in capsys.readouterr().out and not sh.FOLDER.exists()
