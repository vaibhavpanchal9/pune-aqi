"""Tests for the weather the hourly job reads. No internet and no waiting: a fake Open-Meteo and a fake sleep.

    pytest tests/test_live_weather.py -v

The fake gives the archive's final value for every field asked and, as if it were sent along, a fresher latest
forecast (the number -7) in the plain variables. A value taken from the latest forecast would show at once.
"""

from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest
import requests

import live_weather
import weather
from aqi.modelling import fit_model
from aqi.rule_s import station_weather

STATION = 12236443                                   # Mhada Colony
TODAY = date(2026, 12, 23)
NAMES = [f"{v}_previous_day{d}" for d in weather.DAYS for v in weather.VARIABLES]
FRESHER = -7.0


def training_table(start, end):
    """The archive as the model learned from it: the final value of every field, different for each name."""
    hours = pd.date_range(start.isoformat(), f"{end}T23:00", freq="h", tz="UTC", name="valid_utc")
    count = (hours - pd.Timestamp("2026-01-01", tz="UTC")) / pd.Timedelta("1h")
    return pd.DataFrame({name: (count + 1000 * i).to_numpy(dtype=float) for i, name in enumerate(NAMES)}, index=hours)


@pytest.fixture
def api(monkeypatch):
    """Every request is written down. `script` holds exceptions, or changes to the answer, to give first."""
    calls, sleeps, script = [], [], []

    def fake_get(url, params=None, timeout=None):
        calls.append(SimpleNamespace(url=url, params=params))
        item = script.pop(0) if script else {}
        if isinstance(item, Exception):
            raise item
        table = training_table(date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"]))
        hourly = {"time": table.index.strftime("%Y-%m-%dT%H:%M").tolist(),
                  **{name: table[name].tolist() for name in params["hourly"].split(",")},
                  **{v: [FRESHER] * len(table) for v in weather.VARIABLES}}
        body = {"latitude": params["latitude"], "longitude": params["longitude"], "elevation": 600.0,
                "utc_offset_seconds": 0, "hourly_units": {}, "hourly": hourly, **item}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: body)

    monkeypatch.setattr(weather.requests, "get", fake_get)
    return SimpleNamespace(calls=calls, sleeps=sleeps, script=script)


def asked(api, field=1, today=TODAY):
    section = fit_model.weather_section(STATION, field)
    return section, live_weather.ask(section, today, sleep=api.sleeps.append)


ROWS = pd.date_range("2026-12-22 12:30", periods=3, freq="h", tz="UTC")


# ------------------------------------------------------------------ what is read, on time and late
@pytest.mark.parametrize("hours_late", [0, 6, 15])
def test_a_late_run_reads_exactly_the_weather_the_model_learned_from(api, hours_late):
    origin = pd.Timestamp("2026-12-23 00:30", tz="UTC")
    issued = origin + pd.Timedelta(hours=2.5 + hours_late)                 # 2.5 hours is the normal moment
    rows = pd.date_range(origin - pd.Timedelta("23h"), origin, freq="h")   # the origins one run considers
    section, table = asked(api, 1, issued.date())
    live = live_weather.columns(rows, table, section)
    learned = weather.lookup(rows, training_table(*live_weather.window(issued.date())), 1)
    pd.testing.assert_frame_equal(live, learned)
    assert not (live == FRESHER).any(axis=None)


def test_the_job_asks_what_built_the_archive_at_the_stations_place_never_the_latest_forecast(api):
    asked(api)
    (call,) = api.calls
    assert call.url == weather.PREVIOUS and call.params["models"] == "gfs_global" and call.params["timezone"] == "GMT"
    assert (call.params["latitude"], call.params["longitude"]) == station_weather.PLACES[STATION]
    assert all(name.endswith(("_previous_day1", "_previous_day2")) for name in call.params["hourly"].split(","))
    assert (call.params["start_date"], call.params["end_date"]) == ("2026-12-22", "2026-12-25")


def test_with_previous_day2_both_hours_come_from_previous_day2(api):
    section, table = asked(api, 2)
    live = live_weather.columns(ROWS, table, section)
    pd.testing.assert_frame_equal(live, weather.lookup(ROWS, table, 2))
    assert not live.equals(weather.lookup(ROWS, table, 1))


def test_the_columns_are_the_ones_the_model_file_names(api):
    section, table = asked(api)
    assert list(live_weather.columns(ROWS, table, section).columns) == section["columns"]


def test_a_model_file_that_wants_the_latest_forecast_is_refused_before_any_request(api):
    section = {**fit_model.weather_section(STATION, 1), "target_hour": "latest forecast"}
    with pytest.raises(ValueError, match="both hours"):
        live_weather.ask(section, TODAY, sleep=api.sleeps.append)
    assert api.calls == []


# ------------------------------------------------------------------ when Open-Meteo does not answer
def test_open_meteo_is_tried_three_times_30_seconds_apart_then_the_station_issues_nothing(api):
    api.script.extend([requests.ConnectionError("down")] * 3)
    with pytest.raises(live_weather.NoWeather, match="after 3 tries"):
        asked(api)
    assert len(api.calls) == 3 and api.sleeps == [30, 30]


def test_one_failure_and_then_an_answer_is_enough(api):
    api.script.append(requests.Timeout("slow"))
    _, table = asked(api)
    assert len(api.calls) == 2 and api.sleeps == [30] and len(table) == 4 * 24


def test_an_answer_on_another_clock_is_not_used(api):
    api.script.extend([{"utc_offset_seconds": 19800}] * 3)              # Indian time instead of UTC
    with pytest.raises(live_weather.NoWeather):
        asked(api)


def test_an_hour_without_a_value_stays_empty_and_is_not_filled_in(api):
    section, table = asked(api)
    table.loc[ROWS[1] + weather.HORIZON + weather.HALF_HOUR, "temperature_2m_previous_day1"] = float("nan")
    live = live_weather.columns(ROWS, table, section)
    assert live["target_temperature_2m"].isna().tolist() == [False, True, False]
