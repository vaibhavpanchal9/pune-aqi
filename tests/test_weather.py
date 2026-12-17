"""Tests for the weather archive: what is asked for, what is kept, and which hour a row gets.

    pytest tests/test_weather.py -v

No internet and no waiting: requests.get gives prepared answers and time.sleep only writes down how long.
"""

import json
from datetime import date
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import requests

import weather


def answer_for(start, end, **changes):
    """What the API would send for these days: every value is the number of hours since 1 Jan 2025."""
    hours = pd.date_range(start, f"{end}T23:00", freq="h")
    numbers = ((hours - pd.Timestamp("2025-01-01")) / pd.Timedelta("1h")).tolist()
    names = [f"{v}_previous_day{d}" for d in weather.DAYS for v in weather.VARIABLES]
    return {"latitude": 18.5, "longitude": 73.8, "elevation": 589.0, "utc_offset_seconds": 0,
            "hourly_units": {n: "unit" for n in names},
            "hourly": {"time": hours.strftime("%Y-%m-%dT%H:%M").tolist(), **{n: list(numbers) for n in names}},
            **changes}


@pytest.fixture
def archive(monkeypatch, tmp_path):
    """Three short months. `script` holds exceptions or changed answers to give first."""
    calls, sleeps, script = [], [], []

    def fake_get(url, params=None, timeout=None):
        calls.append(SimpleNamespace(url=url, params=params, timeout=timeout))
        item = script.pop(0) if script else {}
        if isinstance(item, Exception):
            raise item
        body = answer_for(params["start_date"], params["end_date"], **item)
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: body)

    monkeypatch.setattr(weather.requests, "get", fake_get)
    monkeypatch.setattr(weather.time, "sleep", sleeps.append)
    monkeypatch.setattr(weather, "MONTHS", tmp_path / "weather")
    months = [(date(2025, 2, 25), date(2025, 2, 28)), (date(2025, 3, 1), date(2025, 3, 2)),
              (date(2025, 4, 1), date(2025, 4, 1))]
    monkeypatch.setattr(weather, "month_windows", lambda: months)
    return SimpleNamespace(calls=calls, sleeps=sleeps, script=script, folder=tmp_path / "weather")


def table(hours, **columns):
    """A weather table with the same number everywhere, except in the columns that are given."""
    index = pd.DatetimeIndex(hours, tz="UTC", name="valid_utc")
    return pd.DataFrame({f"{v}_previous_day{d}": columns.get(f"{v}_previous_day{d}", 1.0)
                         for d in weather.DAYS for v in weather.VARIABLES}, index=index, dtype=float)


# ------------------------------------------------------------------ download
def test_the_months_cover_every_day_once_from_the_first_to_the_last():
    days = [d for start, end in weather.month_windows() for d in pd.date_range(start, end)]
    assert days == list(pd.date_range(weather.FIRST, weather.LAST))
    assert all(start.month == end.month for start, end in weather.month_windows())


def test_it_asks_gfs_for_both_previous_days_at_pashan_in_utc(archive):
    weather.download()
    for call in archive.calls:
        assert call.url == weather.PREVIOUS and call.timeout
        assert call.params["models"] == "gfs_global" and call.params["timezone"] == "GMT"
        assert (call.params["latitude"], call.params["longitude"]) == (18.536457, 73.805454)
        assert set(call.params["hourly"].split(",")) == {
            f"{v}_previous_day{d}" for v in weather.VARIABLES for d in (1, 2)}


def test_only_past_forecasts_are_asked_for_never_the_weather_that_happened(archive):
    weather.download()
    assert all("_previous_day" in name for call in archive.calls for name in call.params["hourly"].split(","))


def test_a_saved_month_is_not_asked_for_again(archive):
    assert weather.download() == 3
    before = {p.name: p.read_bytes() for p in archive.folder.iterdir()}
    assert weather.download() == 0
    assert len(archive.calls) == 3
    assert before == {p.name: p.read_bytes() for p in archive.folder.iterdir()}


def test_a_failed_request_stops_the_download_and_the_next_run_goes_on_from_there(archive):
    archive.script += [{}, requests.HTTPError("429")]
    with pytest.raises(requests.HTTPError):
        weather.download()
    assert len(archive.calls) == 2 and len(list(archive.folder.iterdir())) == 1
    assert weather.download() == 2


def test_there_is_a_pause_between_two_requests(archive):
    weather.download()
    assert archive.sleeps == [weather.PAUSE] * 2


# ------------------------------------------------------------------ one table
def test_the_table_has_every_hour_of_every_month_once(archive):
    weather.download()
    t = weather.build()
    assert len(t) == (4 + 2 + 1) * 24 and t.index.is_unique and str(t.index.tz) == "UTC"


def test_an_answer_that_is_not_in_utc_is_not_saved(archive):
    archive.script.append({"utc_offset_seconds": 19800})
    with pytest.raises(ValueError, match="UTC"):
        weather.download()
    assert list(archive.folder.iterdir()) == []


def test_an_answer_with_an_hour_too_few_is_refused():
    month = answer_for("2025-03-01", "2025-03-01")
    month["hourly"] = {k: v[:-1] for k, v in month["hourly"].items()}
    with pytest.raises(ValueError, match="23 hours came back, 24 were asked for"):
        weather.hours_of(month, date(2025, 3, 1), date(2025, 3, 1))


def test_a_change_of_place_between_two_months_is_refused(archive):
    archive.script += [{}, {"latitude": 19.0}]
    weather.download()
    with pytest.raises(ValueError, match="place"):
        weather.build()


def test_an_empty_value_stays_empty():
    month = answer_for("2025-03-01", "2025-03-01")
    month["hourly"]["cloud_cover_previous_day1"][5] = None
    t = weather.hours_of(json.loads(json.dumps(month)), date(2025, 3, 1), date(2025, 3, 1))
    assert np.isnan(t["cloud_cover_previous_day1"].iloc[5])
    assert t.isna().sum().sum() == 1


# ------------------------------------------------------------------ the 16 columns
def test_a_row_gets_the_middle_of_its_own_hour_and_of_its_target_hour():
    hours = pd.date_range("2026-01-10", periods=72, freq="h")
    t = table(hours, temperature_2m_previous_day1=np.arange(72.0))
    row = weather.weather_columns([pd.Timestamp("2026-01-10 02:30", tz="UTC")], t, 1).iloc[0]
    assert row["own_temperature_2m"] == 3                  # 02:30-03:30 -> 03:00 the same day
    assert row["target_temperature_2m"] == 27              # 24 hours later -> 03:00 the next day


def test_there_are_sixteen_columns_eight_for_each_hour():
    t = table(pd.date_range("2026-01-10", periods=72, freq="h"))
    names = list(weather.weather_columns([pd.Timestamp("2026-01-10 02:30", tz="UTC")], t, 1))
    assert len(names) == 16 == len(set(names))
    assert sum(n.startswith("own_") for n in names) == sum(n.startswith("target_") for n in names) == 8


def test_the_two_previous_days_are_never_mixed():
    t = table(pd.date_range("2026-01-10", periods=72, freq="h"),
              **{f"{v}_previous_day2": 2.0 for v in weather.VARIABLES})
    row = [pd.Timestamp("2026-01-10 02:30", tz="UTC")]
    same = ["own_temperature_2m", "target_temperature_2m", "own_wind_speed_10m", "target_cloud_cover"]
    assert (weather.weather_columns(row, t, 1)[same] == 1.0).all(axis=None)
    assert (weather.weather_columns(row, t, 2)[same] == 2.0).all(axis=None)


@pytest.mark.parametrize("comes_from, east, north", [(0, 0, -10), (90, -10, 0), (180, 0, 10), (270, 10, 0)])
def test_the_wind_is_split_by_where_it_blows_to(comes_from, east, north):
    t = table(["2026-01-10"], wind_speed_10m_previous_day1=10.0, wind_direction_10m_previous_day1=comes_from)
    one = weather.eight(t, 1).iloc[0]
    assert one["wind_east"] == pytest.approx(east, abs=1e-9)
    assert one["wind_north"] == pytest.approx(north, abs=1e-9)


def test_a_row_without_complete_weather_stops_the_work():
    hours = pd.date_range("2026-01-10", periods=72, freq="h")
    t = table(hours)
    t.loc[pd.Timestamp("2026-01-11 03:00", tz="UTC"), "precipitation_previous_day1"] = np.nan
    rows = pd.DatetimeIndex(["2026-01-10 01:30", "2026-01-10 02:30"], tz="UTC")
    with pytest.raises(ValueError, match="1 of 2 rows"):
        weather.weather_columns(rows, t, 1)
    assert len(weather.weather_columns(rows, t, 2)) == 2   # the other field is complete


def test_a_row_past_the_end_of_the_archive_stops_the_work():
    t = table(pd.date_range("2026-01-10", periods=24, freq="h"))
    with pytest.raises(ValueError, match="1 of 1 rows"):
        weather.weather_columns([pd.Timestamp("2026-01-10 02:30", tz="UTC")], t, 1)


def test_the_table_is_read_back_exactly_as_it_was_written(tmp_path):
    t = table(pd.date_range("2026-01-10", periods=3, freq="h"), temperature_2m_previous_day1=[20.1, np.nan, 19.7])
    t.to_csv(tmp_path / "w.csv", date_format="%Y-%m-%dT%H:%M:%SZ")
    pd.testing.assert_frame_equal(weather.load(tmp_path / "w.csv"), t, check_freq=False)
