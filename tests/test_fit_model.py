"""Tests for fitting the launch models from the frozen files. Made-up rows and weather; no real file is read.

    pytest tests/test_fit_model.py -v

That v2 comes out again from the frozen file is not a test, because that file is not in git:
`python fit_model.py --again` shows it.
"""

import json
from pathlib import Path

import numpy as np
import pytest

import fit_model
import frozen
import station_features
import station_weather
import weather
from dataset import PRIMARY, feature_columns
from forecast import predict
from tests.test_rule_s import made_up
from tiers import tier_defs

STATION = 12236443                                   # Mhada Colony: a real place in station_weather.PLACES


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    """Made-up frozen files for Pashan and one station: a feature file and a weather table each."""
    folder = tmp_path_factory.mktemp("fit_model")
    for sensor, seed in ((PRIMARY, 0), (STATION, 1)):
        f, table = made_up(seed)
        f.to_csv(folder / f"features_{sensor}.csv", index_label="ts")
        table.to_csv(folder / f"weather_{sensor}.csv", date_format="%Y-%m-%dT%H:%M:%SZ")
    return folder


@pytest.fixture
def checked(files, monkeypatch):
    """fit_model.py pointed at the made-up files. Returns the names whose fingerprint was checked, in order."""
    monkeypatch.setattr(weather, "FROZEN", files / f"features_{PRIMARY}.csv")
    monkeypatch.setattr(weather, "TABLE", files / f"weather_{PRIMARY}.csv")
    monkeypatch.setattr(station_features, "path_of", lambda sensor: files / f"features_{sensor}.csv")
    monkeypatch.setattr(station_weather, "table_of", lambda sensor: files / f"weather_{sensor}.csv")
    names = []
    monkeypatch.setattr(frozen, "check", lambda path: names.append(Path(path).name) or "made-up sha256")
    return names


def fitted(f, sensor):
    return fit_model.build_tiered_spec(f, tier_defs(feature_columns(f)), version="v3", sensor_id=sensor)


# ------------------------------------------------------------------ the rows a model learns from
def test_without_a_field_a_station_keeps_v2s_21_columns_and_no_weather_is_read(checked, monkeypatch):
    monkeypatch.setattr(weather, "load", lambda path=None: pytest.fail("the weather was read"))
    assert len(feature_columns(fit_model.frozen_features(STATION))) == 21
    assert checked == [f"features_{STATION}.csv"]


def test_with_a_field_a_station_gets_the_16_columns_of_that_field_from_its_own_table(checked, files):
    f = fit_model.frozen_features(STATION, 2)
    assert len(feature_columns(f)) == 37
    assert checked == [f"features_{STATION}.csv", f"weather_{STATION}.csv"]
    own = weather.load(files / f"weather_{STATION}.csv")["wind_speed_10m_previous_day2"]
    assert np.allclose(f["target_wind_speed_10m"].to_numpy(),
                       own.reindex(f.index + weather.HORIZON + weather.HALF_HOUR).to_numpy(), equal_nan=True)


def test_pashan_learns_from_its_frozen_file_and_its_own_table(checked):
    fit_model.frozen_features(PRIMARY, 1)
    assert checked == [f"features_{PRIMARY}.csv", f"weather_{PRIMARY}.csv"]


def test_a_file_that_is_not_frozen_is_not_read(checked, monkeypatch):
    def refuse(path):
        raise frozen.NotFrozen(f"{Path(path).name} is not frozen")
    monkeypatch.setattr(frozen, "check", refuse)
    monkeypatch.setattr(station_features, "read_features", lambda path: pytest.fail("a file was read"))
    with pytest.raises(frozen.NotFrozen):
        fit_model.frozen_features(STATION, 1)


# ------------------------------------------------------------------ the tiers with weather
def test_every_tier_gets_the_weather_and_a_row_without_weather_is_left_out(checked, files, monkeypatch):
    table = weather.load(files / f"weather_{STATION}.csv")
    monkeypatch.setattr(weather, "load", lambda path=None: table.drop(table.index[1000:1100]))   # 100 hours missing
    f = fit_model.frozen_features(STATION, 1)
    spec, models = fitted(f, STATION)
    columns = fit_model.weather_section(STATION, 1)["columns"]
    assert all(set(columns) <= set(tier["features"]) for tier in spec["tiers"])
    without = f[columns].isna().any(axis=1)
    assert without.sum() > 0
    assert not any(rows.index.isin(f.index[without]).any() for _, rows in models.values())


def test_a_model_with_weather_predicts_from_its_file_what_scikit_learn_predicts(checked):
    spec, models = fitted(fit_model.frozen_features(STATION, 1), STATION)
    for tier in json.loads(json.dumps(spec))["tiers"]:                    # as the hourly job will read it
        model, rows = models[tier["name"]]
        point, _, _ = predict(tier, rows, clip=False)
        assert np.abs(point.to_numpy() - model.predict(rows[tier["features"]])).max() < 1e-6


# ------------------------------------------------------------------ what the live job is told to ask
@pytest.mark.parametrize("field", [1, 2])
def test_the_weather_section_reads_both_hours_from_the_field_and_never_the_latest_forecast(field):
    section = fit_model.weather_section(STATION, field)
    assert (section["latitude"], section["longitude"]) == station_weather.PLACES[STATION]
    assert section["target_hour"] == section["own_hour"] == section["field"] == f"previous_day{field}"
    assert section["model"] == "gfs_global"


def test_pashans_weather_is_asked_at_pashans_place():
    section = fit_model.weather_section(PRIMARY, 1)
    assert (section["latitude"], section["longitude"]) == (18.536457, 73.805454)


def test_the_columns_named_are_exactly_the_weather_columns_a_row_gets(checked):
    f = fit_model.frozen_features(STATION, 1)
    assert fit_model.weather_section(STATION, 1)["columns"] == [c for c in f.columns if c.startswith(("target_", "own_"))]


# ------------------------------------------------------------------ v2 again
def test_v2_again_passes_for_the_same_numbers_and_stops_for_one_changed_number(checked, tmp_path):
    f = fit_model.frozen_features(PRIMARY)
    spec, _ = fit_model.build_tiered_spec(f, tier_defs(feature_columns(f)), version="v2", sensor_id=PRIMARY)
    (tmp_path / "v2.json").write_text(json.dumps(spec))
    worst, compared = fit_model.v2_again(tmp_path / "v2.json")
    assert worst == 0.0 and compared == sum(3 * len(t["features"]) + 3 for t in spec["tiers"])
    spec["tiers"][1]["coef"][3] += 1e-8
    (tmp_path / "v2.json").write_text(json.dumps(spec))
    with pytest.raises(SystemExit, match="differs by"):
        fit_model.v2_again(tmp_path / "v2.json")


def test_v2_again_stops_when_a_tier_learned_from_other_rows(checked, tmp_path):
    f = fit_model.frozen_features(PRIMARY)
    spec, _ = fit_model.build_tiered_spec(f, tier_defs(feature_columns(f)), version="v2", sensor_id=PRIMARY)
    spec["tiers"][2]["trained_on"]["rows"] -= 1
    (tmp_path / "v2.json").write_text(json.dumps(spec))
    with pytest.raises(SystemExit, match="rows or calibration rows"):
        fit_model.v2_again(tmp_path / "v2.json")
