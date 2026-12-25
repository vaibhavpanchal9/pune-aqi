"""Tests that run the project's real SQL against a real Postgres.

    docker compose up -d db
    TEST_DATABASE_URL=postgresql://aqi:localdev@127.0.0.1:5433/aqi python -m pytest tests/test_db_integration.py -v

Without TEST_DATABASE_URL every test here is skipped, so plain `pytest -q` still works with Docker off.
In CI the variable points at a Postgres service container (.github/workflows/ci.yml).

What is real and what is fake:
  real   schema.sql, every query in db.py / ingest.py / healthcheck.py / dataset.py / forecast.py /
         service.py / seed_local.py / make_readonly_role.py, and Postgres itself
  fake   OpenAQ (ingest's download functions are replaced by a dict of prepared answers)

Safety. These tests create and DROP databases and a role, so:
  * the server must be on this machine (127.0.0.1 / localhost), or nothing runs;
  * they never use the database named in TEST_DATABASE_URL itself. They create their own two scratch
    databases beside it, apply schema.sql there, and drop them at the end;
  * while a test runs, DATABASE_URL points at the scratch database, and the `conn` fixture checks that
    db.get_conn() really landed there BEFORE it empties any table. The cloud database is never touched.
"""

import json
import logging
import math
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import pandas as pd
import psycopg2
import pytest
from fastapi.testclient import TestClient

import app as api
import dataset
import db
import forecast
import healthcheck
import ingest
import service
from aqi.modelling import fit_model
from aqi.tools import make_readonly_role, seed_local
from openaq_client import OpenAQError

TEST_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_URL,
                                reason="needs a local Postgres: set TEST_DATABASE_URL (see the top of this file)")

ROOT = Path(__file__).resolve().parent.parent
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
SCRATCH, SCRATCH_COPY = "aqi_test_scratch", "aqi_test_scratch_copy"
TEST_ROLE = "aqi_api_test"
SENSOR = service.SENSOR
VERSION = service.MODEL_VERSION
TABLES = "forecasts, measurements, ingestion_runs, sensors, locations"
HOUR = {}                       # "this hour", fixed once per test by the `conn` fixture


def now():
    return datetime.now(timezone.utc)


def ago(hours):
    """The whole hour `hours` before this one (negative = ahead). The same answer all through a test."""
    return HOUR["now"] - timedelta(hours=hours)


# ----------------------------------------------------------------------------- fixtures
def drop_leftovers(cur):
    for name in (SCRATCH, SCRATCH_COPY):
        cur.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
    cur.execute(f"DROP ROLE IF EXISTS {TEST_ROLE}")          # after the databases: its rights lived inside them


@pytest.fixture(scope="module")
def scratch_urls():
    """Two empty databases with schema.sql applied. Made once for this file, dropped at the end."""
    host = urlparse(TEST_URL).hostname
    if host not in LOCAL_HOSTS:
        pytest.fail(f"TEST_DATABASE_URL points at {host}. These tests create and drop databases: "
                    f"they only run against a Postgres on this machine.", pytrace=False)
    try:
        admin = psycopg2.connect(TEST_URL)
    except psycopg2.OperationalError as e:
        pytest.fail(f"cannot reach the test Postgres. Is it running?  docker compose up -d db\n{e}", pytrace=False)
    admin.autocommit = True                                   # CREATE DATABASE cannot run inside a transaction
    urls = {name: urlunparse(urlparse(TEST_URL)._replace(path=f"/{name}")) for name in (SCRATCH, SCRATCH_COPY)}
    with admin.cursor() as cur:
        drop_leftovers(cur)                                   # from a run that was interrupted
        for name in urls:
            cur.execute(f"CREATE DATABASE {name}")
    schema = (ROOT / "schema.sql").read_text()
    for url in urls.values():
        c = psycopg2.connect(url)
        with c, c.cursor() as cur:
            cur.execute(schema)
        c.close()
    yield urls
    with admin.cursor() as cur:
        drop_leftovers(cur)
    admin.close()


@pytest.fixture(autouse=True)
def conn(scratch_urls, monkeypatch):
    """Runs before EVERY test in this file: point the project at the scratch database and empty it.

    Yields a connection to it. Tests that need one name `conn`; the rest are still protected.
    """
    monkeypatch.setenv("DATABASE_URL", scratch_urls[SCRATCH])
    c = db.get_conn()                                         # the project's own way of connecting
    if (c.info.host, c.info.dbname) != (urlparse(TEST_URL).hostname, SCRATCH):
        c.close()
        pytest.fail("db.get_conn() did not land on the scratch database. Nothing was changed.", pytrace=False)
    with c.cursor() as cur:
        cur.execute(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE")
    c.commit()
    for answer in (service.health, service.forecast, service.stats, service.stations):
        answer.cache_clear()                                  # an answer remembered from another test is stale
    HOUR["now"] = now().replace(minute=0, second=0, microsecond=0)
    yield c
    c.close()


@pytest.fixture(autouse=True)
def keep_out_of_the_real_log():
    """ingest.py writes to logs/ingest.log. A test run must not leave made-up 'sensor failed' lines there.

    Under pytest that handler is normally not even attached (pytest owns the log handlers while it imports
    the modules); this makes sure of it however the tests are started.
    """
    root = logging.getLogger()
    real = [h for h in root.handlers if str(getattr(h, "baseFilename", "")).endswith("ingest.log")]
    for h in real:
        root.removeHandler(h)
    yield
    for h in real:
        root.addHandler(h)


# ----------------------------------------------------------------------------- small builders
def location(location_id, name, sensors):
    return {"location_id": location_id, "name": name, "locality": "Pune", "timezone": "Asia/Kolkata",
            "latitude": 18.5, "longitude": 73.8, "provider": "test", "is_mobile": False, "is_monitor": True,
            "datetime_first": ago(1000), "datetime_last": ago(1),
            "sensors": [{"sensor_id": s, "parameter": "pm25", "units": "µg/m³"} for s in sensors]}


def detail(sensor_id, location_id, active=True):
    return {"sensor_id": sensor_id, "location_id": location_id, "parameter": "pm25", "units": "µg/m³",
            "datetime_first": ago(1000), "datetime_last": ago(1), "observed_count": 500, "avg_value": 40.0,
            "is_active": active}


def register(conn, sensor_id=SENSOR, location_id=1, name="Test station", active=True):
    db.upsert_locations_and_sensors(conn, [location(location_id, name, [sensor_id])])
    db.upsert_sensor_detail(conn, [detail(sensor_id, location_id, active)])


def reading(sensor_id, when, value, source="openaq"):
    return {"sensor_id": sensor_id, "measured_at": when, "value": value, "source": source}


def hourly_readings(oldest, newest, except_hours=()):
    """One reading per hour from `oldest` to `newest` hours ago: a smooth daily wave around 40,
    with nothing in it that the value policy would remove. Hours in `except_hours` are left out."""
    return [reading(SENSOR, ago(h), round(40 + 10 * math.sin(2 * math.pi * h / 24) + 0.3 * (h % 5), 2))
            for h in range(oldest, newest - 1, -1) if h not in except_hours]


def add_forecast(conn, target, point, lower, upper, version=VERSION, tier="full"):
    """A forecast for `target`, made from the hour 24 h before it and issued 20 h before it."""
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO forecasts (sensor_id, origin_time, target_time, horizon_hours, point, lower, upper,
                                              model_version, tier, issued_at)
                       VALUES (%s, %s, %s, 24, %s, %s, %s, %s, %s, %s)""",
                    (SENSOR, target - timedelta(hours=24), target, point, lower, upper, version, tier,
                     target - timedelta(hours=20)))
    conn.commit()


def count(conn, table, where="true"):
    with conn.cursor() as cur:
        cur.execute(f"SELECT count(*) FROM {table} WHERE {where}")
        return cur.fetchone()[0]


# ----------------------------------------------------------------------------- schema.sql
def test_schema_can_be_applied_again_and_has_everything(conn):
    with conn.cursor() as cur:
        cur.execute((ROOT / "schema.sql").read_text())            # a second time: nothing may fail
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        names = {r[0] for r in cur.fetchall()}
        cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'forecasts'")
        forecast_columns = {r[0] for r in cur.fetchall()}
    conn.commit()
    assert names >= {"locations", "sensors", "measurements", "ingestion_runs", "forecasts", "v_features"}
    assert {"tier", "issued_at", "model_version"} <= forecast_columns


def test_the_feature_view_counts_hours_not_rows(conn):
    """v_features lays readings on an hourly grid, so 'one row back' is 'one hour back' even across a hole."""
    register(conn)
    db.insert_measurements(conn, [reading(SENSOR, ago(h), float(h)) for h in (30, 29, 28, 25, 24)])   # 27, 26 missing
    with conn.cursor() as cur:
        cur.execute("SELECT ts, value, lag_1, lag_3 FROM v_features WHERE sensor_id = %s ORDER BY ts", (SENSOR,))
        rows = {r[0]: r[1:] for r in cur.fetchall()}
    assert len(rows) == 7                                          # 7 grid hours for 5 readings
    assert rows[ago(27)] == (None, 28.0, 30.0)                     # a missing hour is a row, not a skip
    assert rows[ago(25)] == (25.0, None, 28.0)                     # lag_1 is the missing hour 26, not hour 28
    assert rows[ago(24)] == (24.0, 25.0, None)


# ----------------------------------------------------------------------------- db.py: the write paths
def test_readings_are_saved_once_however_often_they_are_offered(conn):
    register(conn)
    first = [reading(SENSOR, ago(h), 40.0 + h) for h in (3, 2, 1)]
    assert db.insert_measurements(conn, first) == 3
    assert db.insert_measurements(conn, first) == 0                # the hourly job re-offers the last 72 hours
    assert db.insert_measurements(conn, first + [reading(SENSOR, ago(0), 50.0)]) == 1
    assert db.insert_measurements(conn, [reading(SENSOR, ago(1), 99.0)]) == 0      # and a stored value is never replaced
    with conn.cursor() as cur:
        cur.execute("SELECT value FROM measurements WHERE sensor_id = %s AND measured_at = %s", (SENSOR, ago(1)))
        assert cur.fetchone()[0] == 41.0
    assert db.insert_measurements(conn, [reading(SENSOR, ago(1), 41.5, source="cpcb")]) == 1   # another source, another row
    assert db.insert_measurements(conn, []) == 0
    assert count(conn, "measurements") == 5


def test_a_reading_for_an_unknown_sensor_is_refused(conn):
    """The foreign key: a reading must belong to a registered sensor."""
    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        db.insert_measurements(conn, [reading(424242, ago(1), 40.0)])
    conn.rollback()
    assert count(conn, "measurements") == 0


def test_the_station_registry_can_be_refreshed(conn):
    stations = [location(1, "Pashan", [101, 102]), location(2, "Hadapsar", [201])]
    assert db.upsert_locations_and_sensors(conn, stations) == (2, 3)
    stations[0]["datetime_last"] = ago(0)
    assert db.upsert_locations_and_sensors(conn, stations) == (2, 3)          # offered again, stored once
    assert count(conn, "locations") == 2 and count(conn, "sensors") == 3
    assert count(conn, "sensors", "is_active") == 0                           # nothing is live until its detail says so
    assert db.upsert_sensor_detail(conn, [detail(101, 1, active=True)]) == 1
    assert count(conn, "sensors", "is_active") == 1
    assert db.upsert_sensor_detail(conn, []) == 0


def test_every_run_leaves_a_row(conn):
    run_id = db.start_run(conn, source="openaq", mode="live")
    assert count(conn, "ingestion_runs", "status = 'running' AND finished_at IS NULL") == 1
    db.finish_run(conn, run_id, "ok", sensors_tried=13, rows_fetched=900, rows_inserted=12)
    with conn.cursor() as cur:
        cur.execute("SELECT status, sensors_tried, rows_fetched, rows_inserted, finished_at >= run_at, error_text "
                    "FROM ingestion_runs WHERE id = %s", (run_id,))
        assert cur.fetchone() == ("ok", 13, 900, 12, True, None)


# ----------------------------------------------------------------------------- ingest.py with a fake OpenAQ
@pytest.fixture
def fake_openaq(monkeypatch):
    """A dict to fill in: sensor id -> list of pages (each a list of readings), or an OpenAQError to raise."""
    answers = {}

    def fake_iter(sensor_id, datetime_from=None, datetime_to=None, limit=1000):
        answer = answers.get(sensor_id, [])
        if isinstance(answer, Exception):
            raise answer
        yield from answer

    monkeypatch.setattr(ingest, "iter_sensor_hours", fake_iter)
    monkeypatch.setattr(ingest, "flatten_hours", lambda payload, sensor_id: payload)   # the pages are rows already
    return answers


def last_run(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT status, mode, sensors_tried, rows_fetched, rows_inserted, error_text "
                    "FROM ingestion_runs ORDER BY id DESC LIMIT 1")
        return cur.fetchone()


def test_only_one_live_sensor_per_station_is_polled(conn):
    register(conn, sensor_id=101, location_id=1, name="Pashan")
    register(conn, sensor_id=102, location_id=1, name="Pashan", active=False)       # the retired instrument
    register(conn, sensor_id=201, location_id=2, name="Hadapsar")
    register(conn, sensor_id=301, location_id=3, name="Katraj", active=False)       # a dead station
    assert ingest.active_sensors(conn) == [(101, "Pashan"), (201, "Hadapsar")]


def test_a_run_saves_new_readings_and_a_second_run_saves_none(conn, fake_openaq):
    register(conn, sensor_id=101, location_id=1, name="Pashan")
    register(conn, sensor_id=201, location_id=2, name="Hadapsar")
    fake_openaq[101] = [[reading(101, ago(3), 40.0), reading(101, ago(2), 41.0)], [reading(101, ago(1), 42.0)]]
    fake_openaq[201] = [[reading(201, ago(2), 55.0)]]
    assert ingest.run_ingest(conn, "from", "to", mode="live") == (4, 4)
    assert last_run(conn) == ("ok", "live", 2, 4, 4, None)
    assert ingest.run_ingest(conn, "from", "to", mode="live") == (4, 0)             # 4 seen, 0 new
    assert last_run(conn) == ("ok", "live", 2, 4, 0, None)
    assert count(conn, "measurements") == 4 and count(conn, "ingestion_runs") == 2


def test_one_failing_station_does_not_stop_the_others(conn, fake_openaq):
    register(conn, sensor_id=101, location_id=1, name="Pashan")
    register(conn, sensor_id=201, location_id=2, name="Hadapsar")
    fake_openaq[101] = OpenAQError("Gave up on /sensors/101/hours after 3 attempts")
    fake_openaq[201] = [[reading(201, ago(1), 55.0)]]
    assert ingest.run_ingest(conn, "from", "to", mode="live") == (1, 1)
    status, _, tried, _, inserted, error = last_run(conn)
    assert (status, tried, inserted) == ("partial", 2, 1)
    assert "sensor 101 (Pashan)" in error and "Gave up" in error

    fake_openaq[201] = OpenAQError("503 server error")                              # now every sensor fails
    ingest.run_ingest(conn, "from", "to", mode="live")
    assert last_run(conn)[0] == "failed"


def test_a_run_with_no_registered_sensors_is_recorded_as_failed(conn, fake_openaq):
    assert ingest.run_ingest(conn, "from", "to", mode="backfill") == (0, 0)
    status, mode, _, _, _, error = last_run(conn)
    assert (status, mode) == ("failed", "backfill") and "--discover" in error


def test_a_crash_is_recorded_before_it_stops_the_run(conn, fake_openaq):
    """Anything that is not an OpenAQ refusal (a bug, an answer in a new shape) stops the run loudly,
    but never without closing its row. Before 23 Nov 2026 the row stayed at 'running' for ever."""
    register(conn, sensor_id=101, location_id=1, name="Pashan")
    register(conn, sensor_id=201, location_id=2, name="Hadapsar")
    fake_openaq[101] = [[reading(101, ago(2), 40.0), reading(101, ago(1), 41.0)]]
    fake_openaq[201] = KeyError("period")                                           # as if OpenAQ renamed a field
    with pytest.raises(KeyError):
        ingest.run_ingest(conn, "from", "to", mode="live")
    status, _, tried, fetched, inserted, error = last_run(conn)
    assert (status, tried, fetched, inserted) == ("failed", 2, 2, 2)
    assert error.startswith("crashed: KeyError")
    assert count(conn, "ingestion_runs", "status = 'running'") == 0
    assert count(conn, "measurements") == 2                                         # the first station's rows are kept


def test_a_database_error_is_recorded_too(conn, fake_openaq):
    """A failed statement leaves the transaction unusable: the row can only be closed after a rollback."""
    register(conn, sensor_id=101, location_id=1, name="Pashan")
    fake_openaq[101] = [[reading(999999, ago(1), 40.0)]]                            # a sensor nobody registered
    with pytest.raises(psycopg2.errors.ForeignKeyViolation):
        ingest.run_ingest(conn, "from", "to", mode="live")
    status, _, _, _, inserted, error = last_run(conn)
    assert (status, inserted) == ("failed", 0) and error.startswith("crashed: ForeignKeyViolation")
    assert count(conn, "measurements") == 0


def test_a_crash_before_the_first_sensor_is_recorded(conn, monkeypatch):
    def broken(conn):
        raise RuntimeError("the registry query failed")
    monkeypatch.setattr(ingest, "active_sensors", broken)
    with pytest.raises(RuntimeError):
        ingest.run_ingest(conn, "from", "to", mode="live")
    status, _, tried, _, _, error = last_run(conn)
    assert (status, tried) == ("failed", 0) and "the registry query failed" in error


def test_if_the_crash_cannot_be_recorded_the_first_error_is_still_the_one_raised(conn, fake_openaq, monkeypatch):
    register(conn, sensor_id=101, location_id=1, name="Pashan")
    fake_openaq[101] = ValueError("the real problem")

    def database_is_gone(*args, **kwargs):
        raise psycopg2.OperationalError("connection is gone")

    monkeypatch.setattr(ingest, "finish_run", database_is_gone)
    with pytest.raises(ValueError, match="the real problem"):                       # not the OperationalError
        ingest.run_ingest(conn, "from", "to", mode="live")


def test_discovery_registers_stations_then_finds_the_live_sensor_of_each(conn, monkeypatch):
    """Pass 1 lists stations. Pass 2 asks each station which of its sensors is still reporting."""
    stations = [location(1, "Pashan", [101, 102]), location(2, "Hadapsar", [201]), location(3, "Katraj", [301])]
    per_station = {1: [detail(101, 1, active=False), detail(102, 1, active=True)],   # retired, then its replacement
                   2: [detail(201, 2, active=True)],
                   3: OpenAQError("503 server error")}                               # this request fails

    def fake_station_sensors(location_id):
        answer = per_station[location_id]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(ingest, "get_pune_locations", lambda parameters_id=2: stations)
    monkeypatch.setattr(ingest, "flatten_locations", lambda payload: payload)
    monkeypatch.setattr(ingest, "get_location_sensors", fake_station_sensors)
    monkeypatch.setattr(ingest, "flatten_location_sensors", lambda payload, location_id: payload)
    monkeypatch.setattr(ingest.time, "sleep", lambda seconds: None)

    assert ingest.discover(conn) == (3, 2)                    # 3 stations registered, 2 sensors known to be live
    assert ingest.active_sensors(conn) == [(102, "Pashan"), (201, "Hadapsar")]      # the failed station: not polled


def test_the_command_line_decides_the_window(conn, monkeypatch):
    asked = []
    monkeypatch.setattr(ingest, "run_ingest", lambda c, dt_from, dt_to, mode: asked.append((dt_from, dt_to, mode)))
    monkeypatch.setattr(ingest, "discover", lambda c: asked.append("discover"))

    def as_time(text):
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")

    monkeypatch.setattr(sys, "argv", ["ingest.py", "--from", "2024-01-01", "--to", "2024-02-01"])
    ingest.main()
    assert asked[-1] == ("2024-01-01T00:00:00Z", "2024-02-01T00:00:00Z", "backfill")

    monkeypatch.setattr(sys, "argv", ["ingest.py", "--hours-back", "72"])           # what the hourly job runs
    ingest.main()
    start, end, mode = asked[-1]
    assert mode == "live" and as_time(end) - as_time(start) == timedelta(hours=72)
    assert as_time(end).minute == 0                                                 # whole hours only

    monkeypatch.setattr(sys, "argv", ["ingest.py", "--discover"])                   # refresh the registry, then stop
    ingest.main()
    assert asked[-1] == "discover" and len(asked) == 3


# ----------------------------------------------------------------------------- healthcheck.py: the script itself
def pipeline_state(conn, run_hours_ago, reading_hours_ago, status="ok", error=None):
    """One run and one reading, each so many hours old. Everything older is removed first."""
    with conn.cursor() as cur:
        cur.execute("TRUNCATE ingestion_runs, measurements")
        cur.execute("INSERT INTO ingestion_runs (run_at, source, mode, status, rows_inserted, error_text) "
                    "VALUES (%s, 'openaq', 'live', %s, 13, %s)", (now() - timedelta(hours=run_hours_ago), status, error))
    conn.commit()
    db.insert_measurements(conn, [reading(SENSOR, now() - timedelta(hours=reading_hours_ago), 40.0)])


def run_healthcheck(capsys):
    code = healthcheck.main()
    return code, capsys.readouterr().out


def test_healthcheck_is_green_when_our_job_ran_and_their_data_is_fresh(conn, capsys):
    register(conn)
    pipeline_state(conn, run_hours_ago=1, reading_hours_ago=2)
    code, out = run_healthcheck(capsys)
    assert code == 0 and "STATUS: OK\n" in out and "UPSTREAM" not in out
    assert "total rows          : 1" in out and "runs in last 24h    : ok=1" in out and "(+13 rows)" in out


def test_healthcheck_warns_but_stays_green_when_only_their_data_is_late(conn, capsys, monkeypatch):
    register(conn)
    pipeline_state(conn, run_hours_ago=1, reading_hours_ago=healthcheck.UPSTREAM_HOURS + 1)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    code, out = run_healthcheck(capsys)
    assert code == 0 and "UPSTREAM LAG" in out and "::warning::" not in out
    monkeypatch.setenv("GITHUB_ACTIONS", "true")                    # inside the hourly job: a yellow note on the run
    code, out = run_healthcheck(capsys)
    assert code == 0 and "::warning::upstream lag" in out


def test_healthcheck_is_red_when_our_job_has_not_succeeded_for_too_long(conn, capsys):
    register(conn)
    pipeline_state(conn, run_hours_ago=healthcheck.STALE_HOURS + 1, reading_hours_ago=2)
    code, out = run_healthcheck(capsys)
    assert code == 1 and "STATUS: BROKEN" in out and f"limit {healthcheck.STALE_HOURS} h" in out


def test_a_failed_run_does_not_count_as_alive_and_its_error_is_shown(conn, capsys):
    register(conn)
    pipeline_state(conn, run_hours_ago=1, reading_hours_ago=2, status="failed", error="crashed: KeyError: 'period'")
    code, out = run_healthcheck(capsys)
    assert code == 1 and "last successful run: never" in out
    assert "failed=1" in out and "last error          : crashed: KeyError" in out


def test_a_partial_run_counts_as_alive(conn, capsys):
    register(conn)
    pipeline_state(conn, run_hours_ago=1, reading_hours_ago=2, status="partial", error="sensor 101 (Pashan): 503")
    code, out = run_healthcheck(capsys)
    assert code == 0 and "STATUS: OK\n" in out and "partial=1" in out


def test_healthcheck_on_an_empty_database_is_red_and_does_not_crash(conn, capsys):
    code, out = run_healthcheck(capsys)
    assert code == 1 and "no data yet" in out and "last successful run: never" in out


# ----------------------------------------------------------------------------- dataset.py: reading back
def test_readings_load_sorted_for_one_sensor_and_one_source(conn):
    register(conn)
    register(conn, sensor_id=777, location_id=2, name="Other")
    db.insert_measurements(conn, [reading(SENSOR, ago(1), 3.0), reading(SENSOR, ago(5), 1.0),
                                  reading(SENSOR, ago(3), 2.0), reading(SENSOR, ago(3), 99.0, source="cpcb"),
                                  reading(777, ago(2), 50.0)])
    s = dataset.load_readings(SENSOR)
    assert list(s) == [1.0, 2.0, 3.0] and list(s.index) == [ago(5), ago(3), ago(1)]
    assert str(s.index.tz) == "UTC"
    assert list(dataset.load_readings(SENSOR, since=ago(4))) == [2.0, 3.0]


# ----------------------------------------------------------------------------- forecast.py
def forecast_frame(hours_ahead, point, tier="full"):
    targets = pd.DatetimeIndex([ago(-h) for h in hours_ahead])
    return pd.DataFrame({"sensor_id": SENSOR, "origin_time": targets - pd.Timedelta(hours=24), "target_time": targets,
                         "horizon_hours": 24, "point": point, "lower": point * 0.7, "upper": point * 1.4,
                         "model_version": VERSION, "tier": tier})[forecast.COLUMNS]


def test_a_forecast_is_written_once_and_never_changed(conn):
    assert forecast.write_rows(conn, forecast_frame([2, 3], point=50.0)) == 2
    assert forecast.write_rows(conn, forecast_frame([2, 3], point=50.0)) == 0
    # a later run with a different opinion about the same two hours, plus one new hour
    assert forecast.write_rows(conn, forecast_frame([2, 3, 4], point=80.0, tier="short")) == 1
    with conn.cursor() as cur:
        cur.execute("SELECT point, tier FROM forecasts ORDER BY target_time")
        assert cur.fetchall() == [(50.0, "full"), (50.0, "full"), (80.0, "short")]


@pytest.fixture
def run_forecast(monkeypatch, capsys):
    """Run forecast.py's main() as the hourly job does, half past the current hour. Returns what it printed."""
    def run(*flags):
        run_at = (ago(0) + timedelta(minutes=30)).isoformat()
        monkeypatch.setattr(sys, "argv", ["forecast.py", "--now", run_at, *flags])
        assert forecast.main() == 0
        return capsys.readouterr().out
    return run


def test_the_hourly_forecast_step_from_readings_to_rows(conn, run_forecast):
    """forecast.py end to end: read the database, build features, apply the model file, write rows."""
    register(conn)
    db.insert_measurements(conn, hourly_readings(240, 3))            # ten days, every hour; the newest is 3 h old

    assert "DRY RUN" in run_forecast("--dry-run")
    assert count(conn, "forecasts") == 0                             # a dry run writes nothing

    # origin hours 23 h ago ... 3 h ago = 21 hours, each with a full week behind it
    assert "21 new rows (0 already issued)" in run_forecast()
    with conn.cursor() as cur:
        cur.execute("""SELECT count(*), min(target_time), max(target_time),
                              bool_and(target_time = origin_time + interval '24 hours'),
                              bool_and(0 <= lower AND lower <= point AND point <= upper),
                              array_agg(DISTINCT tier), array_agg(DISTINCT model_version)
                       FROM forecasts WHERE sensor_id = %s""", (SENSOR,))
        assert cur.fetchone() == (21, ago(-1), ago(-21), True, True, ["full"], [VERSION])
    conn.commit()

    assert "0 new rows (21 already issued)" in run_forecast()        # the next run, no new reading: nothing to add
    db.insert_measurements(conn, [reading(SENSOR, ago(2), 41.0)])    # one more hour arrives from the station
    assert "1 new rows (21 already issued)" in run_forecast()
    assert count(conn, "forecasts") == 22


def test_the_forecast_step_with_too_little_data_says_so_and_writes_nothing(conn, run_forecast):
    register(conn)
    assert "nothing to forecast" in run_forecast()                   # no readings at all
    db.insert_measurements(conn, hourly_readings(4, 3))              # two readings: even the 3 h model lacks its lags
    assert "nothing to issue this run" in run_forecast()
    assert count(conn, "forecasts") == 0


def test_after_a_hole_in_the_data_the_smaller_tiers_keep_the_forecasts_coming(conn, run_forecast):
    """Two 5-hour holes. An origin hour whose 24 h lag falls in a hole can only use the 3 h model ('short');
    one whose 48 h lag falls in a hole can still use the 24 h model ('day'). Nothing goes unforecast."""
    register(conn)
    holes = set(range(36, 41)) | set(range(56, 61))                  # 36-40 h ago and 56-60 h ago: no readings
    db.insert_measurements(conn, hourly_readings(240, 3, except_hours=holes))
    run_forecast()
    with conn.cursor() as cur:
        cur.execute("SELECT tier, count(*) FROM forecasts GROUP BY tier ORDER BY tier")
        by_tier = dict(cur.fetchall())
        cur.execute("SELECT origin_time, tier FROM forecasts ORDER BY origin_time DESC")
        tier_at = {origin: tier for origin, tier in cur.fetchall()}
    assert by_tier == {"full": 12, "day": 4, "short": 5}             # 21 of 21 origin hours forecast
    assert all(tier_at[ago(h)] == "short" for h in range(12, 17))    # their lag_24 is 36-40 h ago: in the hole
    assert all(tier_at[ago(h)] == "day" for h in range(8, 12))       # their lag_48 is 56-59 h ago: in the hole


# ----------------------------------------------------------------------------- service.py: what the API reads
def test_forecast_query_serves_only_hours_ahead_from_the_current_model(conn):
    register(conn, name="Panchawati_Pashan, Pune - IITM")
    add_forecast(conn, ago(2), 40, 30, 50)                                  # already in the past
    add_forecast(conn, ago(-3), 60, 45, 80, tier="day")
    add_forecast(conn, ago(-2), 50, 35, 70)
    add_forecast(conn, ago(-4), 99, 90, 110, version="v1")                   # the previous model's opinion
    out = service.forecast()
    assert out["station"] == "Panchawati_Pashan, Pune - IITM" and out["model_version"] == VERSION
    assert [(f["target_time"], f["point"], f["tier"]) for f in out["forecasts"]] == \
        [(ago(-2), 50.0, "full"), (ago(-3), 60.0, "day")]                   # soonest first
    assert out["data_as_of"] == ago(-3) - timedelta(hours=24)               # the newest origin hour used


def test_forecast_query_with_nothing_on_file_is_an_empty_list(conn):
    register(conn)
    out = service.forecast()
    assert out["forecasts"] == [] and out["data_as_of"] is None


def test_stats_score_each_forecast_against_the_reading_that_arrived(conn):
    register(conn)
    cases = [  # target (hours ago), point, lower, upper, tier, actual, reading at the origin hour (= persistence)
        (5, 50, 40, 60, "full", 55.0, 60.0),      # off by 5, inside the band;  persistence off by 5
        (4, 80, 70, 90, "full", 100.0, 90.0),     # off by 20, outside;         persistence off by 10
        (3, 30, 20, 45, "day", 25.0, 35.0),       # off by 5, inside;           persistence off by 10
        (2, 40, 30, 50, "full", 0.0, 40.0),       # actual 0: a broken reading, not scored (value policy)
        (1, 40, 30, 50, "full", 990.0, 40.0),     # actual 990: the instrument's ceiling, not scored
    ]
    for h, point, lower, upper, tier, actual, origin_value in cases:
        add_forecast(conn, ago(h), point, lower, upper, tier=tier)
        db.insert_measurements(conn, [reading(SENSOR, ago(h), actual), reading(SENSOR, ago(h + 24), origin_value)])
    add_forecast(conn, ago(-3), 45, 35, 60)                                  # still ahead: nothing to score yet
    add_forecast(conn, ago(6), 10, 5, 15, version="v1")                      # the previous model's record
    db.insert_measurements(conn, [reading(SENSOR, ago(6), 12.0)])

    out = service.stats()
    live = out["live"]
    assert live["scored_hours"] == 3
    assert live["mae"] == 10.0                    # (5 + 20 + 5) / 3
    assert live["bias"] == -6.67                  # (-5 - 20 + 5) / 3: the forecasts ran low
    assert live["coverage_80"] == 0.667           # 2 of 3 inside the band
    assert live["mean_width"] == 21.7             # (20 + 20 + 25) / 3
    assert live["persistence_mae"] == 8.33        # (5 + 10 + 10) / 3

    by_tier = {t["tier"]: t for t in out["live_by_tier"]}
    assert (by_tier["full"]["scored_hours"], by_tier["full"]["mae"]) == (2, 12.5)
    assert (by_tier["day"]["scored_hours"], by_tier["day"]["mae"]) == (1, 5.0)
    by_version = {v["model_version"]: v for v in out["live_by_version"]}
    assert (by_version["v1"]["scored_hours"], by_version["v1"]["mae"]) == (1, 2.0)   # the old record stays visible
    assert by_version[VERSION]["scored_hours"] == 3

    assert out["lead_time"]["forecasts_issued"] == 6           # this version: five past and one ahead
    assert out["lead_time"]["mean_lead_hours"] == 20.0         # every forecast here was issued 20 h before its hour
    assert out["availability_7d"]["hours_with_forecast"] == 6  # past hours with a forecast, from any version


def test_health_gives_two_separate_verdicts(conn):
    """Our job late = broken. Their data late = upstream_lag. The same rule as healthcheck.py."""
    register(conn)

    def health_when(run_hours_ago, reading_hours_ago):
        with conn.cursor() as cur:
            cur.execute("TRUNCATE ingestion_runs, measurements")
            cur.execute("INSERT INTO ingestion_runs (run_at, source, mode, status) VALUES (%s, 'openaq', 'live', 'ok')",
                        (now() - timedelta(hours=run_hours_ago),))
            cur.execute("INSERT INTO ingestion_runs (run_at, source, mode, status) "
                        "VALUES (now(), 'openaq', 'live', 'failed')")
        conn.commit()
        db.insert_measurements(conn, [reading(SENSOR, now() - timedelta(hours=reading_hours_ago), 40.0)])
        service.health.cache_clear()
        return service.health()

    fresh = health_when(run_hours_ago=1, reading_hours_ago=2)
    assert fresh["status"] == "ok"
    assert fresh["pipeline"]["runs_last_24h"] == 1                           # the failed run does not count
    assert health_when(1, service.UPSTREAM_HOURS + 1)["status"] == "upstream_lag"
    assert health_when(service.STALE_HOURS + 1, 2)["status"] == "broken"
    assert health_when(service.STALE_HOURS + 1, 30)["status"] == "broken"     # both late: ours is the one to fix


def test_health_on_an_empty_database_is_broken_not_a_crash(conn):
    out = service.health()
    assert out["status"] == "broken" and out["data"]["newest_reading"] is None


def test_an_answer_is_reused_until_its_time_is_up(conn):
    """The cache in front of the queries: a second request inside the window does not see new rows."""
    register(conn)
    add_forecast(conn, ago(-2), 50, 35, 70)
    assert len(service.forecast()["forecasts"]) == 1
    add_forecast(conn, ago(-3), 60, 45, 80)
    assert len(service.forecast()["forecasts"]) == 1                         # still the remembered answer
    service.forecast.cache_clear()                                           # what 60 seconds passing does
    assert len(service.forecast()["forecasts"]) == 2


# ----------------------------------------------------------------------------- seed_local.py
def test_copying_to_a_local_database_is_complete_and_repeatable(conn, scratch_urls):
    register(conn)
    db.insert_measurements(conn, [reading(SENSOR, ago(h), 40.0 + h) for h in (1, 2, 3, 24 * 40)])   # one is 40 days old
    for _ in range(3):
        db.finish_run(conn, db.start_run(conn, "openaq", "live"), "ok")
    add_forecast(conn, ago(-2), 50, 35, 70)

    target = psycopg2.connect(scratch_urls[SCRATCH_COPY])
    try:
        with target.cursor() as cur:
            cur.execute(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE")
        target.commit()
        since = {"since": now() - timedelta(days=30)}
        first = {t: seed_local.copy_table(conn, target, t, where, since) for t, where in seed_local.TABLES}
        again = {t: seed_local.copy_table(conn, target, t, where, since) for t, where in seed_local.TABLES}
        assert first == {"locations": (1, 1), "sensors": (1, 1), "measurements": (3, 3),       # the old reading is left out
                         "ingestion_runs": (3, 3), "forecasts": (1, 1)}                        # (rows read, rows new)
        assert all(new == 0 for _, new in again.values())                                       # nothing is copied twice
        # the run counter was moved past the copied ids, so the next local run does not collide with them
        assert db.start_run(target, "openaq", "live") == 4
    finally:
        target.close()


# ----------------------------------------------------------------------------- make_readonly_role.py
def test_the_api_role_can_read_and_cannot_write(conn, scratch_urls):
    register(conn)
    db.insert_measurements(conn, [reading(SENSOR, ago(1), 40.0)])
    password = make_readonly_role.new_password()
    assert make_readonly_role.create_or_rotate(conn, TEST_ROLE, password, make_readonly_role.TABLES) == "created"

    url = make_readonly_role.url_for_role(scratch_urls[SCRATCH], TEST_ROLE, password)
    counts, write_refused = make_readonly_role.check(url, make_readonly_role.TABLES)
    assert counts["measurements"] == 1 and set(counts) == set(make_readonly_role.TABLES)
    assert write_refused
    assert count(conn, "pg_roles", f"rolname = '{TEST_ROLE}' AND rolconnlimit = 10 AND NOT rolsuper") == 1

    as_role = psycopg2.connect(url)
    try:
        with as_role.cursor() as cur:
            cur.execute("SHOW statement_timeout")
            assert cur.fetchone()[0] == "5s"                                   # a runaway query is cut off
            for forbidden in ("INSERT INTO measurements (sensor_id, measured_at, value) VALUES (1, now(), 1)",
                              "UPDATE forecasts SET point = 0",
                              "DELETE FROM ingestion_runs",
                              "CREATE TABLE sneaky (x int)",
                              "DROP TABLE forecasts"):
                with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                    cur.execute(forbidden)
                as_role.rollback()
    finally:
        as_role.close()

    # a new password: same role, and the old connection string stops working
    newer = make_readonly_role.new_password()
    assert make_readonly_role.create_or_rotate(conn, TEST_ROLE, newer, make_readonly_role.TABLES) == "rotated"
    with pytest.raises(psycopg2.OperationalError):
        psycopg2.connect(url)
    still_read_only = make_readonly_role.check(
        make_readonly_role.url_for_role(scratch_urls[SCRATCH], TEST_ROLE, newer), make_readonly_role.TABLES)[1]
    assert still_read_only


def test_each_served_station_is_answered_from_its_own_model(conn, monkeypatch):
    """Two stations and two Pashan models in one table: every answer takes only its station's served model
    (docs/decisions.md, 2026-12-18 (15)). Nothing written before is touched."""
    other = 12236443
    register(conn)
    register(conn, sensor_id=other, location_id=2, name="Other station")
    forecast.write_rows(conn, forecast_frame([2, 3], point=50.0))                                   # Pashan, v2
    forecast.write_rows(conn, forecast_frame([2, 3, 4], point=60.0).assign(model_version="v3"))     # Pashan, v3
    forecast.write_rows(conn, forecast_frame([2], point=70.0).assign(sensor_id=other, model_version="v3"))
    monkeypatch.setattr(service, "SERVED", {SENSOR: service.SPEC,
                                            other: {**service.SPEC, "sensor_id": other, "version": "v3"}})
    pashan, theirs = service.forecast(SENSOR), service.forecast(other)
    assert [r["point"] for r in pashan["forecasts"]] == [50.0, 50.0] and pashan["model_version"] == VERSION
    assert [r["point"] for r in theirs["forecasts"]] == [70.0] and theirs["model_version"] == "v3"
    assert theirs["station"] == "Other station"
    assert service.stats(other)["model_version"] == "v3"
    assert [s["sensor_id"] for s in service.stations()["stations"]] == [SENSOR, other]
    assert count(conn, "forecasts") == 6


def pashans_answers():
    """Every answer the API gives for Pashan, asked afresh, without the three fields that are read off the clock."""
    for answer in (service.health, service.forecast, service.stats, service.stations):
        answer.cache_clear()
    health = service.health()
    health = {**health, "checked_at": None, "pipeline": {**health["pipeline"], "hours_since_ok_run": None},
              "data": {**health["data"], "hours_since_newest": None}}
    return {"health": health, "forecast": service.forecast(), "stats": service.stats(), "stations": service.stations()}


def test_rows_of_another_station_and_model_change_no_answer_for_pashan(conn):
    """Since deploy 2 the table holds forecasts of Transport Nagar-Nigdi's v3 (docs/decisions.md, 2026-12-22 (1)).
    With that station's readings and forecasts in the tables, past and ahead, every answer for Pashan is what it
    was before they came."""
    other = 12236457
    register(conn)
    register(conn, sensor_id=other, location_id=2, name="Other station")
    with conn.cursor() as cur:
        cur.execute("INSERT INTO ingestion_runs (run_at, source, mode, status, rows_inserted) "
                    "VALUES (%s, 'openaq', 'live', 'ok', 13)", (ago(0),))
    conn.commit()
    db.insert_measurements(conn, hourly_readings(60, 2))
    for hours_ago in (30, 20, 5):                                            # scored: their hours have a reading
        add_forecast(conn, ago(hours_ago), 45.0 + hours_ago, 30.0, 70.0)
    forecast.write_rows(conn, forecast_frame([2, 3, 4], point=50.0))         # still ahead
    before = pashans_answers()
    assert before["stats"]["live"]["scored_hours"] == 3 and len(before["forecast"]["forecasts"]) == 3

    db.insert_measurements(conn, [{**r, "sensor_id": other, "value": r["value"] + 50} for r in hourly_readings(60, 1)])
    theirs = forecast_frame([-30, -20, -5, 1, 2, 3, 4, 5], point=99.0).assign(sensor_id=other, model_version="v3")
    assert forecast.write_rows(conn, theirs) == 8

    assert pashans_answers() == before
    assert count(conn, "forecasts") == 14 and count(conn, "forecasts", f"sensor_id = {other}") == 8


def test_status_for_another_served_station_is_about_that_station_and_pashans_stays_pashans(conn):
    """Since the launch /status and /health take a served station (docs/decisions.md, 2026-12-23 (2)): its own
    newest reading and what its own model has on file. Without a station the answer is Pashan's, as before."""
    nigdi = 12236457                                                         # served with v3 in the real list
    assert {sensor: spec["version"] for sensor, spec in service.SERVED.items()} == {SENSOR: VERSION, nigdi: "v3"}
    register(conn)
    register(conn, sensor_id=nigdi, location_id=2, name="Other station")
    with conn.cursor() as cur:
        cur.execute("INSERT INTO ingestion_runs (run_at, source, mode, status, rows_inserted) "
                    "VALUES (%s, 'openaq', 'live', 'ok', 13)", (now() - timedelta(hours=1),))
    conn.commit()
    db.insert_measurements(conn, [reading(SENSOR, now() - timedelta(hours=2), 40.0),
                                  reading(nigdi, now() - timedelta(hours=service.UPSTREAM_HOURS + 3), 90.0)])
    forecast.write_rows(conn, forecast_frame([2, 3], point=50.0))                                        # Pashan, v2
    forecast.write_rows(conn, forecast_frame([5], point=99.0).assign(sensor_id=nigdi, model_version="v3"))
    forecast.write_rows(conn, forecast_frame([6, 7], point=77.0).assign(sensor_id=nigdi))                # not its served model

    pashan, theirs = service.health(), service.health(nigdi)
    assert (pashan["status"], pashan["data"]["sensor_id"], pashan["data"]["hours_since_newest"]) == ("ok", SENSOR, 2.0)
    assert (pashan["forecasts"]["model_version"], pashan["forecasts"]["hours_ahead_on_file"]) == (VERSION, 2)
    assert (theirs["status"], theirs["data"]["sensor_id"]) == ("upstream_lag", nigdi)                  # its own readings are late
    assert theirs["data"]["hours_since_newest"] == service.UPSTREAM_HOURS + 3.0
    assert (theirs["forecasts"]["model_version"], theirs["forecasts"]["hours_ahead_on_file"]) == ("v3", 1)
    assert theirs["forecasts"]["newest_target"] == ago(-5)
    named = service.health(SENSOR)                                           # Pashan asked for by name: the same answer
    assert {k: v for k, v in named.items() if k != "checked_at"} == {k: v for k, v in pashan.items() if k != "checked_at"}


# ----------------------------------------------------------------------------- the healthcheck and a model with one tier
OTHER = 12236457


def readings_of(sensor_id, oldest, newest, except_hours=()):
    return [{**r, "sensor_id": sensor_id} for r in hourly_readings(oldest, newest, except_hours)]


def saved_after(conn, sensor_id, hours):
    """In a test every reading is saved now. Say instead that each was saved so many hours after its own hour."""
    with conn.cursor() as cur:
        cur.execute("UPDATE measurements SET ingested_at = measured_at + make_interval(hours => %s) "
                    "WHERE sensor_id = %s", (hours, sensor_id))
    conn.commit()


def their_forecast(conn, origin_hours_ago, version, issued_hours_ago):
    """A forecast of the other station's model, made from the hour `origin_hours_ago`."""
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO forecasts (sensor_id, origin_time, target_time, horizon_hours, point, lower, upper,
                                              model_version, tier, issued_at)
                       VALUES (%s, %s, %s, 24, 60, 40, 110, %s, 'full', %s)""",
                    (OTHER, ago(origin_hours_ago), ago(origin_hours_ago - 24), version, ago(issued_hours_ago)))
    conn.commit()


@pytest.fixture
def one_tier_live(conn, monkeypatch, tmp_path):
    """Pashan's v2 and, for another station, a made-up model with the full tier alone, both in the live list.
    Our job ran an hour ago, Pashan's newest reading is 2 hours old, and the other model wrote its first
    forecast 60 hours ago."""
    from tests.test_forecast import readings_until
    f = forecast.feature_rows(readings_until(pd.Timestamp("2026-11-01", tz="UTC"), hours=24 * 120))
    spec, _ = fit_model.build_spec(dataset.usable(f), dataset.feature_columns(f), version="vone", sensor_id=OTHER)
    path = tmp_path / "vone.json"
    path.write_text(json.dumps(spec))
    monkeypatch.setattr(healthcheck, "live_models", lambda: {"run": ["models/v2.json", str(path)]})
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    register(conn)
    register(conn, sensor_id=OTHER, location_id=2, name="Other station")
    pipeline_state(conn, run_hours_ago=1, reading_hours_ago=2)
    their_forecast(conn, origin_hours_ago=63, version="vone", issued_hours_ago=60)
    return "vone"


def test_a_one_tier_model_with_a_hole_in_its_week_is_quiet_and_gets_no_warning(conn, capsys, one_tier_live):
    """Its last forecast is 60 hours old. With several tiers that is a warning; with one tier and no complete
    week it is how the model works (docs/decisions.md, 2026-12-21 (5))."""
    hole = range(72, 101)          # the day before is 24 to 47 hours ago: its readings of 48 hours before are all gone
    db.insert_measurements(conn, readings_of(OTHER, 240, 2, except_hours=hole))
    saved_after(conn, OTHER, hours=4)
    code, out = run_healthcheck(capsys)
    assert code == 0 and "STATUS: OK\n" in out
    assert f"model vone {OTHER}" in out and "24 hours of the day before without a forecast, 0 of them with every column" in out
    assert "MISSED" not in out and "QUIET: vone" not in out and "LATE" not in out


def test_a_one_tier_model_is_named_when_hours_with_every_column_got_no_forecast(conn, capsys, one_tier_live):
    db.insert_measurements(conn, readings_of(OTHER, 240, 2))                 # ten days without a hole
    saved_after(conn, OTHER, hours=4)
    for origin in (30, 31, 32):                                              # three hours of the day before got theirs
        their_forecast(conn, origin, "vone", issued_hours_ago=origin - 4)
    code, out = run_healthcheck(capsys)
    assert code == 0 and "STATUS: OK\n" in out                               # the job stays green
    assert "21 hours of the day before without a forecast, 21 of them with every column" in out
    assert f"MISSED: vone for sensor {OTHER} issued nothing for 21 hours of the day before that had every column" in out


def test_hours_from_before_the_models_first_forecast_are_not_held_against_it(conn, capsys, monkeypatch, one_tier_live):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM forecasts WHERE sensor_id = %s", (OTHER,))   # a scratch database: start the model later
    conn.commit()
    their_forecast(conn, origin_hours_ago=13, version="vone", issued_hours_ago=10)
    db.insert_measurements(conn, readings_of(OTHER, 240, 2))
    saved_after(conn, OTHER, hours=4)
    code, out = run_healthcheck(capsys)
    # the first forecast was written 10 hours ago: only hours whose target came after that count, 24 to 33 hours ago
    assert code == 0 and "24 hours of the day before without a forecast, 10 of them with every column" in out
    assert f"MISSED: vone for sensor {OTHER} issued nothing for 10 hours" in out


def test_a_reading_that_came_after_its_target_hour_began_is_not_held_against_the_model(conn, capsys, one_tier_live):
    db.insert_measurements(conn, readings_of(OTHER, 240, 2))                 # all saved now: more than a day late
    code, out = run_healthcheck(capsys)
    assert code == 0 and "24 hours of the day before without a forecast, 0 of them with every column" in out
    assert "MISSED" not in out


def test_the_healthcheck_says_when_the_readings_of_a_one_tier_models_station_are_old(conn, capsys, one_tier_live):
    db.insert_measurements(conn, readings_of(OTHER, 240, 8))                 # the newest is 8 whole hours before this hour
    saved_after(conn, OTHER, hours=4)
    code, out = run_healthcheck(capsys)
    assert code == 0 and "STATUS: OK\n" in out                               # Pashan's readings are fresh: no upstream lag
    # So its age is 8.0 hours when this hour begins and 9.0 when it ends: the test must pass at every minute.
    # It looked for "is 8." and failed from minute 57 on, when the age is written as 9.0 (docs/decisions.md, 2026-12-24 (7)).
    late = re.search(rf"LATE: the newest reading of sensor {OTHER} is (\d+\.\d) h old\. The job stays green", out)
    assert late and 8.0 <= float(late.group(1)) <= 9.0


def without_the_lines_per_model(out):
    """The healthcheck's output without what the per-model block prints: its lines, its warnings, its one error line."""
    extra = ("  model ", "  models ", "  QUIET: ", "  MISSED: ", "  LATE: ")
    return [line for line in out.splitlines() if not line.startswith(extra)]


@pytest.mark.parametrize("run_hours_ago, reading_hours_ago, code, verdict", [
    (1, 2, 0, "  STATUS: OK"),                                                    # green
    (1, healthcheck.UPSTREAM_HOURS + 1, 0, "  STATUS: OK (our job runs) — UPSTREAM LAG"),   # theirs is late: still green
    (healthcheck.STALE_HOURS + 1, 2, 1, "  STATUS: BROKEN")])                     # ours is late: red
def test_when_the_lines_per_model_fail_the_verdict_and_the_exit_code_are_what_they_were(
        conn, capsys, monkeypatch, run_hours_ago, reading_hours_ago, code, verdict):
    """The lines per model are extra. If they cannot be made, one line says so, and everything else the
    healthcheck prints and returns is what it is without them: the same lines, the same verdict, the same code."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    register(conn)
    pipeline_state(conn, run_hours_ago, reading_hours_ago)
    code_whole, out_whole = run_healthcheck(capsys)

    def broken(cur):
        raise RuntimeError("made-up error")
    monkeypatch.setattr(healthcheck, "model_report", broken)
    code_broken, out_broken = run_healthcheck(capsys)

    assert code_broken == code_whole == code
    assert verdict in out_whole and verdict in out_broken
    assert "  model v2 " in out_whole and "  model " not in out_broken
    assert out_broken.count("  models              : no lines per model (RuntimeError: made-up error)") == 1
    assert without_the_lines_per_model(out_broken) == without_the_lines_per_model(out_whole)


def test_today_s_healthcheck_printed_these_lines_and_the_new_one_still_prints_them_first(conn, capsys, monkeypatch):
    """What the healthcheck printed before it had a line per model: the same lines, in the same order."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    register(conn)
    pipeline_state(conn, run_hours_ago=1, reading_hours_ago=2)
    lines = without_the_lines_per_model(run_healthcheck(capsys)[1])
    starts = ["=" * 58, "  PUNE AQI PIPELINE HEALTH", "=" * 58, "  total rows          : 1", "  distinct sensors    : 1",
              "  data range          : ", "  hours since newest  : 2.0", "  days collecting     : 0", "-" * 58,
              "  runs in last 24h    : ok=1", "  last run            : ", "-" * 58, "=" * 58, "  STATUS: OK", ""]
    assert len(lines) == len(starts) and all(line.startswith(start) for line, start in zip(lines, starts))


def test_healthcheck_names_every_live_model_and_the_hours_it_missed(conn, capsys, monkeypatch):
    """One line per model in models/live.json. Origin hours of the day before with a reading and no forecast are
    counted; a quiet model is named, and the job stays green (docs/decisions.md, 2026-12-18 (15))."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    register(conn)
    pipeline_state(conn, run_hours_ago=1, reading_hours_ago=2)
    db.insert_measurements(conn, [reading(SENSOR, ago(h), 40.0) for h in (30, 31, 32)])   # three hours of the day before
    add_forecast(conn, ago(30) + timedelta(hours=24), 41.0, 30.0, 55.0)                     # one of them got its forecast
    code, out = run_healthcheck(capsys)
    assert code == 0 and "STATUS: OK\n" in out
    assert f"model {VERSION} {SENSOR}" in out and "2 hours of the day before without a forecast" in out
    assert "QUIET: " in out                         # that forecast was issued 26 hours ago: the model is quiet


# ----------------------------------------------------------------------------- the new page's saved answers (web/fixtures)
WEB_SAVED = ROOT / "web" / "fixtures" / "2026-12-24"
A_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|\+00:00)")


def kinds_of(answer):
    """Every part of an answer, with the kinds of value found there: {"live.mae": {"number"}, ...}.
    All entries of a list are one part, written "name[]"; the list itself is a part too, so an empty one counts."""
    found = {}

    def look(value, path):
        if isinstance(value, dict):
            for key, inner in value.items():
                look(inner, f"{path}.{key}" if path else key)
        elif isinstance(value, list):
            found.setdefault(path, set()).add("list")
            for inner in value:
                look(inner, path + "[]")
        else:
            kind = ("nothing" if value is None else "yes or no" if isinstance(value, bool)
                    else "number" if isinstance(value, (int, float)) else "time" if A_TIME.fullmatch(value) else "text")
            found.setdefault(path, set()).add(kind)

    look(answer, "")
    return found


def test_the_new_pages_saved_answers_have_the_parts_and_the_kinds_of_value_that_the_service_builds(conn):
    """The page in web/ is written and tested on answers of the live service, saved on 24 December 2026
    (web/fixtures/README.md). Here the same addresses are asked of the API itself, on a database of made-up rows
    in the state of that night: Pashan with checked forecasts of all three sizes of its model, an older version's
    record and hours ahead; Transport Nagar-Nigdi with six forecasts written, none checked and none ahead.
    Every part of a saved answer must be a part the service builds, with the same kind of value, and the other
    way round. If this fails, the service's answers have changed: save new ones, and change the page's types."""
    nigdi = 12236457
    assert {sensor: spec["version"] for sensor, spec in service.SERVED.items()} == {SENSOR: VERSION, nigdi: "v3"}
    register(conn, name="Pashan, made up")
    register(conn, sensor_id=nigdi, location_id=2, name="Nigdi, made up")
    with conn.cursor() as cur:
        cur.execute("INSERT INTO ingestion_runs (run_at, source, mode, status, rows_inserted) "
                    "VALUES (%s, 'openaq', 'live', 'ok', 13)", (ago(0),))
    conn.commit()

    # Pashan: readings up to 9 hours ago (late, as that night), checked forecasts of each size and of version 1
    db.insert_measurements(conn, hourly_readings(90, 9))
    for hours_ago, tier in ((40, "full"), (39, "full"), (38, "day"), (37, "short")):
        add_forecast(conn, ago(hours_ago), 45.0 + hours_ago, 30.0, 95.0, tier=tier)
    add_forecast(conn, ago(50), 40.0, 30.0, 55.0, version="v1")
    forecast.write_rows(conn, forecast_frame(range(1, 17), point=50.0))                       # sixteen hours ahead

    # Nigdi: readings that stop before the hours its six forecasts are for
    db.insert_measurements(conn, readings_of(nigdi, 90, 9))
    theirs = forecast_frame([-8, -7, -6, -5, -4, -3], point=99.0).assign(sensor_id=nigdi, model_version="v3")
    assert forecast.write_rows(conn, theirs) == 6

    ask = TestClient(api.app)
    built = {"stations": ask.get("/stations"),
             "pashan-status": ask.get("/status"), "pashan-stats": ask.get("/stats"), "pashan-forecast": ask.get("/forecast"),
             "nigdi-status": ask.get(f"/status?sensor_id={nigdi}"), "nigdi-stats": ask.get(f"/stats?sensor_id={nigdi}"),
             "nigdi-forecast": ask.get(f"/forecast?sensor_id={nigdi}"),
             "refused-404": ask.get("/forecast?sensor_id=1")}
    assert [reply.status_code for reply in built.values()] == [200] * 7 + [404]

    # the made-up state is the state of that night, in what decides which parts an answer has
    pashan, theirs_now = built["pashan-stats"].json(), built["nigdi-stats"].json()
    assert pashan["live"]["scored_hours"] == 4 and len(built["pashan-forecast"].json()["forecasts"]) == 16
    assert [row["tier"] for row in pashan["live_by_tier"]] == ["day", "full", "short"]
    assert [row["model_version"] for row in pashan["live_by_version"]] == ["v1", VERSION]
    assert theirs_now["live"]["scored_hours"] == 0 and theirs_now["lead_time"]["forecasts_issued"] == 6
    assert built["nigdi-forecast"].json()["forecasts"] == []

    for name, reply in built.items():
        saved = json.loads((WEB_SAVED / f"{name}.json").read_text(encoding="utf-8"))
        ours, theirs_kinds = kinds_of(reply.json()), kinds_of(saved)
        assert set(ours) == set(theirs_kinds), (
            f"{name}: parts only the service builds: {sorted(set(ours) - set(theirs_kinds))}; "
            f"parts only the saved answer has: {sorted(set(theirs_kinds) - set(ours))}")
        different = {part: (ours[part], theirs_kinds[part]) for part in ours if ours[part] != theirs_kinds[part]}
        assert not different, f"{name}: another kind of value (the service's, the saved answer's): {different}"
