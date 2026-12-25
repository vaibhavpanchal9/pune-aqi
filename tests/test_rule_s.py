"""Tests for rule S. The PM2.5 and the weather here are made up; no real station is ever scored.

    pytest tests/test_rule_s.py -v

That Pashan's frozen file gives v1.0's numbers again through rule S's code is not a test, because the frozen
file is not in git: `python -m aqi.rule_s.rule_s` shows it, and --run stops if it does not.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import weather
from aqi import frozen
from aqi.rule_s import rule_s, station_features, station_weather
from aqi.rule_w import rule_w
from dataset import feature_columns, make_features, usable

HOURS = pd.date_range("2025-02-18 19:30", "2026-11-12 23:30", freq="h", tz="UTC")


def made_up(seed):
    """(feature table, weather table) of one made-up station: PM2.5 is 60 minus twice the wind of that hour,
    plus noise, so the weather of the target hour says much. Only previous_day1 knows the wind."""
    rng = np.random.default_rng(seed)
    wind = pd.Series(rng.uniform(0, 20, len(HOURS) + 48),
                     index=pd.date_range(HOURS[0] + weather.HALF_HOUR, periods=len(HOURS) + 48, freq="h"))
    table = pd.DataFrame({f"{v}_previous_day{d}": rng.uniform(0, 1, len(wind)) for d in weather.DAYS
                          for v in weather.VARIABLES}, index=wind.index.rename("valid_utc"))
    table["wind_speed_10m_previous_day1"] = wind
    pm = pd.Series(60 - 2 * wind.loc[HOURS + weather.HALF_HOUR].to_numpy() + rng.normal(0, 1, len(HOURS)), index=HOURS)
    f = make_features(pm, pm)
    f["was_filled"] = False
    return f, table


def write_recorded(folder, model, same, band):
    """v1.0's two result files, as v1.0 wrote them, for given numbers."""
    rows = [t.drop(columns="model").reset_index().assign(model=name) for name, t in (("ridge", model), ("persistence", same))]
    pd.concat(rows).to_csv(folder / "model_comparison.csv", index=False)
    band.reset_index().assign(method="residual_ratio").to_csv(folder / "intervals.csv", index=False)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """A made-up Pashan with its v1.0 numbers on file, and two made-up stations with their weather tables."""
    folder = tmp_path_factory.mktemp("rule_s")
    pashan, _ = made_up(0)
    pashan.to_csv(folder / "pashan.csv", index_label="ts")
    for sensor in (1, 2):
        f, table = made_up(sensor)
        f.to_csv(folder / f"features_{sensor}.csv", index_label="ts")
        table.to_csv(folder / f"weather_{sensor}.csv", date_format="%Y-%m-%dT%H:%M:%SZ")
    write_recorded(folder, *rule_s.evaluate_station(usable(station_features.read_features(folder / "pashan.csv"))))
    return folder


@pytest.fixture
def setup(world, monkeypatch, tmp_path):
    """rule_s.py pointed at the made-up world. Its results go to an empty folder."""
    monkeypatch.setattr(weather, "FROZEN", world / "pashan.csv")
    monkeypatch.setattr(station_features, "path_of", lambda sensor: world / f"features_{sensor}.csv")
    monkeypatch.setattr(station_weather, "table_of", lambda sensor: world / f"weather_{sensor}.csv")
    monkeypatch.setattr(rule_s, "STATIONS", {1: "One", 2: "Two"})
    monkeypatch.setattr(rule_s, "RESULTS", world)
    monkeypatch.setattr(rule_s, "RULE_W", tmp_path / "rule_w.txt")
    monkeypatch.setattr(rule_s, "REPORT", tmp_path / "rule_s.txt")
    monkeypatch.setattr(rule_s, "FOLDS", tmp_path / "rule_s_folds.csv")
    monkeypatch.setattr(frozen, "check", lambda path: "made-up sha256")
    monkeypatch.setattr(frozen, "name_of", lambda path: Path(path).name)
    return tmp_path


def rule_w_result(path, goes_in, day):
    """Rule W's result as rule_w.py writes it, for made-up numbers."""
    windows = pd.Index([1, 2], name="fold")
    mae = pd.DataFrame({"test_from": pd.to_datetime(["2026-01-01", "2026-03-01"], utc=True),
                        "test_to": pd.to_datetime(["2026-02-01", "2026-04-01"], utc=True),
                        "n": [10, 10], "mae": [5.0, 6.0], "bias": [0.1, 0.2]}, index=windows)
    band = pd.DataFrame({"coverage": [0.8, 0.8], "width": [10.0, 10.0]}, index=windows)
    same = pd.DataFrame({"mae": [7.0, 7.0]}, index=windows)
    path.write_text(rule_w.report(day, (mae, band), (mae, band), same, [("asked", "got", goes_in)],
                                  pd.DataFrame({"rows": [1]}), {}), encoding="utf-8")
    return path


def windows(n=(400,) * 6, mae=(9.0,) * 6, same=(10.0,) * 6, coverage=(0.8,) * 6):
    """(model, same as now, band) for six made-up windows."""
    index = pd.Index(range(1, 7), name="fold")
    return (pd.DataFrame({"n": n, "mae": mae, "bias": 0.0}, index=index), pd.DataFrame({"mae": same}, index=index),
            pd.DataFrame({"coverage": coverage, "width": 20.0}, index=index))


def verdicts(*args, **kwargs):
    return [ok for *_, ok in rule_s.conditions(*windows(*args, **kwargs))]


# ------------------------------------------------------------------ what rule W decided
@pytest.mark.parametrize("goes_in, day", [(True, 1), (True, 2), (False, 1), (False, 2)])
def test_rule_s_reads_weather_and_field_from_what_rule_w_writes(tmp_path, goes_in, day):
    assert rule_s.rule_w_says(rule_w_result(tmp_path / "rule_w.txt", goes_in, day)) == (goes_in, day)


def test_without_rule_ws_result_rule_s_stops(tmp_path):
    with pytest.raises(rule_s.Stop, match="rule W comes first"):
        rule_s.rule_w_says(tmp_path / "rule_w.txt")


@pytest.mark.parametrize("text", ["RULE W: the weather GOES IN\n",
                                  "weather field: previous_day1, chosen by the live check\n",
                                  "weather field: previous_day1, x\nRULE W: the weather GOES IN\nRULE W: the weather DOES NOT GO IN\n"])
def test_a_result_of_rule_w_that_is_not_clear_stops_rule_s(tmp_path, text):
    (tmp_path / "rule_w.txt").write_text(text)
    with pytest.raises(rule_s.Stop, match="does not say clearly"):
        rule_s.rule_w_says(tmp_path / "rule_w.txt")


# ------------------------------------------------------------------ the three conditions, each at its limit
def test_two_thousand_scored_hours_are_enough_and_one_less_is_not():
    assert verdicts(n=(400, 400, 300, 300, 300, 300))[0] is True          # 2,000
    assert verdicts(n=(400, 400, 300, 300, 300, 299))[0] is False         # 1,999


def test_exactly_three_percent_below_same_as_now_is_enough_and_less_is_not():
    assert verdicts(mae=(97.0,) * 6, same=(100.0,) * 6)[1] is True
    assert verdicts(mae=(97.0,) * 5 + (97.06,), same=(100.0,) * 6)[1] is False
    assert verdicts(mae=(80.0,) * 6, same=(100.0,) * 6)[1] is True


def test_the_band_needs_three_quarters_on_average_and_sixty_percent_in_its_worst_window():
    assert verdicts(coverage=(0.625, 0.875, 0.75, 0.75, 0.75, 0.75))[2] is True    # mean exactly 0.75
    assert verdicts(coverage=(0.625, 0.875, 0.75, 0.75, 0.75, 0.7))[2] is False    # mean below 0.75
    assert verdicts(coverage=(0.6, 0.875, 0.875, 0.875, 0.875, 0.875))[2] is True   # worst exactly 0.60
    assert verdicts(coverage=(0.59, 0.95, 0.95, 0.95, 0.95, 0.95))[2] is False      # worst below, mean fine


# ------------------------------------------------------------------ the rows of a station
def test_without_weather_a_station_keeps_v2s_21_columns(setup):
    assert len(feature_columns(rule_s.station_rows(1, None))) == 21


def test_with_weather_a_station_gets_its_own_table_in_rule_ws_field(setup, world):
    rows = rule_s.station_rows(1, 2)
    assert len(feature_columns(rows)) == 37
    own = weather.load(world / "weather_1.csv")
    expected = own["wind_speed_10m_previous_day2"].reindex(rows.index + weather.HORIZON + weather.HALF_HOUR)
    assert np.allclose(rows["target_wind_speed_10m"].to_numpy(), expected.to_numpy())
    other = weather.load(world / "weather_2.csv")["wind_speed_10m_previous_day2"]
    assert not np.allclose(rows["target_wind_speed_10m"].to_numpy(),
                           other.reindex(rows.index + weather.HORIZON + weather.HALF_HOUR).to_numpy())


def test_every_station_is_cut_into_pashans_weeks(setup):
    model, same, band = rule_s.evaluate_station(rule_s.station_rows(1, None).iloc[:-500])   # ends three weeks early
    for (start, end), (_, row) in zip(station_features.window_bounds(), model.iterrows()):
        assert start < row["test_from"] and row["test_to"] <= end
    assert list(model.index) == list(same.index) == list(band.index) == [1, 2, 3, 4, 5, 6]


# ------------------------------------------------------------------ v1.0 again, first
def test_without_an_option_pashan_gives_v1s_numbers_again(setup, capsys):
    assert rule_s.main([]) == 0
    assert "as recorded in v1.0" in capsys.readouterr().out


@pytest.mark.parametrize("which", ["ridge", "persistence", "band"])
def test_one_number_of_v1_that_does_not_come_out_again_stops_it(setup, world, tmp_path, monkeypatch, which):
    model, same, band = rule_s.recorded(world)
    {"ridge": model, "persistence": same, "band": band}[which].iloc[2, 1] += 1e-5     # n is column 0
    write_recorded(tmp_path, model, same, band)
    monkeypatch.setattr(rule_s, "RESULTS", tmp_path)
    with pytest.raises(rule_s.Stop, match="does not come out as recorded"):
        rule_s.v1_again()


# ------------------------------------------------------------------ the run
def test_the_run_writes_every_station_once_with_the_weather_rule_w_chose(setup, capsys):
    rule_w_result(rule_s.RULE_W, True, 1)
    assert rule_s.main(["--run"]) == 0
    text = rule_s.REPORT.read_text(encoding="utf-8")
    assert "weather: goes in, field previous_day1, as rule W decided" in text
    assert "== One (1): " in text and "== Two (2): " in text and "SERVED: " in text
    before = rule_s.REPORT.read_bytes(), rule_s.FOLDS.read_bytes()
    assert rule_s.main(["--run"]) == 1
    assert "run once" in capsys.readouterr().out
    assert (rule_s.REPORT.read_bytes(), rule_s.FOLDS.read_bytes()) == before


def test_without_weather_the_run_reads_no_weather_table(setup, monkeypatch):
    rule_w_result(rule_s.RULE_W, False, 1)
    monkeypatch.setattr(weather, "load", lambda path=None: pytest.fail("a weather table was read"))
    assert rule_s.main(["--run"]) == 0
    assert "weather: does not go in" in rule_s.REPORT.read_text(encoding="utf-8")


def test_the_folds_file_has_one_row_per_station_and_window_and_no_hour(setup):
    rule_w_result(rule_s.RULE_W, True, 1)
    rule_s.main(["--run"])
    table = pd.read_csv(rule_s.FOLDS)
    assert len(table) == 2 * 6
    assert list(table.columns) == ["station", "sensor", "fold", "n", "mae", "mae_same_as_now", "rmse", "bias",
                                   "coverage", "width", "test_from", "test_to"]


def test_a_station_that_fails_is_written_down_with_its_reasons(setup, monkeypatch):
    rule_w_result(rule_s.RULE_W, False, 1)
    monkeypatch.setattr(rule_s, "AT_LEAST", 10 ** 6)
    rule_s.main(["--run"])
    text = rule_s.REPORT.read_text(encoding="utf-8")
    assert "SERVED: 0 of 2: none" in text
    assert "NOT SERVED. It fails: at least 1000000 scored hours" in text and "FAIL  at least 1000000" in text


def test_nothing_is_written_when_v1_does_not_come_out_again(setup, monkeypatch):
    rule_w_result(rule_s.RULE_W, True, 1)
    def differs():
        raise rule_s.Stop("the ridge does not come out as recorded in v1.0")
    monkeypatch.setattr(rule_s, "v1_again", differs)
    assert rule_s.main(["--run"]) == 1
    assert not rule_s.REPORT.exists() and not rule_s.FOLDS.exists()


def test_nothing_is_written_without_rule_ws_result(setup):
    assert rule_s.main(["--run"]) == 1
    assert not rule_s.REPORT.exists() and not rule_s.FOLDS.exists()


@pytest.mark.parametrize("not_frozen", ["rule_w.txt", "features_2.csv", "weather_2.csv"])
def test_nothing_is_scored_when_a_file_it_reads_is_not_frozen(setup, monkeypatch, not_frozen):
    rule_w_result(rule_s.RULE_W, True, 1)
    def check(path):
        if Path(path).name == not_frozen:
            raise frozen.NotFrozen(f"{not_frozen} is not frozen")
        return "made-up sha256"
    monkeypatch.setattr(frozen, "check", check)
    monkeypatch.setattr(rule_s, "evaluate_station", lambda rows: pytest.fail("something was scored"))
    assert rule_s.main(["--run"]) == 1
    assert not rule_s.REPORT.exists() and not rule_s.FOLDS.exists()
