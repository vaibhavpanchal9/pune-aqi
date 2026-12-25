"""Tests for rule S's feature files. Every reading here is made up; no real file is read or written.

    pytest tests/test_station_features.py -v

That Pashan's frozen file comes out again from OpenAQ's values is not a test here, because those files are not
in git: `python -m aqi.rule_s.station_features --check` shows it, and the build stops if it does not.
"""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import dataset
import weather
from aqi import frozen
from aqi.modelling.splits import walk_forward
from aqi.rule_s import station_features as sf
from aqi.rule_w import rule_w
from dataset import from_readings, usable

HOURS = pd.date_range("2025-02-18 19:30", "2026-11-12 23:30", freq="h", tz="UTC")


def readings(seed=0, missing=0.1):
    """Made-up hourly readings with gaps, smooth enough that the value policy removes nothing by chance.
    Every value ends in .37, so a report that held one would show it."""
    rng = np.random.default_rng(seed)
    keep = rng.uniform(size=len(HOURS)) > missing
    keep[0] = keep[-1] = True
    hour = np.arange(len(HOURS))
    values = np.round(60 + 25 * np.sin(2 * np.pi * hour / 24) + rng.normal(0, 3, len(HOURS))) + 0.37
    return pd.Series(values[keep], index=HOURS[keep], name="value")


def write_openaq(path, s, column="value", iso=True):
    """A file as station_hours.py writes it (column 'value', stamps 2026-11-12T23:30:00Z), or as the files of
    16 December are (column 'now', stamps 2026-11-12 23:30:00+00:00)."""
    t = pd.DataFrame({column: s.to_numpy(), "quarters": 4}, index=s.index.rename("ts"))
    t.to_csv(path, date_format="%Y-%m-%dT%H:%M:%SZ" if iso else None)
    return path


# ------------------------------------------------------------------ one code path
def test_a_file_of_openaq_values_goes_through_the_same_steps_as_our_table(tmp_path, monkeypatch):
    s = readings()
    monkeypatch.setattr(dataset, "load_readings", lambda sensor_id: s)
    from_table, _ = dataset.build(12238693)
    from_file, _ = from_readings(sf.read_openaq(write_openaq(tmp_path / "openaq.csv", s)))
    pd.testing.assert_frame_equal(sf.as_written(from_file), sf.as_written(from_table))


def test_an_openaq_file_reads_like_our_table_sorted_and_each_hour_once(tmp_path):
    pd.DataFrame({"ts": ["2025-02-18T20:30:00Z", "2025-02-18T19:30:00Z", "2025-02-18T20:30:00Z"],
                  "value": [5, 4.5, 6], "quarters": 4}).to_csv(tmp_path / "f.csv", index=False)
    s = sf.read_openaq(tmp_path / "f.csv")
    assert list(s.index) == [pd.Timestamp("2025-02-18 19:30Z"), pd.Timestamp("2025-02-18 20:30Z")]
    assert s.tolist() == [4.5, 5.0]                     # the first copy of an hour is kept, as from our table
    assert s.name == "value" and s.index.name is None and str(s.index.tz) == "UTC" and s.dtype == float


def test_the_files_of_16_december_are_read_from_their_column_now(tmp_path):
    s = readings()
    a = sf.read_openaq(write_openaq(tmp_path / "a.csv", s))
    b = sf.read_openaq(write_openaq(tmp_path / "b.csv", s, column="now", iso=False), column="now")
    pd.testing.assert_series_equal(a, b)


# ------------------------------------------------------------------ the check on Pashan
@pytest.fixture
def pashan(tmp_path, monkeypatch):
    """A made-up frozen file; OpenAQ's later values, in which ten hours near the end were corrected; and the
    list of early rows, made the way rule_w.py made the real one."""
    s = readings(seed=1)
    f, _ = from_readings(s)
    frozen_file = tmp_path / "frozen.csv"
    f.to_csv(frozen_file, index_label="ts")
    corrected = s.copy()
    corrected.iloc[-200:-190] += 5.0
    now = write_openaq(tmp_path / "now.csv", corrected, column="now", iso=False)
    early = rule_w.early_rows(sf.read_features(frozen_file), sf.read_openaq(now, column="now"))
    early.to_csv(tmp_path / "early.csv", index_label="ts", date_format="%Y-%m-%dT%H:%M:%SZ")
    monkeypatch.setattr(weather, "FROZEN", frozen_file)
    monkeypatch.setattr(sf, "PASHAN_OPENAQ", now)
    monkeypatch.setattr(sf, "EARLY_ROWS", tmp_path / "early.csv")
    monkeypatch.setattr(frozen, "check", lambda path: "made-up sha256")
    return SimpleNamespace(readings=s, corrected=corrected, early=early, folder=tmp_path)


def test_the_check_passes_when_only_rows_with_an_early_saved_hour_differ(pashan):
    check = sf.check_pashan()
    assert check["differ"] > 0
    assert check["same"] + check["differ"] == check["rows"] == len(HOURS)
    assert check["usable early"] == len(pashan.early) > 0


def test_the_check_stops_and_names_the_rows_when_another_row_differs(pashan):
    gap = HOURS.difference(pashan.readings.index)[50]          # an hour our table never had, far from the end
    pashan.corrected[gap] = 99.37                              # but OpenAQ has it now
    write_openaq(sf.PASHAN_OPENAQ, pashan.corrected.sort_index(), column="now", iso=False)
    with pytest.raises(sf.Stop, match="use no early-saved hour") as stop:
        sf.check_pashan()
    assert f"{gap:%Y-%m-%d %H:%M}" in str(stop.value)


def test_the_check_stops_when_the_early_rows_are_not_the_frozen_list(pashan):
    pashan.early.iloc[1:].to_csv(sf.EARLY_ROWS, index_label="ts", date_format="%Y-%m-%dT%H:%M:%SZ")
    with pytest.raises(sf.Stop, match="not the frozen list"):
        sf.check_pashan()


def test_the_check_reads_nothing_that_is_not_frozen(pashan, monkeypatch):
    def refuse(path):
        raise frozen.NotFrozen(f"{path} is not frozen")
    monkeypatch.setattr(frozen, "check", refuse)
    with pytest.raises(frozen.NotFrozen):
        sf.check_pashan()


# ------------------------------------------------------------------ the windows
def test_the_windows_end_at_pashans_last_row_even_where_a_station_ends_earlier():
    f, _ = from_readings(readings())
    short = f.loc[: sf.END - pd.Timedelta("7D")]                # a station whose last week is missing
    hours = sf.scored(short)
    assert hours == [len(test) for _, test in walk_forward(usable(short).index, end=sf.END)]
    assert hours != [len(test) for _, test in walk_forward(usable(short).index)]   # its own end would move the weeks


def test_the_windows_are_the_weeks_that_walk_forward_cuts():
    f, _ = from_readings(readings())
    for (start, end), (_, test) in zip(sf.window_bounds(), walk_forward(usable(f).index, end=sf.END)):
        assert start < test.min() and test.max() <= end
    assert sf.window_bounds()[-1][1] == sf.END


# ------------------------------------------------------------------ the stations
@pytest.fixture
def stations(pashan, monkeypatch):
    """Two made-up stations next to the made-up Pashan. Nothing is written into the repository."""
    folder = pashan.folder / "stations"
    folder.mkdir()
    monkeypatch.setattr(sf, "STATIONS", {1: "One", 2: "Two"})
    monkeypatch.setattr(sf, "readings_of",
                        lambda sensor: write_openaq(pashan.folder / f"openaq_{sensor}.csv", readings(seed=10 + sensor)))
    monkeypatch.setattr(sf, "FOLDER", folder)
    monkeypatch.setattr(sf, "RESULT", pashan.folder / "station_features.txt")
    monkeypatch.setattr(frozen, "name_of", lambda path: path.name)
    return folder


def test_a_station_file_is_what_the_one_code_path_gives(stations):
    assert sf.main([]) == 0
    expected, _ = from_readings(readings(seed=11))
    pd.testing.assert_frame_equal(sf.read_features(sf.path_of(1)), sf.as_written(expected))


def test_the_files_and_the_report_are_written_once(stations, capsys):
    assert sf.main([]) == 0
    files = sorted(stations.glob("*.csv"))
    before = [p.read_bytes() for p in files] + [sf.RESULT.read_bytes()]
    assert len(files) == 2
    assert sf.main([]) == 1
    assert "built already" in capsys.readouterr().out
    assert [p.read_bytes() for p in files] + [sf.RESULT.read_bytes()] == before


def test_the_check_alone_writes_nothing(stations):
    assert sf.main(["--check"]) == 0
    assert not list(stations.glob("*.csv")) and not sf.RESULT.exists()


def test_nothing_is_written_when_the_check_fails(stations, monkeypatch):
    def fails():
        raise sf.Stop("a row differs")
    monkeypatch.setattr(sf, "check_pashan", fails)
    assert sf.main([]) == 1
    assert not list(stations.glob("*.csv")) and not sf.RESULT.exists()


def test_a_station_whose_readings_end_before_the_last_hour_stops_all_of_them(stations, pashan, monkeypatch):
    monkeypatch.setattr(sf, "readings_of", lambda sensor: write_openaq(
        pashan.folder / f"openaq_{sensor}.csv", readings(seed=10 + sensor).iloc[: -5 if sensor == 2 else None]))
    assert sf.main([]) == 1
    assert not list(stations.glob("*.csv")) and not sf.RESULT.exists()


def test_the_report_holds_counts_and_no_measured_value(stations):
    sf.main([])
    text = sf.RESULT.read_text(encoding="utf-8")
    assert ".37" not in text                                   # every made-up reading ends in .37
    assert "Pashan (frozen file)" in text and "One" in text and "Two" in text
    assert "w6" in text and "at least 2000" in text and text.count("sha256 ") == 2


def test_rule_s_needs_two_thousand_scored_hours_in_the_six_windows_together(stations):
    f, _ = from_readings(readings(seed=11))
    row = sf.station_row("One", 1, f)
    assert row["scored"] == sum(row[f"w{i}"] for i in range(1, 7))
    assert row["at least 2000"] == ("yes" if row["scored"] >= 2000 else "NO")
