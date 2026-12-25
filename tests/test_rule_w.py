"""Tests for rule W. The PM2.5 and the weather here are made up; the real weather table is never read.

    pytest tests/test_rule_w.py -v

That v2 comes out as 8.911 again is not a test, because the frozen file is not in git: `python -m aqi.rule_w.rule_w`
shows it, and --run stops if it does not.
"""

import numpy as np
import pandas as pd
import pytest

import weather
from aqi import frozen
from aqi.modelling.splits import walk_forward
from aqi.rule_w import rule_w
from dataset import feature_columns, make_features, usable

HOURS = pd.date_range("2025-02-18 19:30", "2026-11-12 23:30", freq="h", tz="UTC")


@pytest.fixture(scope="module")
def made_up():
    """(feature table, weather table): PM2.5 is 60 minus twice the wind of that hour, plus noise. So the wind
    of the target hour says almost everything, and the past of PM2.5 alone says little."""
    rng = np.random.default_rng(0)
    wind = pd.Series(rng.uniform(0, 20, len(HOURS) + 48),
                     index=pd.date_range(HOURS[0] + weather.HALF_HOUR, periods=len(HOURS) + 48, freq="h"))
    table = pd.DataFrame({f"{v}_previous_day{d}": rng.uniform(0, 1, len(wind)) for d in weather.DAYS
                          for v in weather.VARIABLES}, index=wind.index)
    table["wind_speed_10m_previous_day1"] = wind                              # previous_day2 knows nothing
    pm = pd.Series(60 - 2 * wind.loc[HOURS + weather.HALF_HOUR].to_numpy() + rng.normal(0, 1, len(HOURS)), index=HOURS)
    f = make_features(pm, pm)
    f["was_filled"] = False
    return f, table


# ------------------------------------------------------------------ the columns
def test_the_rows_stay_the_same_and_get_sixteen_columns_more(made_up):
    rows = usable(made_up[0])
    more = rule_w.with_weather(rows, made_up[1], 1)
    assert more.index.equals(rows.index) and len(feature_columns(rows)) == 21 and len(feature_columns(more)) == 37
    pd.testing.assert_frame_equal(more[rows.columns], rows)


def test_the_weather_of_the_target_hour_helps_when_it_knows_something(made_up):
    rows = usable(made_up[0])
    folds = walk_forward(rows.index)
    v2, _ = rule_w.score(rows, folds, "v2")
    knows, _ = rule_w.score(rule_w.with_weather(rows, made_up[1], 1), folds, "day 1")
    noise, _ = rule_w.score(rule_w.with_weather(rows, made_up[1], 2), folds, "day 2")
    assert v2["mae"].mean() > 9 and knows["mae"].mean() < 1
    assert noise["mae"].mean() > 9                             # the other field is really another field


def test_one_missing_hour_of_weather_stops_the_work(made_up):
    rows, table = usable(made_up[0]), made_up[1].copy()
    table.iloc[5000, 0] = np.nan
    with pytest.raises(ValueError, match="no complete weather"):
        rule_w.with_weather(rows, table, 1)


# ------------------------------------------------------------------ the three conditions
def maes(*values):
    return pd.Series(values, index=range(1, 7), dtype=float)


V2 = maes(16.269, 9.762, 8.575, 4.728, 4.469, 9.665)


def outcome(new):
    return [ok for *_, ok in rule_w.conditions(V2, new)]


def test_all_three_conditions_can_hold():
    assert outcome(V2 * 0.95) == [True, True, True]


def test_a_gain_below_two_percent_is_not_enough():
    assert outcome(V2 * 0.985) == [False, True, True]


def test_exactly_the_limit_passes():
    assert outcome(V2 - (V2.mean() - rule_w.MEAN_AT_MOST) - 1e-12)[0]


def test_better_in_three_windows_is_not_enough_and_the_same_is_not_better():
    assert outcome(V2 + maes(-3, -2, -2, 0, 0.1, 0.1)) == [True, False, True]
    assert outcome(V2 + maes(-3, -2, -2, 0, -0.1, 0.1)) == [True, True, True]


def test_a_worse_winter_fails_however_good_the_rest_is():
    assert outcome(V2 + maes(0.001, -3, -3, -2, -2, -3)) == [True, True, False]
    assert outcome(V2 + maes(0, -3, -3, -2, -2, -3))[2]


# ------------------------------------------------------------------ what must hold before
def test_the_field_comes_from_the_live_check_and_from_nowhere_else(tmp_path):
    path = tmp_path / "check.txt"
    with pytest.raises(rule_w.Stop, match="live check comes first"):
        rule_w.chosen_day(path)
    path.write_text("not too much\nrule W uses previous_day1\n")
    assert rule_w.chosen_day(path) == 1
    path.write_text("TOO MUCH: x\nrule W uses previous_day2\n")
    assert rule_w.chosen_day(path) == 2
    path.write_text("something else\n")
    with pytest.raises(rule_w.Stop, match="does not say"):
        rule_w.chosen_day(path)


def test_the_rule_reads_the_field_from_a_report_of_the_live_check_itself():
    from aqi.rule_w import weather_live_compare as live
    text = live.report.__code__.co_consts
    assert any("rule W uses previous_day" in str(c) for c in text)


def scores(mae, coverage=0.8):
    folds = pd.RangeIndex(1, 7, name="fold")
    first = pd.date_range("2025-12-11", periods=6, freq="56D", tz="UTC")
    return (pd.DataFrame({"n": 900, "mae": list(mae), "rmse": 1.0, "bias": 0.1, "test_from": first,
                          "test_to": first + pd.Timedelta("55D"), "model": "x"}, index=folds),
            pd.DataFrame({"n": 900, "coverage": coverage, "width": 30.0}, index=folds))


def test_v2_must_come_out_as_recorded_in_every_window():
    rule_w.must_be_the_same(scores(V2), scores(V2))
    with pytest.raises(rule_w.Stop, match="as recorded"):
        rule_w.must_be_the_same(scores(V2 + maes(0, 0, 0, 0, 0, 0.0001)), scores(V2))
    with pytest.raises(rule_w.Stop, match="as recorded"):
        rule_w.must_be_the_same(scores(V2), scores(V2, coverage=0.801))


def test_the_recorded_numbers_are_those_of_v1():
    mae, band = rule_w.recorded()
    assert mae["mae"].mean().round(3) == 8.911 and mae["n"].sum() == 5532
    assert band["coverage"].mean().round(3) == 0.814


# ------------------------------------------------------------------ the early-saved hours
def test_rows_that_use_an_hour_corrected_later_are_found(made_up):
    f = made_up[0].iloc[:600]
    now = f["value"].copy()
    now.iloc[400] += 5
    now.iloc[401] += 0.01                                      # rounding is not a correction
    early = rule_w.early_rows(f, now)
    changed = f.index[400]
    assert early.index[early["value"]].tolist() == [changed]
    assert early.index[early["y"]].tolist() == [changed - pd.Timedelta("24h")]
    assert early.index.max() == changed + pd.Timedelta("168h")


def test_the_early_table_splits_the_last_window_into_two_parts(made_up):
    rows = usable(made_up[0])
    folds = walk_forward(rows.index)
    last = folds[-1][1]
    forecast = rows["y"] + 1.0
    forecast[last[:10]] += 3.0
    t = rule_w.early_table(rows, folds, last[:10], {"v2": forecast})
    assert t["rows"].tolist() == [len(last), 10, len(last) - 10]
    assert t["v2"].tolist() == pytest.approx([1 + 30 / len(last), 4, 1])


# ------------------------------------------------------------------ the run
@pytest.fixture
def ready(monkeypatch, tmp_path, made_up):
    """Everything --run needs, made up, and an empty results folder."""
    f, table = made_up
    rows = usable(f)
    folds = walk_forward(rows.index)
    for name in ("LIVE_CHECK", "EARLY_ROWS", "REPORT", "FOLDS"):
        monkeypatch.setattr(rule_w, name, tmp_path / getattr(rule_w, name).name)
    rule_w.LIVE_CHECK.write_text("rule W uses previous_day1\n")
    pd.DataFrame({"y": True}, index=folds[-1][1][:10]).to_csv(rule_w.EARLY_ROWS, index_label="ts")
    monkeypatch.setattr(rule_w.frozen, "check", lambda path: "f" * 64)
    monkeypatch.setattr(rule_w.frozen, "name_of", lambda path: path.name)
    monkeypatch.setattr(rule_w, "load_frozen", lambda: f)
    monkeypatch.setattr(rule_w, "recorded", lambda: rule_w.score(rows, folds, "v2"))
    monkeypatch.setattr(weather, "load", lambda: table)
    return tmp_path


def test_the_run_writes_every_window_and_every_condition(ready, capsys):
    assert rule_w.main(["--run"]) == 0
    text = rule_w.REPORT.read_text()
    assert text.count("PASS") == 3 and "RULE W: the weather GOES IN" in text
    assert "previous_day1, chosen by the live check" in text and "with an early-saved hour" in text
    saved = pd.read_csv(rule_w.FOLDS)
    assert saved.groupby("model").size().to_dict() == {"v2": 6, "with weather": 6}


def test_a_failed_rule_is_written_down_just_the_same(ready):
    rule_w.LIVE_CHECK.write_text("rule W uses previous_day2\n")                # in this made-up world: only noise
    assert rule_w.main(["--run"]) == 0
    text = rule_w.REPORT.read_text()
    assert "FAIL  mean MAE" in text and "RULE W: the weather DOES NOT GO IN" in text


def test_the_rule_is_run_once(ready, capsys):
    assert rule_w.main(["--run"]) == 0
    before = rule_w.REPORT.read_text()
    assert rule_w.main(["--run"]) == 1
    assert "It is run once" in capsys.readouterr().out and rule_w.REPORT.read_text() == before


def test_before_the_live_check_the_weather_is_not_even_read(ready, monkeypatch, capsys):
    rule_w.LIVE_CHECK.unlink()
    monkeypatch.setattr(weather, "load", lambda: pytest.fail("the weather was read"))
    assert rule_w.main(["--run"]) == 1
    assert "live check comes first" in capsys.readouterr().out and not rule_w.REPORT.exists()


def test_a_changed_file_stops_the_run_and_nothing_is_written(ready, monkeypatch, capsys):
    def changed(path):
        raise frozen.NotFrozen("weather_gfs_pashan.csv is not the frozen file")

    monkeypatch.setattr(rule_w.frozen, "check", changed)
    assert rule_w.main(["--run"]) == 1
    assert "not the frozen file" in capsys.readouterr().out
    assert not rule_w.REPORT.exists() and not rule_w.FOLDS.exists()


def test_without_an_option_only_v2_is_made_again_and_no_weather_is_read(ready, monkeypatch, capsys):
    monkeypatch.setattr(weather, "load", lambda: pytest.fail("the weather was read"))
    assert rule_w.main([]) == 0
    assert "21 columns" in capsys.readouterr().out and not rule_w.REPORT.exists()


def test_no_measured_value_is_written_into_a_result(ready):
    rule_w.main(["--run"])
    assert "y" not in pd.read_csv(rule_w.FOLDS).columns and len(pd.read_csv(rule_w.FOLDS)) == 12


def test_a_result_of_the_live_check_that_is_not_frozen_stops_the_run(ready, monkeypatch, capsys):
    def only_the_live_check(path):
        if path == rule_w.LIVE_CHECK:
            raise frozen.NotFrozen(f"{path.name} is not in data/SHA256SUMS")
        return "f" * 64

    monkeypatch.setattr(rule_w.frozen, "check", only_the_live_check)
    monkeypatch.setattr(weather, "load", lambda: pytest.fail("the weather was read"))
    assert rule_w.main(["--run"]) == 1
    assert "weather_live_check.txt is not in data/SHA256SUMS" in capsys.readouterr().out
    assert not rule_w.REPORT.exists() and not rule_w.FOLDS.exists()


def test_the_result_names_the_fingerprint_of_the_live_checks_result(ready):
    rule_w.main(["--run"])
    assert f"sha256 {'f' * 64}  weather_live_check.txt" in rule_w.REPORT.read_text()
