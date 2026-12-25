"""Tests for fitting the launch models from the frozen files. Made-up rows and weather; no real file is read.

    pytest tests/test_fit_model.py -v

That v2 comes out again from the frozen file is not a test, because that file is not in git:
`python -m aqi.modelling.fit_model --again` shows it.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import weather
from aqi import frozen
from aqi.modelling import fit_model
from aqi.modelling.tiers import tier_defs
from aqi.rule_s import rule_s, station_features, station_weather
from dataset import PRIMARY, feature_columns, usable
from forecast import assign_tiers, predict
from modelfile import tiers_of
from tests.test_rule_s import made_up, rule_w_result

STATION = 12236443                                   # Mhada Colony: a real place in station_weather.PLACES
OTHER = 12243017                                     # Thergaon: in the made-up result, rule S does not serve it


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


# ------------------------------------------------------------------ a new station: what rules W and S decided
def scores(mae, same=(10.0,) * 6, n=(300, 400, 500, 300, 400, 100), coverage=(0.8, 0.7, 0.9, 0.8, 0.8, 0.8)):
    """(model, same as now, band) of one station in six made-up windows, as rule_s.evaluate_station gives them."""
    index = pd.Index(range(1, 7), name="fold")
    days = pd.date_range("2025-12-11", periods=7, freq="56D", tz="UTC")
    model = pd.DataFrame({"n": n, "mae": mae, "rmse": 1.0, "bias": 0.0, "test_from": days[:-1], "test_to": days[1:]},
                         index=index)
    return model, pd.DataFrame({"mae": same}, index=index), pd.DataFrame({"coverage": coverage, "width": 20.0}, index=index)


def results_of_the_rules(folder, goes_in=False, day=1):
    """Rule W's and rule S's results as their scripts write them, on made-up numbers: STATION is served (its model
    is 20% better than "same as now"), OTHER is not (its model is no better)."""
    rule_w_result(folder / "rule_w.txt", goes_in, day)
    results = {STATION: scores(mae=(9.0, 8.0, 7.0, 6.0, 5.0, 13.0)), OTHER: scores(mae=(10.0,) * 6)}
    (folder / "rule_s.txt").write_text(rule_s.report(goes_in, day, results, {}), encoding="utf-8")
    rule_s.folds_table(results).to_csv(folder / "rule_s_folds.csv", index=False)


@pytest.fixture
def decided(checked, monkeypatch, tmp_path):
    """The made-up frozen files, the two rules' results without weather, and an empty folder for the model files."""
    monkeypatch.setattr(rule_s, "RULE_W", tmp_path / "rule_w.txt")
    monkeypatch.setattr(rule_s, "REPORT", tmp_path / "rule_s.txt")
    monkeypatch.setattr(rule_s, "FOLDS", tmp_path / "rule_s_folds.csv")
    monkeypatch.setattr(frozen, "name_of", lambda path: Path(path).name)
    monkeypatch.chdir(tmp_path)
    results_of_the_rules(tmp_path)
    return tmp_path


def station_file(folder, sensor=STATION):
    return json.loads((folder / "models" / f"v3_{sensor}.json").read_text())


def test_the_made_up_result_is_what_rule_s_writes_and_serves_one_of_the_two(decided):
    text = rule_s.REPORT.read_text(encoding="utf-8")
    assert "SERVED: 1 of 2: Mhada Colony" in text
    assert f"== Mhada Colony ({STATION}): SERVED" in text and f"== Thergaon ({OTHER}): NOT SERVED. It fails: " in text


def test_a_served_station_gets_v3_with_the_full_tier_alone_and_v2s_21_columns(decided, files):
    assert fit_model.fit_station(STATION) == Path(f"models/v3_{STATION}.json")
    spec = station_file(decided)
    assert (spec["version"], spec["sensor_id"], spec["station"], spec["horizon_hours"]) == ("v3", STATION, "Mhada Colony", 24)
    [tier] = spec["tiers"]
    f = station_features.read_features(files / f"features_{STATION}.csv")
    assert tier["name"] == "full" and tier["needs_hours"] == 168 and tier["features"] == feature_columns(f)
    assert len(tier["features"]) == 21


def test_a_station_learns_from_every_usable_row_of_its_frozen_file_and_the_band_from_its_last_8_weeks(decided, files):
    fit_model.fit_station(STATION)
    [tier] = station_file(decided)["tiers"]
    rows = usable(station_features.read_features(files / f"features_{STATION}.csv"))
    assert tier["trained_on"] == {"rows": len(rows), "from": rows.index.min().isoformat(),
                                  "through": rows.index.max().isoformat()}
    last_8_weeks = rows[rows.index > rows.index.max() - pd.Timedelta(weeks=8)]
    assert tier["band"]["calibration_rows"] == len(last_8_weeks) and tier["band"]["calibration_weeks"] == 8
    assert tier["band"]["lo_q"] < 0 < tier["band"]["hi_q"]


def test_the_file_predicts_what_scikit_learn_predicts_for_the_same_rows(decided, files):
    fit_model.fit_station(STATION)
    [tier] = station_file(decided)["tiers"]
    rows = usable(station_features.read_features(files / f"features_{STATION}.csv"))
    point, _, _ = predict(tier, rows, clip=False)
    again = fit_model.fit_pipeline(rows, tier["features"]).predict(rows[tier["features"]])
    assert np.abs(point.to_numpy() - again).max() < 1e-6


def test_the_test_numbers_in_the_file_are_rule_ss_for_that_station(decided):
    fit_model.fit_station(STATION)
    spec = station_file(decided)
    numbers = spec["tiers"][0]["walk_forward"]
    assert (numbers["mae_folds"], numbers["persistence_folds"]) == (8.0, 10.0)          # the mean of the six windows
    assert (numbers["n_served"], numbers["mae_served"], numbers["persistence_served"]) == (2000, 7.25, 10.0)
    assert (numbers["coverage"], numbers["worst_fold_coverage"], numbers["coverage_served"]) == (0.8, 0.7, 0.805)
    assert (numbers["features"], numbers["needs_hours"]) == (21, 168)
    assert numbers["usable_rows"] == spec["tiers"][0]["trained_on"]["rows"]
    assert numbers["source"] == "results/rule_s_folds.csv"
    assert spec["cascade"] == {"n_served": 2000, "mae_served": 7.25, "persistence_served": 10.0,
                               "source": "results/rule_s_folds.csv"}


def test_the_file_names_what_it_was_fitted_from_and_which_result_tested_it(decided):
    fit_model.fit_station(STATION)
    spec = station_file(decided)
    assert spec["fitted_from"] == {"file": f"features_{STATION}.csv", "sha256": "made-up sha256"}
    assert spec["tested_by"]["result"] == "results/rule_s.txt" and spec["tested_by"]["sha256"] == "made-up sha256"
    assert spec["fitted_at"] and "versions" in spec


def test_without_weather_the_file_has_no_weather_section_and_no_weather_is_read(decided, checked, monkeypatch):
    monkeypatch.setattr(weather, "load", lambda path=None: pytest.fail("the weather was read"))
    fit_model.fit_station(STATION)
    assert "weather" not in station_file(decided)
    assert f"weather_{STATION}.csv" not in checked


def test_if_rule_w_had_let_the_weather_in_the_station_would_get_its_field_from_its_own_table(decided, checked):
    results_of_the_rules(decided, goes_in=True, day=2)
    fit_model.fit_station(STATION)
    spec = station_file(decided)
    assert len(spec["tiers"][0]["features"]) == 37 and spec["weather"]["field"] == "previous_day2"
    assert f"weather_{STATION}.csv" in checked


def test_a_station_that_rule_s_does_not_serve_gets_no_model_and_its_file_is_not_read(decided, checked):
    with pytest.raises(SystemExit, match=f"rule S does not serve sensor {OTHER}"):
        fit_model.fit_station(OTHER)
    assert not (decided / "models").exists() and f"features_{OTHER}.csv" not in checked


def test_a_sensor_that_rule_s_never_tested_gets_no_model(decided):
    with pytest.raises(SystemExit, match="rule S does not serve sensor 999"):
        fit_model.fit_station(999)


@pytest.mark.parametrize("not_frozen", ["rule_s.txt", "rule_w.txt", "rule_s_folds.csv", f"features_{STATION}.csv"])
def test_nothing_is_fitted_when_a_file_it_reads_is_not_the_frozen_one(decided, monkeypatch, not_frozen):
    def check(path):
        if Path(path).name == not_frozen:
            raise frozen.NotFrozen(f"{not_frozen} is not the frozen file")
        return "made-up sha256"
    monkeypatch.setattr(frozen, "check", check)
    with pytest.raises(SystemExit, match=f"stopped: {not_frozen} is not the frozen file"):
        fit_model.fit_station(STATION)
    assert not (decided / "models").exists()


def test_without_rule_ws_result_nothing_is_fitted(decided):
    rule_s.RULE_W.unlink()
    with pytest.raises(SystemExit, match="rule W comes first"):
        fit_model.fit_station(STATION)
    assert not (decided / "models").exists()


def test_a_station_model_is_never_fitted_twice(decided):
    fit_model.fit_station(STATION)
    before = (decided / "models" / f"v3_{STATION}.json").read_bytes()
    with pytest.raises(SystemExit, match="already exists"):
        fit_model.fit_station(STATION)
    assert (decided / "models" / f"v3_{STATION}.json").read_bytes() == before


def test_the_station_option_takes_no_other_choice(decided):
    for more in (["--version", "v9"], ["--out", "models/mine.json"], ["--overwrite"], ["--sensor", str(OTHER)]):
        with pytest.raises(SystemExit, match="--station takes no other option"):
            fit_model.main(["--station", str(STATION), *more])
    assert not (decided / "models").exists()
    fit_model.main(["--station", str(STATION)])
    assert (decided / "models" / f"v3_{STATION}.json").exists()


def test_the_hourly_job_reads_the_file_and_has_no_tier_for_an_hour_without_seven_complete_days(decided, files):
    fit_model.fit_station(STATION)
    tiers = tiers_of(station_file(decided))
    assert [tier["name"] for tier in tiers] == ["full"]
    rows = usable(station_features.read_features(files / f"features_{STATION}.csv")).tail(3).copy()
    rows.iloc[1, rows.columns.get_loc("lag_168")] = np.nan          # the reading of a week ago is missing
    assert assign_tiers(rows, tiers).tolist() == ["full", None, "full"]
