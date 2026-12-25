"""Tests for the comparison of the weather live check. Every number here is made up.

    pytest tests/test_weather_live_compare.py -v

No internet, and never the real snapshots: they are compared once, after the set closes.
"""

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest
import requests

import weather
from aqi import frozen
from aqi.rule_w import weather_live_compare as wlc

PLAIN = {"temperature_2m": 20.0, "relative_humidity_2m": 50.0, "precipitation": 0.0, "cloud_cover": 40.0,
         "surface_pressure": 945.0, "wind_speed_10m": 10.0, "wind_direction_10m": 270.0}
LATE = pd.Timestamp("2026-12-19T14:30Z")
ONES = pd.Series(1.0, index=weather.COLUMNS)


def answer(first_day, days, suffixes=("",), **changes):
    """An API answer with the same weather in every hour. `changes` replace a variable's value."""
    hours = pd.date_range(first_day, periods=24 * days, freq="h")
    values = {**PLAIN, **changes}
    return {"latitude": 18.5, "longitude": 73.8, "elevation": 589.0, "utc_offset_seconds": 0,
            "hourly": {"time": hours.strftime("%Y-%m-%dT%H:%M").tolist(),
                       **{v + s: [values[v]] * len(hours) for v in PLAIN for s in suffixes}}}


def write(folder, asked_at, **changes):
    """One snapshot file, as weather_live_check.py writes it."""
    asked_at = pd.Timestamp(asked_at)
    folder.mkdir(parents=True, exist_ok=True)
    body = {"asked_at": asked_at.isoformat(), "model": "gfs_global",
            "latest": answer(asked_at.date(), 3, **changes),
            "previous": answer(asked_at.date(), 3, ("_previous_day1", "_previous_day2"))}
    path = folder / f"{asked_at:%Y-%m-%dT%H%M%S}Z.json"
    path.write_text(json.dumps(body))
    return path


def archive_table(**changes):
    return wlc.forecast_table(answer("2026-12-16", 6, ("_previous_day1",), **changes), "_previous_day1")


@pytest.fixture
def places(monkeypatch, tmp_path):
    """The script's files, moved to an empty folder."""
    monkeypatch.setattr(wlc, "SNAPSHOTS", tmp_path / "snapshots")
    monkeypatch.setattr(wlc, "ARCHIVE", tmp_path / "archive.json")
    monkeypatch.setattr(wlc, "RESULT", tmp_path / "result.txt")
    return tmp_path


# ------------------------------------------------------------------ counting
def test_a_late_snapshot_counts_for_the_clock_hour_it_was_asked_in(tmp_path):
    used = wlc.counted([wlc.read(write(tmp_path, "2026-12-16T16:48:30Z"))])
    assert [s.asked_at.hour for s in used] == [16]
    assert 16 not in wlc.missing_hours(used) and len(wlc.missing_hours(used)) == 23


def test_of_several_snapshots_in_one_clock_hour_only_the_first_is_used(tmp_path):
    for t in ("2026-12-16T11:54Z", "2026-12-16T11:02Z", "2026-12-16T11:29Z", "2026-12-17T11:02Z"):
        write(tmp_path, t)
    used = wlc.counted(wlc.read_all(tmp_path)[0])
    assert [f"{s.asked_at:%d %H:%M}" for s in used] == ["16 11:02", "17 11:02"]


def test_a_snapshot_after_the_set_has_closed_is_not_used(tmp_path):
    write(tmp_path, "2026-12-19T12:59:59Z")
    write(tmp_path, "2026-12-19T13:00:00Z")
    used = wlc.counted(wlc.read_all(tmp_path)[0])
    assert [s.asked_at.hour for s in used] == [12]


@pytest.mark.parametrize("damage, reason", [
    (lambda b: b.update(model="icon_global"), "icon_global"),
    (lambda b: b["latest"].update(utc_offset_seconds=19800), "UTC"),
    (lambda b: b["latest"]["hourly"]["cloud_cover"].__setitem__(3, None), "missing"),
    (lambda b: b["previous"]["hourly"].pop("precipitation_previous_day2"), "precipitation_previous_day2"),
])
def test_a_file_that_cannot_be_used_is_named_with_its_reason_and_not_counted(tmp_path, damage, reason):
    path = write(tmp_path, "2026-12-16T11:02Z")
    body = json.loads(path.read_text())
    damage(body)
    path.write_text(json.dumps(body))
    good, bad = wlc.read_all(tmp_path)
    assert good == [] and reason in bad[path.name]


def test_a_half_written_file_is_named_too(tmp_path):
    path = write(tmp_path, "2026-12-16T11:02Z")
    path.write_text(path.read_text()[:500])
    assert list(wlc.read_all(tmp_path)[1]) == [path.name]


def test_counting_shows_no_difference(places, monkeypatch, capsys):
    write(wlc.SNAPSHOTS, "2026-12-16T11:02Z", temperature_2m=33.0)
    monkeypatch.setattr(wlc, "pairs", lambda *a: pytest.fail("a difference was worked out"))
    assert wlc.main([]) == 0
    shown = capsys.readouterr().out
    assert "clock hours with a snapshot  : 1 of 36 needed" in shown
    assert "33" not in shown and "temperature" not in shown


# ------------------------------------------------------------------ which hours are compared
def test_hours_ahead_are_counted_from_the_real_time_of_asking():
    noon = pd.DatetimeIndex(["2026-12-17T12:00Z", "2026-12-17T13:00Z"])
    assert wlc.hours_ahead(pd.Timestamp("2026-12-16T16:02:00Z"), noon).tolist() == [20, 21]
    assert wlc.hours_ahead(pd.Timestamp("2026-12-16T16:48:30Z"), noon).tolist() == [19, 20]


def test_an_archive_value_is_final_eight_hours_after_the_start_of_its_run():
    hours = pd.DatetimeIndex(["2026-12-20T11:00Z", "2026-12-20T12:00Z"])       # runs of 06:00 and 12:00 on the 19th
    assert wlc.is_final(hours, wlc.ARCHIVE_FROM).tolist() == [True, False]
    assert wlc.is_final(hours, pd.Timestamp("2026-12-19T13:59Z")).tolist() == [False, False]


def test_every_deciding_hour_is_final_when_the_archive_may_first_be_asked():
    for minute in range(60):                                                    # the last clock hour of the set
        asked_at = pd.Timestamp("2026-12-19T12:00:59Z") + pd.Timedelta(minutes=minute)
        hours = pd.date_range("2026-12-19", periods=72, freq="h", tz="UTC")
        deciding = hours[np.isin(wlc.hours_ahead(asked_at, hours), wlc.DECIDE)]
        assert len(deciding) == 3 and wlc.is_final(deciding, wlc.ARCHIVE_FROM).all()


def test_each_snapshot_gives_three_hours_that_decide_and_four_that_are_reported(tmp_path):
    used = [wlc.read(write(tmp_path, "2026-12-16T11:02Z")), wlc.read(write(tmp_path, "2026-12-17T16:48Z"))]
    differences, left_out = wlc.pairs(used, archive_table(), LATE)
    assert left_out == 0 and differences.groupby("snapshot")["ahead"].apply(list).tolist() == [[*range(20, 27)]] * 2


def test_reported_hours_that_are_not_final_are_left_out_and_counted(tmp_path):
    used = [wlc.read(write(tmp_path, "2026-12-19T12:02Z"))]                     # 23 to 26 ahead: 11:00 to 14:00
    differences, left_out = wlc.pairs(used, archive_table(), wlc.ARCHIVE_FROM)
    assert left_out == 3 and differences["ahead"].tolist() == [20, 21, 22, 23]


def test_a_deciding_hour_without_a_final_value_stops_the_work(tmp_path):
    used = [wlc.read(write(tmp_path, "2026-12-19T12:02Z"))]
    with pytest.raises(ValueError, match="decides"):
        wlc.pairs(used, archive_table(), pd.Timestamp("2026-12-19T10:00Z"))


# ------------------------------------------------------------------ the numbers and the limits
def test_the_difference_is_divided_by_the_spread_of_the_column(tmp_path):
    used = [wlc.read(write(tmp_path, "2026-12-16T11:02Z", temperature_2m=21.0, cloud_cover=30.0))]
    differences, _ = wlc.pairs(used, archive_table(), LATE)
    spread = ONES.copy()
    spread["temperature_2m"], spread["cloud_cover"] = 4.0, 50.0
    got = wlc.ratios(differences, spread, wlc.DECIDE)
    assert got["temperature_2m"] == pytest.approx(0.25) and got["cloud_cover"] == pytest.approx(0.2)
    assert got.drop(["temperature_2m", "cloud_cover"]).abs().max() == pytest.approx(0)


def test_differences_of_opposite_sign_do_not_cancel(tmp_path):
    used = [wlc.read(write(tmp_path, "2026-12-16T11:02Z", temperature_2m=22.0)),
            wlc.read(write(tmp_path, "2026-12-16T12:02Z", temperature_2m=18.0))]
    differences, _ = wlc.pairs(used, archive_table(), LATE)
    assert wlc.ratios(differences, ONES, wlc.DECIDE)["temperature_2m"] == pytest.approx(2.0)


def test_only_the_hours_20_to_22_decide(tmp_path):
    path = write(tmp_path, "2026-12-16T11:02Z")
    body = json.loads(path.read_text())
    body["latest"]["hourly"]["temperature_2m"][34] = 99.0                        # 10:00 the next day: 23 ahead
    path.write_text(json.dumps(body))
    differences, _ = wlc.pairs([wlc.read(path)], archive_table(), LATE)
    assert wlc.ratios(differences, ONES, wlc.DECIDE)["temperature_2m"] == 0
    assert wlc.ratios(differences, ONES, wlc.REPORT)["temperature_2m"] == pytest.approx(79 / 4)


def test_a_wind_of_359_and_one_of_1_degree_are_almost_the_same(tmp_path):
    used = [wlc.read(write(tmp_path, "2026-12-16T11:02Z", wind_direction_10m=359.0))]
    differences, _ = wlc.pairs(used, archive_table(wind_direction_10m=1.0), LATE)
    got = wlc.ratios(differences, ONES, wlc.DECIDE)
    assert got["wind_east"] == pytest.approx(0.349, abs=0.001) and got["wind_north"] == pytest.approx(0)


def test_at_the_limits_it_is_not_too_much():
    flat = pd.Series(0.10, index=weather.COLUMNS)
    assert wlc.too_much(flat, 36, []) == []
    one_high = pd.Series(0.0, index=weather.COLUMNS)
    one_high["precipitation"] = 0.25
    assert wlc.too_much(one_high, 36, []) == []


@pytest.mark.parametrize("values, n, missing, words", [
    ([0.11] * 8, 36, [], "average"),
    ([0.26] + [0.0] * 7, 36, [], "temperature_2m"),
    ([0.0] * 8, 35, [], "35 clock hours"),
    ([0.0] * 8, 36, [21], "21"),
])
def test_each_limit_alone_is_enough_to_be_too_much(values, n, missing, words):
    reasons = wlc.too_much(pd.Series(values, index=weather.COLUMNS), n, missing)
    assert len(reasons) == 1 and words in reasons[0]


def test_the_spread_is_taken_over_the_hours_the_rows_are_forecast_for():
    hours = pd.date_range("2026-01-10", periods=72, freq="h", tz="UTC")
    table = pd.DataFrame({f"{v}_previous_day1": 1.0 for v in PLAIN}, index=hours)
    table["temperature_2m_previous_day1"] = np.arange(72.0)
    rows = pd.DatetimeIndex(["2026-01-10T02:30Z", "2026-01-10T04:30Z"])          # targets: 27 and 29
    assert wlc.spread_in_training(table, rows)["temperature_2m"] == pytest.approx(np.std([27, 29], ddof=1))


# ------------------------------------------------------------------ once, and not too early
def test_the_archive_is_not_asked_before_its_values_are_final(places, monkeypatch, capsys):
    write(wlc.SNAPSHOTS, "2026-12-16T11:02Z")
    monkeypatch.setattr(weather, "ask", lambda *a: pytest.fail("the archive was asked"))
    assert wlc.save_archive(datetime(2026, 12, 19, 13, 59, tzinfo=timezone.utc)) == 1
    assert not wlc.ARCHIVE.exists() and "not before 19 Dec 14:00 UTC" in capsys.readouterr().out


def test_the_archive_is_asked_for_all_days_the_snapshots_look_ahead_to(places, monkeypatch):
    write(wlc.SNAPSHOTS, "2026-12-16T11:02Z")
    write(wlc.SNAPSHOTS, "2026-12-19T12:02Z")
    asked = []
    monkeypatch.setattr(weather, "ask", lambda a, b: asked.append((str(a), str(b))) or answer(a, 1, ("_previous_day1",)))
    assert wlc.save_archive(LATE) == 0
    assert asked == [("2026-12-17", "2026-12-20")]
    with pytest.raises(FileExistsError):
        wlc.save_archive(LATE)                                                   # a saved archive stays


def test_a_failed_request_saves_no_archive(places, monkeypatch):
    write(wlc.SNAPSHOTS, "2026-12-16T11:02Z")

    def refuse(*a):
        raise requests.HTTPError("429")

    monkeypatch.setattr(weather, "ask", refuse)
    assert wlc.save_archive(LATE) == 1 and not wlc.ARCHIVE.exists()


def test_without_the_archive_there_is_no_comparison(places, capsys):
    write(wlc.SNAPSHOTS, "2026-12-16T11:02Z")
    assert wlc.main(["--compare"]) == 1
    assert not wlc.RESULT.exists() and "--archive comes first" in capsys.readouterr().out


def whole_set(places, monkeypatch, frozen_check=None, **changes):
    """48 made-up snapshots, the archive, the weather table and the frozen file, then --compare."""
    for asked_at in pd.date_range("2026-12-16T12:02Z", periods=48, freq="h"):
        write(wlc.SNAPSHOTS, asked_at, **changes)
    wlc.ARCHIVE.write_text(json.dumps({"asked_at": LATE.isoformat(), "model": "gfs_global",
                                       "answer": answer("2026-12-16", 6, ("_previous_day1",))}))
    monkeypatch.setattr(wlc.frozen, "check", frozen_check or (lambda path: "f" * 64))
    monkeypatch.setattr(wlc.frozen, "check_folder", lambda folder: "e" * 64)
    monkeypatch.setattr(weather, "load", lambda: None)
    monkeypatch.setattr(wlc.pd, "read_csv", lambda *a, **k: pd.DataFrame({"y": []}, index=pd.DatetimeIndex([], name="ts")))
    monkeypatch.setattr(wlc, "spread_in_training", lambda table, rows: ONES * 10)
    return wlc.main(["--compare"])


def test_a_small_difference_chooses_previous_day1(places, monkeypatch):
    assert whole_set(places, monkeypatch, temperature_2m=20.5) == 0
    text = wlc.RESULT.read_text()
    assert "snapshots used 48" in text and "144 that decide, 192 reported" in text
    assert "not too much" in text and "rule W uses previous_day1" in text


def test_a_large_difference_chooses_previous_day2_and_says_why(places, monkeypatch):
    assert whole_set(places, monkeypatch, temperature_2m=23.0) == 0
    text = wlc.RESULT.read_text()
    assert "TOO MUCH: temperature_2m, 0.300, is above 0.25" in text and "rule W uses previous_day2" in text


def test_the_result_names_the_fingerprints_of_what_it_read(places, monkeypatch):
    whole_set(places, monkeypatch)
    text = wlc.RESULT.read_text()
    assert f"sha256 {'e' * 64}  list of the snapshots" in text and text.count("sha256 " + "f" * 64) == 3


def test_a_file_that_is_not_the_frozen_one_stops_the_comparison(places, monkeypatch, capsys):
    def changed(path):
        raise frozen.NotFrozen(f"{path.name} is not the frozen file")

    assert whole_set(places, monkeypatch, frozen_check=changed, temperature_2m=23.0) == 1
    shown = capsys.readouterr().out
    assert "stopped: archive.json is not the frozen file" in shown and "0.300" not in shown
    assert not wlc.RESULT.exists()


def test_the_comparison_is_made_once(places, monkeypatch, capsys):
    whole_set(places, monkeypatch, temperature_2m=23.0)
    before = wlc.RESULT.read_text()
    assert wlc.main(["--compare"]) == 1
    assert wlc.RESULT.read_text() == before and "made once" in capsys.readouterr().out
