"""Tests for the live weather check: what it asks for, what it keeps, and that one failure does not end it.

    pytest tests/test_weather_live_check.py -v

No internet and no waiting: requests.get gives prepared answers and time.sleep only writes down how long.
"""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import requests

import weather_live_check as wlc


class Answer:
    def __init__(self, status=200):
        self.status = status

    def raise_for_status(self):
        if self.status != 200:
            raise requests.HTTPError(str(self.status))

    def json(self):
        return {"hourly": {"time": ["2026-12-16T00:00"]}}


@pytest.fixture
def weather(monkeypatch, tmp_path):
    """`script` holds answers or exceptions to give first; after that every answer is a good one."""
    calls, sleeps, script = [], [], []

    def fake_get(url, params=None, timeout=None):
        calls.append(SimpleNamespace(url=url, params=params, timeout=timeout))
        item = script.pop(0) if script else Answer()
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(wlc.requests, "get", fake_get)
    monkeypatch.setattr(wlc.time, "sleep", sleeps.append)
    monkeypatch.setattr(wlc, "OUT", tmp_path / "snapshots")
    return SimpleNamespace(calls=calls, sleeps=sleeps, script=script, out=tmp_path / "snapshots")


def test_it_asks_for_gfs_at_pashan_in_utc(weather):
    wlc.save()
    for call in weather.calls:
        assert call.params["models"] == "gfs_global"
        assert call.params["timezone"] == "GMT"               # in Indian time the weather lands half an hour off
        assert (call.params["latitude"], call.params["longitude"]) == (18.536457, 73.805454)
        assert call.timeout


def test_it_saves_the_latest_forecast_and_both_previous_days_for_every_variable(weather):
    wlc.save()
    latest, previous = weather.calls
    assert latest.url == wlc.LATEST and latest.params["hourly"].split(",") == list(wlc.VARIABLES)
    assert previous.url == wlc.PREVIOUS
    assert set(previous.params["hourly"].split(",")) == {
        f"{v}_previous_day{d}" for v in wlc.VARIABLES for d in (1, 2)}


def test_a_snapshot_keeps_the_answers_and_the_time_of_asking(weather):
    before = datetime.now(timezone.utc)
    kept = json.loads(wlc.save().read_text())
    assert before <= datetime.fromisoformat(kept["asked_at"]) <= datetime.now(timezone.utc)
    assert kept["model"] == "gfs_global"
    assert kept["latest"] == kept["previous"] == Answer().json()


def test_a_snapshot_is_never_overwritten(weather, monkeypatch):
    class Stopped(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 16, 12, 2, tzinfo=tz)

    monkeypatch.setattr(wlc, "datetime", Stopped)
    first = wlc.save()
    first.write_text("the first one")
    with pytest.raises(FileExistsError):
        wlc.save()
    assert first.read_text() == "the first one"


def test_a_refused_request_leaves_no_file(weather):
    weather.script += [Answer(), Answer(429)]
    with pytest.raises(requests.HTTPError):
        wlc.save()
    assert not weather.out.exists()


def test_a_failed_request_is_tried_again_after_a_minute(weather):
    weather.script.append(requests.ConnectionError())
    assert wlc.save_with_retries().exists()
    assert weather.sleeps == [60]


def test_after_three_failures_it_gives_up_this_hour_and_says_so(weather, capsys):
    weather.script += [requests.ConnectionError()] * 3
    assert wlc.main([]) == 1
    assert weather.sleeps == [60, 60]
    assert "no snapshot for this hour" in capsys.readouterr().out


def test_the_next_start_is_two_minutes_past_the_hour():
    def at(hour, minute, second=0):
        return datetime(2026, 12, 16, hour, minute, second, tzinfo=timezone.utc)

    assert wlc.next_start(at(11, 1, 59)) == at(11, 2)
    assert wlc.next_start(at(11, 2)) == at(12, 2)             # never the same moment twice
    assert wlc.next_start(at(23, 30)) == at(23, 2) + timedelta(hours=1)


def test_hourly_goes_on_after_an_hour_that_failed_and_stops_at_ctrl_c(weather, monkeypatch, capsys):
    weather.script += [requests.ConnectionError()] * 3       # the whole first hour fails
    hours = []

    def wait(moment):
        hours.append(moment)
        if len(hours) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(wlc, "wait_until", wait)
    assert wlc.main(["--hourly"]) == 0
    assert len(list(weather.out.glob("*.json"))) == 1         # the second hour was saved
    assert "stopped" in capsys.readouterr().out
