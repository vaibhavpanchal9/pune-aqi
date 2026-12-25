"""Tests for the hourly job with several models: models/live.json, one model at a time, and the weather.

    pytest tests/test_forecast_live.py -v

No database and no internet: made-up readings, made-up model files, a fake Open-Meteo, writes caught in a list.
That the job still gives exactly today's v2 forecasts is shown by a dry run of the old and the new code on the
live data, before every push that changes the job (docs/decisions.md, 2026-12-18 (15)).
"""

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import forecast
import live_weather
import weather
from aqi.modelling import fit_model
from aqi.modelling.fit_model import build_spec
from dataset import feature_columns, usable
from modelfile import live_models
from tests.test_forecast import readings_until

NOW = pd.Timestamp("2026-11-09 06:10", tz="UTC")
STATION = 12236443                                       # Mhada Colony: a real place for the weather section


def weather_table():
    """Made-up weather for every hour of June to December, as the archive and the live answer give it."""
    hours = pd.date_range("2026-06-01", "2026-12-31 23:00", freq="h", tz="UTC", name="valid_utc")
    t = np.arange(len(hours))
    return pd.DataFrame({f"{v}_previous_day{d}": 10 + np.sin(t / (5 + i + d)) for d in weather.DAYS
                         for i, v in enumerate(weather.VARIABLES)}, index=hours)


@pytest.fixture(scope="module")
def models(tmp_path_factory):
    """Two model files: one without weather (sensor 1) and one with weather (the station), trained on made-up rows."""
    folder = tmp_path_factory.mktemp("models")
    f = forecast.feature_rows(readings_until(pd.Timestamp("2026-11-01", tz="UTC"), hours=24 * 120))
    plain, _ = build_spec(usable(f), feature_columns(f), version="vplain", sensor_id=1)
    with_weather = pd.concat([f, weather.lookup(f.index, weather_table(), 1)], axis=1)
    rows = usable(with_weather)
    rainy, _ = build_spec(rows, feature_columns(rows), version="vweather", sensor_id=STATION)
    rainy["weather"] = fit_model.weather_section(STATION, 1)
    paths = SimpleNamespace(plain=folder / "plain.json", rainy=folder / "rainy.json")
    paths.plain.write_text(json.dumps(plain))
    paths.rainy.write_text(json.dumps(rainy))
    return paths


@pytest.fixture
def job(models, monkeypatch):
    """forecast.py with made-up readings, a fake Open-Meteo and the writes caught. Both models are live."""
    seen = SimpleNamespace(written=[], asked=[], answer=weather_table())
    monkeypatch.setattr(forecast, "load_readings", lambda sensor_id, since=None: readings_until(NOW))
    monkeypatch.setattr(forecast, "get_conn", lambda: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(forecast, "write_rows", lambda conn, table: seen.written.append(table) or len(table))

    def ask(section, today, sleep=None):
        seen.asked.append((section, today))
        return seen.answer
    monkeypatch.setattr(live_weather, "ask", ask)
    monkeypatch.setattr(forecast, "live_models",
                        lambda: {"serve": {1: str(models.plain), STATION: str(models.rainy)},
                                 "run": [str(models.plain), str(models.rainy)]})
    return seen


def run(*args):
    return forecast.main(["--now", NOW.isoformat(), *args])


# ------------------------------------------------------------------ models/live.json
def test_since_the_launch_pashans_v2_and_nigdis_v3_are_served_and_run_in_that_order():
    """The real list, from the launch on (docs/decisions.md, 2026-12-23 (2)). The hourly job runs the same two
    models in the same order as since deploy 2: v2 first, then Nigdi's v3."""
    assert live_models() == {"serve": {12238693: "models/v2.json", 12236457: "models/v3_12236457.json"},
                             "run": ["models/v2.json", "models/v3_12236457.json"]}


def write_list(tmp_path, serve, also_run=()):
    path = tmp_path / "live.json"
    path.write_text(json.dumps({"serve": serve, "also_run": list(also_run)}))
    return path


def test_a_model_served_for_another_station_is_refused(models, tmp_path):
    with pytest.raises(ValueError, match="not a model for sensor 5"):
        live_models(write_list(tmp_path, {"5": str(models.plain)}))


def test_two_models_that_would_write_under_one_station_and_version_are_refused(models, tmp_path):
    copy = tmp_path / "copy.json"
    copy.write_text(models.plain.read_text())
    with pytest.raises(ValueError, match="same station and version"):
        live_models(write_list(tmp_path, {"1": str(models.plain)}, [str(copy)]))


def test_a_model_that_also_runs_comes_after_the_served_ones_and_is_not_served(models, tmp_path):
    listed = live_models(write_list(tmp_path, {str(STATION): str(models.rainy)}, [str(models.plain)]))
    assert listed == {"serve": {STATION: str(models.rainy)}, "run": [str(models.rainy), str(models.plain)]}


# ------------------------------------------------------------------ every model, each on its own
def test_every_live_model_runs_and_writes_its_own_rows(job):
    assert run() == 0
    assert [(t["sensor_id"].iloc[0], t["model_version"].iloc[0]) for t in job.written] == [(1, "vplain"),
                                                                                         (STATION, "vweather")]
    assert all(len(t) > 0 for t in job.written)


def test_a_model_with_weather_asks_for_its_own_place_and_field_once(job, models):
    run()
    assert job.asked == [(json.loads(models.rainy.read_text())["weather"], NOW.date())]


def test_a_model_without_weather_never_asks_for_it(job, models, monkeypatch):
    monkeypatch.setattr(live_weather, "ask", lambda *a, **k: pytest.fail("weather was asked for"))
    assert forecast.main(["--now", NOW.isoformat(), "--model", str(models.plain)]) == 0


def test_without_weather_that_model_issues_nothing_and_the_run_does_not_fail(job, monkeypatch, capsys):
    def down(section, today, sleep=None):
        raise live_weather.NoWeather("no usable answer from Open-Meteo after 3 tries (ConnectionError)")
    monkeypatch.setattr(live_weather, "ask", down)
    assert run() == 0
    assert [t["model_version"].iloc[0] for t in job.written] == ["vplain"]
    assert "no weather" in capsys.readouterr().out


def test_an_error_in_one_model_fails_the_run_but_only_after_the_others_ran(job, monkeypatch, capsys):
    def broken(sensor_id, since=None):
        if sensor_id == 1:
            raise RuntimeError("made-up error")
        return readings_until(NOW)
    monkeypatch.setattr(forecast, "load_readings", broken)
    assert run() == 1
    assert [t["model_version"].iloc[0] for t in job.written] == ["vweather"]
    assert "FAILED" in capsys.readouterr().out


def test_when_the_second_model_fails_the_first_models_rows_are_written_already(job, monkeypatch, capsys):
    """As from deploy 2: Pashan's model is first in the list, the station's comes after it."""
    events = []
    monkeypatch.setattr(forecast, "write_rows",
                        lambda conn, table: events.append(("written", table["model_version"].iloc[0])) or len(table))

    def broken(sensor_id, since=None):
        if sensor_id == STATION:
            events.append(("failed", sensor_id))
            raise RuntimeError("made-up error")
        return readings_until(NOW)
    monkeypatch.setattr(forecast, "load_readings", broken)
    assert run() == 1
    assert events == [("written", "vplain"), ("failed", STATION)]
    assert "FAILED" in capsys.readouterr().out


def test_when_the_second_model_has_no_complete_week_it_issues_nothing_and_the_run_is_green(job, monkeypatch, capsys):
    """The station's model has the full tier alone. With a hole in its last days no hour has every column."""
    def with_a_hole(sensor_id, since=None):
        readings = readings_until(NOW)
        if sensor_id != STATION:
            return readings
        hole = (readings.index > NOW - pd.Timedelta(hours=60)) & (readings.index <= NOW - pd.Timedelta(hours=30))
        return readings[~hole]
    monkeypatch.setattr(forecast, "load_readings", with_a_hole)
    assert run() == 0
    assert [t["model_version"].iloc[0] for t in job.written] == ["vplain"] and len(job.written[0]) > 0
    shown = capsys.readouterr().out
    assert "full 0, no tier" in shown and "nothing to issue this run" in shown and "FAILED" not in shown


def test_a_dry_run_writes_nothing(job, monkeypatch):
    monkeypatch.setattr(forecast, "get_conn", lambda: pytest.fail("the database was opened"))
    assert run("--dry-run") == 0 and job.written == []


def test_an_origin_whose_weather_is_missing_is_not_issued(job):
    run()
    full = len(job.written[1])
    target = job.written[1]["target_time"].iloc[0] + weather.HALF_HOUR        # the weather of its target hour
    job.answer = weather_table().drop(target)
    job.written.clear()
    run()
    assert len(job.written[1]) == full - 1
    assert job.written[1]["target_time"].iloc[0] != target - weather.HALF_HOUR
