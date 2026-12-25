"""Tests for the healthcheck's line per model. No database: the numbers are given by hand.

    pytest tests/test_healthcheck.py -v

The SQL behind the numbers, and the verdicts red, green and warning, are tested against a local Postgres in
tests/test_db_integration.py.
"""

import pandas as pd
import pytest

import forecast
import healthcheck
from aqi.modelling.fit_model import build_spec
from dataset import feature_columns, usable
from modelfile import load_model
from tests.test_forecast import readings_until

NOW = pd.Timestamp("2026-11-09 06:10", tz="UTC")
PASHAN = ("v2", 12238693, 0.4, 21, 0)             # as healthcheck.seen_of gives a model: here Pashan's v2
NIGDI = ("v3", 12236457, 30.0, 0, 20)             # Nigdi's v3, quiet for 30 hours


def test_every_live_model_gets_one_line():
    lines, warnings = healthcheck.model_lines([("v2", 12238693, 0.4, 21, 0), ("v3", 12236443, 1.2, 20, 3)])
    assert lines == [
        "  model v2 12238693  : issued 0.4 h ago, 21 h ahead on file, 0 hours of the day before without a forecast",
        "  model v3 12236443  : issued 1.2 h ago, 20 h ahead on file, 3 hours of the day before without a forecast"]
    assert warnings == []


def test_a_model_quiet_for_more_than_six_hours_is_named_in_a_warning():
    _, warnings = healthcheck.model_lines([("v3", 12236443, 6.5, 0, 5), ("v2", 12238693, 6.0, 18, 0)])
    assert warnings == ["v3 for sensor 12236443 has issued nothing for 6.5 h"]          # exactly 6 h is not quiet yet


def test_a_model_that_never_issued_is_named_too():
    lines, warnings = healthcheck.model_lines([("v3", 12243017, None, 0, 0)])
    assert "never issued" in lines[0] and warnings == ["v3 for sensor 12243017 has issued nothing yet"]


# ------------------------------------------------------------------ a model with one tier (2026-12-21 (5))
def test_pashans_model_has_several_tiers_and_nigdis_has_one():
    assert not healthcheck.one_tier(load_model("models/v2.json"))
    assert healthcheck.one_tier(load_model("models/v3_12236457.json"))


def test_a_model_with_one_tier_gets_its_line_with_the_hours_that_had_every_column_and_its_newest_reading():
    line, warnings = healthcheck.alone_lines(("v3", 12236457, 0.3, 6, 17), could=0, reading_age=2.8)
    assert line == ("  model v3 12236457  : issued 0.3 h ago, 6 h ahead on file, 17 hours of the day before "
                    "without a forecast, 0 of them with every column; newest reading 2.8 h old")
    assert warnings == []


def test_a_model_with_one_tier_is_not_warned_about_for_being_quiet():
    _, warnings = healthcheck.alone_lines(NIGDI, could=0, reading_age=3.0)          # 30 hours without a forecast
    assert warnings == []
    assert healthcheck.model_lines([NIGDI])[1] == ["v3 for sensor 12236457 has issued nothing for 30.0 h"]   # the old rule would


def test_it_is_warned_about_when_an_hour_had_every_column_and_got_no_forecast():
    line, warnings = healthcheck.alone_lines(NIGDI, could=3, reading_age=3.0)
    assert "20 hours of the day before without a forecast, 3 of them with every column" in line
    assert warnings == [("MISSED", "v3 for sensor 12236457 issued nothing for 3 hours of the day before that had "
                                   "every column")]


def test_it_is_warned_about_when_its_stations_readings_are_old_or_absent():
    assert healthcheck.alone_lines(NIGDI, 0, 6.0)[1] == []                           # exactly 6 h is not late yet
    assert healthcheck.alone_lines(NIGDI, 0, 6.5)[1] == [("LATE", "the newest reading of sensor 12236457 is 6.5 h old")]
    line, warnings = healthcheck.alone_lines(("v3", 12236457, None, 0, 0), 0, None)
    assert "never issued" in line and "no reading yet" in line
    assert warnings == [("LATE", "sensor 12236457 has no reading yet")]


# ------------------------------------------------------------------ every model in the list, each by its own rule
@pytest.fixture
def two_live(monkeypatch):
    """Pashan's v2 and Nigdi's v3 in the list, with made-up numbers instead of a database."""
    monkeypatch.setattr(healthcheck, "live_models", lambda: {"run": ["models/v2.json", "models/v3_12236457.json"]})
    seen = {12238693: PASHAN, 12236457: NIGDI}
    monkeypatch.setattr(healthcheck, "seen_of", lambda cur, spec: seen[spec["sensor_id"]])
    monkeypatch.setattr(healthcheck, "alone_seen", lambda cur, spec: (0, 2.5))
    return seen


def test_pashans_line_is_the_same_with_nigdis_model_in_the_list_as_without_it(two_live, monkeypatch):
    lines, warnings = healthcheck.model_report(cur=None)
    assert lines[0] == healthcheck.model_lines([PASHAN])[0][0]
    assert lines[0] == "  model v2 12238693  : issued 0.4 h ago, 21 h ahead on file, 0 hours of the day before without a forecast"
    assert len(lines) == 2 and lines[1].startswith("  model v3 12236457  : issued 30.0 h ago") and warnings == []
    monkeypatch.setattr(healthcheck, "live_models", lambda: {"run": ["models/v2.json"]})
    assert healthcheck.model_report(cur=None) == ([lines[0]], [])


def test_pashans_model_is_still_called_quiet_after_six_hours_and_nigdis_is_not(two_live):
    two_live[12238693] = ("v2", 12238693, 6.5, 15, 0)
    lines, warnings = healthcheck.model_report(cur=None)
    assert warnings == [("QUIET", "v2 for sensor 12238693 has issued nothing for 6.5 h")]


def test_a_model_with_several_tiers_is_never_asked_the_one_tier_questions(two_live, monkeypatch):
    monkeypatch.setattr(healthcheck, "live_models", lambda: {"run": ["models/v2.json"]})
    monkeypatch.setattr(healthcheck, "alone_seen", lambda cur, spec: pytest.fail("Pashan was treated as a one-tier model"))
    assert len(healthcheck.model_report(cur=None)[0]) == 1


# ------------------------------------------------------------------ "every column", by the hourly job's own code
@pytest.fixture(scope="module")
def one_tier_model():
    """A made-up model with the full tier alone, like Nigdi's."""
    f = forecast.feature_rows(readings_until(pd.Timestamp("2026-11-01", tz="UTC"), hours=24 * 120))
    spec, _ = build_spec(usable(f), feature_columns(f), version="vone", sensor_id=1)
    return spec


def hours_of_the_day_before():
    return [NOW.floor("h") + pd.Timedelta(minutes=30) - pd.Timedelta(hours=h) for h in range(25, 49)]


def test_with_a_complete_week_every_hour_of_the_day_before_has_every_column(one_tier_model, monkeypatch):
    monkeypatch.setattr(forecast, "load_readings", lambda sensor_id, since=None: readings_until(NOW))
    hours = [h for h in hours_of_the_day_before() if h in readings_until(NOW).index]
    assert len(hours) > 20 and healthcheck.with_every_column(one_tier_model, hours) == len(hours)


def test_with_a_hole_in_the_week_before_no_hour_has_every_column(one_tier_model, monkeypatch):
    readings = readings_until(NOW)                 # the hole takes the reading of 48 hours before, for every hour
    hole = (readings.index > NOW - pd.Timedelta(hours=100)) & (readings.index <= NOW - pd.Timedelta(hours=72))
    monkeypatch.setattr(forecast, "load_readings", lambda sensor_id, since=None: readings[~hole])
    hours = [h for h in hours_of_the_day_before() if h in readings.index]
    assert healthcheck.with_every_column(one_tier_model, hours) == 0


def test_without_hours_to_look_at_the_readings_are_not_even_loaded(one_tier_model, monkeypatch):
    monkeypatch.setattr(forecast, "load_readings", lambda *a, **k: pytest.fail("the readings were loaded"))
    assert healthcheck.with_every_column(one_tier_model, []) == 0
