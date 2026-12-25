"""Tests for the measurement of the field the hourly job reads. Every number here is made up.

    pytest tests/test_weather_live_field.py -v

No internet, and never the real snapshots: the script reads them once, with --run.
"""

import json

import pandas as pd
import pytest

import weather
from aqi import frozen
from aqi.rule_w import weather_live_compare as wlc
from aqi.rule_w import weather_live_field as field
from test_weather_live_compare import LATE, ONES, answer

DAY1 = "_previous_day1"


def write(folder, asked_at, latest=None, day1=None, far=None):
    """One snapshot file. `latest` replaces values in the latest forecast and `day1` in previous_day1;
    `far` replaces values in previous_day1 only in the hours 23 and more ahead."""
    asked_at = pd.Timestamp(asked_at)
    folder.mkdir(parents=True, exist_ok=True)
    previous = answer(asked_at.date(), 3, (DAY1,), **(day1 or {}))
    other = answer(asked_at.date(), 3, ("_previous_day2",), temperature_2m=-40.0)      # never read
    previous["hourly"].update({name: values for name, values in other["hourly"].items() if name != "time"})
    is_far = wlc.hours_ahead(asked_at, pd.to_datetime(previous["hourly"]["time"], utc=True)) >= 23
    for name, value in (far or {}).items():
        near = previous["hourly"][name + DAY1]
        previous["hourly"][name + DAY1] = [value if f else old for f, old in zip(is_far, near)]
    body = {"asked_at": asked_at.isoformat(), "model": "gfs_global",
            "latest": answer(asked_at.date(), 3, **(latest or {})), "previous": previous}
    path = folder / f"{asked_at:%Y-%m-%dT%H%M%S}Z.json"
    path.write_text(json.dumps(body))
    return path


@pytest.fixture
def places(monkeypatch, tmp_path):
    """Both scripts' files in an empty folder; every file counts as frozen; every column's spread is 10."""
    monkeypatch.setattr(wlc, "SNAPSHOTS", tmp_path / "snapshots")
    monkeypatch.setattr(wlc, "ARCHIVE", tmp_path / "archive.json")
    monkeypatch.setattr(wlc, "RESULT", tmp_path / "live_check.txt")
    monkeypatch.setattr(field, "RESULT", tmp_path / "field.txt")
    monkeypatch.setattr(frozen, "check", lambda path: "f" * 64)
    monkeypatch.setattr(frozen, "check_folder", lambda folder: "e" * 64)
    monkeypatch.setattr(weather, "load", lambda: None)
    monkeypatch.setattr(pd, "read_csv", lambda *a, **k: pd.DataFrame({"y": []}, index=pd.DatetimeIndex([], name="ts")))
    monkeypatch.setattr(wlc, "spread_in_training", lambda table, rows: ONES * 10)
    return tmp_path


def live_check(odd=0, **changes):
    """48 made-up snapshots and the archive, then the live check itself, as on 19 December. `changes` go to
    write(). With `odd`, only the first `odd` snapshots get them."""
    for i, asked_at in enumerate(pd.date_range("2026-12-16T12:02Z", periods=48, freq="h")):
        write(wlc.SNAPSHOTS, asked_at, **(changes if not odd or i < odd else {}))
    wlc.ARCHIVE.write_text(json.dumps({"asked_at": LATE.isoformat(), "model": "gfs_global",
                                       "answer": answer("2026-12-16", 6, (DAY1,))}))
    assert wlc.main(["--compare"]) == 0


def measured(**changes):
    """The live check, then the measurement. Returns the result's text."""
    live_check(**changes)
    assert field.main(["--run"]) == 0
    return field.RESULT.read_text()


def numbers(text, name):
    """A row of the result's table: the live check, previous_day1 that decides, previous_day1 reported."""
    [row] = [line.split() for line in text.splitlines() if line.startswith(name)]
    return [float(x) for x in row[-3:]]


# ------------------------------------------------------------------ what is read
def test_the_field_is_previous_day1_as_it_was_in_the_snapshot(places):
    path = write(wlc.SNAPSHOTS, "2026-12-16T12:02Z", latest={"temperature_2m": 25.0}, day1={"temperature_2m": 21.0})
    latest, day1 = field.tables(path.name)
    assert set(latest["temperature_2m"]) == {25.0} and set(day1["temperature_2m"]) == {21.0}
    [as_read] = field.as_the_job_reads([wlc.read(path)])
    assert set(as_read.forecast["temperature_2m"]) == {21.0} and as_read.asked_at == wlc.read(path).asked_at


def test_without_run_nothing_is_measured(places, monkeypatch, capsys):
    write(wlc.SNAPSHOTS, "2026-12-16T12:02Z", day1={"temperature_2m": 33.0})
    monkeypatch.setattr(wlc, "pairs", lambda *a: pytest.fail("a difference was worked out"))
    assert field.main([]) == 0
    shown = capsys.readouterr().out
    assert "Nothing is measured without --run" in shown and "33" not in shown and not field.RESULT.exists()


# ------------------------------------------------------------------ the numbers and the limits
def test_a_small_difference_is_inside_the_limits(places):
    text = measured(day1={"temperature_2m": 20.5})
    assert "snapshots used 48" in text and "144 that decide, 192 reported" in text
    assert numbers(text, "temperature_2m") == [0.0, 0.05, 0.05]
    assert "inside the limits: the hourly job reads previous_day1, as planned" in text and "OUTSIDE" not in text


def test_a_large_difference_is_outside_the_limits_and_says_why(places):
    text = measured(day1={"temperature_2m": 23.0})
    assert "OUTSIDE THE LIMITS: temperature_2m, 0.300, is above 0.25" in text
    assert "inside the limits" not in text and "it is decided anew" in text


def test_many_small_differences_together_are_outside_the_limits(places):
    text = measured(day1={"temperature_2m": 22.0, "relative_humidity_2m": 52.0, "precipitation": 2.0,
                          "cloud_cover": 42.0, "surface_pressure": 947.0})       # five columns at 0.2, three at 0
    assert "OUTSIDE THE LIMITS: the average of the eight, 0.125, is above 0.10" in text
    assert "is above 0.25" not in text and "inside the limits" not in text


def test_exactly_at_a_limit_it_is_still_inside(places):
    text = measured(day1={"temperature_2m": 22.5})
    assert numbers(text, "temperature_2m")[1] == 0.25 and "inside the limits" in text


def test_the_limits_are_the_live_checks_own(places):
    text = measured()
    assert "limits, the live check's own: average above 0.10, or any one above 0.25" in text
    assert (wlc.LIMIT_MEAN, wlc.LIMIT_ONE) == (0.10, 0.25)


def test_a_difference_in_the_latest_forecast_alone_does_not_count(places):
    text = measured(latest={"temperature_2m": 20.5})
    assert numbers(text, "temperature_2m") == [0.05, 0.0, 0.0] and "inside the limits" in text


def test_only_the_hours_20_to_22_decide(places):
    text = measured(far={"temperature_2m": 23.0})
    assert numbers(text, "temperature_2m") == [0.0, 0.0, 0.3] and "inside the limits" in text


# ------------------------------------------------------------------ what stops it
def test_the_live_checks_numbers_must_come_out_again_first(places, capsys):
    live_check(latest={"temperature_2m": 20.5})
    wlc.RESULT.write_text(wlc.RESULT.read_text().replace("0.05", "0.06"))
    assert field.main(["--run"]) == 1
    assert "the live check's numbers do not come out again: temperature_2m" in capsys.readouterr().out
    assert not field.RESULT.exists()


def test_if_the_live_check_chose_previous_day2_nothing_is_measured(places, capsys):
    live_check(latest={"temperature_2m": 23.0})
    assert "rule W uses previous_day2" in wlc.RESULT.read_text()
    assert field.main(["--run"]) == 1
    assert "the live check did not choose previous_day1" in capsys.readouterr().out and not field.RESULT.exists()


def test_a_file_that_is_not_the_frozen_one_stops_it_and_no_number_is_shown(places, monkeypatch, capsys):
    def changed(path):
        raise frozen.NotFrozen(f"{path.name} is not the frozen file")

    live_check(day1={"temperature_2m": 23.0})
    capsys.readouterr()
    monkeypatch.setattr(frozen, "check", changed)
    assert field.main(["--run"]) == 1
    shown = capsys.readouterr().out
    assert shown.startswith("stopped: archive.json is not the frozen file") and "0.3" not in shown
    assert not field.RESULT.exists()


def test_the_measurement_is_made_once(places, capsys):
    before = measured(day1={"temperature_2m": 20.5})
    assert field.main(["--run"]) == 1
    assert field.RESULT.read_text() == before and "made once" in capsys.readouterr().out


def test_the_result_names_the_fingerprints_of_what_it_read(places):
    text = measured()
    assert f"sha256 {'e' * 64}  list of the snapshots" in text and text.count("sha256 " + "f" * 64) == 4
    assert f"sha256 {'f' * 64}  the live check's result" in text


# ------------------------------------------------------------------ reported: is it the latest forecast?
def test_when_the_two_are_the_same_everywhere_it_says_so(places):
    text = measured()
    assert "snapshots 48: the same in every value 48, not the same 0" in text
    assert "hours 144: not the same 0" in text and "values 1008: not the same 0" in text
    assert "in the 144 hours that are the same, both are the archive's final value in 144" in text


@pytest.mark.parametrize("changes, words", [
    ({"day1": {"temperature_2m": 20.5, "cloud_cover": 45.0}}, "the latest forecast only 6, previous_day1 only 0, neither 0"),
    ({"latest": {"temperature_2m": 20.5}}, "the latest forecast only 0, previous_day1 only 6, neither 0"),
    ({"latest": {"temperature_2m": 20.5}, "day1": {"temperature_2m": 21.0}},
     "the latest forecast only 0, previous_day1 only 0, neither 6")])
def test_where_the_two_differ_it_counts_which_one_is_the_archives_final_value(places, changes, words):
    text = measured(odd=2, **changes)
    assert "snapshots 48: the same in every value 46, not the same 2 (asked 16 Dec 12:02, 16 Dec 13:02 UTC)" in text
    assert "hours 144: not the same 6" in text and f"in the 6 hours that are not the same, the archive's final value is: {words}" in text
    assert "in the 138 hours that are the same, both are the archive's final value in 138" in text


def test_it_counts_every_value_that_is_not_the_same(places):
    text = measured(odd=2, day1={"temperature_2m": 20.5, "cloud_cover": 45.0})
    assert "values 1008: not the same 12" in text
