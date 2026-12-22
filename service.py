"""Step 10 (3/3), part a. The queries behind the API: one function per endpoint, plain dicts out.

    python service.py            # prints what /health, /forecast and /stats would return, no server needed

Kept apart from app.py so that (1) the route layer can be tested with fake data and no database, and
(2) the same numbers can be printed from a terminal when something looks wrong. Every function opens
one connection, runs its queries, and closes it. Answers are reused for a short time (CACHE_SECONDS),
so most requests touch no database at all. Neon's free tier sleeps when idle, so the first uncached
request after a quiet spell can take a second.

Which model serves each station is read from models/live.json, and each model's version, tiers and
walk-forward figures from its file (modelfile.py), so the API cannot drift from what forecast.py writes.
Asked without a station, every route answers for Pashan, the station of DEFAULT_MODEL, as it always did.
"""

import functools
import json
import os
import threading
import time
from contextlib import closing
from datetime import datetime, timezone

from db import get_conn
from healthcheck import STALE_HOURS, UPSTREAM_HOURS
from modelfile import DEFAULT_MODEL, live_models, load_model, tiers_of

# station -> the model that serves it (docs/decisions.md, 2026-12-18 (15)); until the launch, Pashan with v2 alone
SERVED = {sensor: load_model(path) for sensor, path in live_models()["serve"].items()}
SENSOR = int(load_model(DEFAULT_MODEL)["sensor_id"])           # Pashan: the answer when no sensor_id is given
if SENSOR not in SERVED:
    raise RuntimeError(f"models/live.json serves no model for sensor {SENSOR}, the station answered by default")
SPEC = SERVED[SENSOR]
TIERS = tiers_of(SPEC)
MODEL_VERSION = SPEC["version"]
HORIZON = int(SPEC["horizon_hours"])
BAND = TIERS[0]["band"]


def running_commit(environ=os.environ):
    """The git commit this API runs. Render sets RENDER_GIT_COMMIT for every build; anywhere else it is unknown.
    /status names it, so a deploy can be checked from outside: after a push, /status must name the new commit."""
    return environ.get("RENDER_GIT_COMMIT") or "unknown"


COMMIT = running_commit()

# forecast f scored against the reading m at its target hour; o is the reading at its origin hour,
# i.e. what "same as 24 hours ago" would have said. The actual is kept only if the value policy keeps it.
SCORED = """
    FROM forecasts f
    JOIN measurements m
      ON m.sensor_id = f.sensor_id AND m.measured_at = f.target_time AND m.source = 'openaq'
    LEFT JOIN measurements o
      ON o.sensor_id = f.sensor_id AND o.measured_at = f.origin_time AND o.source = 'openaq'
    WHERE f.sensor_id = %s AND m.value > 0 AND m.value < 985
"""
SCORE_COLUMNS = """
    count(*),
    avg(abs(f.point - m.value)),
    avg(f.point - m.value),
    avg((m.value BETWEEN f.lower AND f.upper)::int),
    avg(f.upper - f.lower),
    avg(abs(o.value - m.value)),
    min(f.target_time), max(f.target_time)
"""


# How long an answer is reused before the database is asked again. Forecasts change once an hour, so a
# minute-old answer is the same answer; without this, every request from the public address would open
# a database connection, and a burst of requests would keep the free-tier database awake all day.
CACHE_SECONDS = {"health": 30, "forecast": 60, "stats": 300, "stations": 300}


def cached(seconds):
    """Remember a function's answer for `seconds`, per set of arguments.

    An error is never remembered: the next call asks again. The slow call runs outside the lock, so a
    slow query does not block answers that are already in memory.
    """
    def wrap(fn):
        store, lock = {}, threading.Lock()

        @functools.wraps(fn)
        def inner(*args, **kwargs):
            key = (args, tuple(sorted(kwargs.items())))
            with lock:
                hit = store.get(key)
                if hit is not None and time.monotonic() - hit[0] < seconds:
                    return hit[1]
            value = fn(*args, **kwargs)
            with lock:
                store[key] = (time.monotonic(), value)
            return value

        inner.cache_clear = store.clear
        return inner
    return wrap


def _hours(delta):
    return None if delta is None else round(delta.total_seconds() / 3600, 1)


def _one(cur, sql, params=()):
    cur.execute(sql, params)
    return cur.fetchone()


def _r(x, digits=2):
    return None if x is None else round(float(x), digits)


def _score(row):
    """A SCORE_COLUMNS row as a dict."""
    scored, mae, bias, cov, width, pers, first, last = row
    return {"scored_hours": int(scored), "mae": _r(mae), "bias": _r(bias), "coverage_80": _r(cov, 3),
            "mean_width": _r(width, 1), "persistence_mae": _r(pers), "first_scored": first, "last_scored": last}


# ----------------------------------------------------------------------------- /health
@cached(CACHE_SECONDS["health"])
def health(sensor_id=SENSOR):
    """Is the job alive, how old is this station's newest reading, and what its served model has on file.
    Without a station it answers for Pashan, as it always did."""
    version = SERVED[sensor_id]["version"]
    now = datetime.now(timezone.utc)
    with closing(get_conn()) as conn, conn.cursor() as cur:
        newest, = _one(cur, "SELECT max(measured_at) FROM measurements WHERE sensor_id = %s AND source = 'openaq'",
                       (sensor_id,))
        last_ok, runs_24h = _one(cur, """
            SELECT max(run_at) FILTER (WHERE status IN ('ok', 'partial')),
                   count(*)    FILTER (WHERE status IN ('ok', 'partial') AND run_at > now() - interval '24 hours')
            FROM ingestion_runs""")
        ahead, newest_target, last_issued = _one(cur, """
            SELECT count(*) FILTER (WHERE target_time > now()), max(target_time), max(issued_at)
            FROM forecasts WHERE sensor_id = %s AND model_version = %s""", (sensor_id, version))

    since_run = _hours(None if last_ok is None else now - last_ok)
    since_reading = _hours(None if newest is None else now - newest)
    pipeline_ok = since_run is not None and since_run < STALE_HOURS
    upstream_ok = since_reading is not None and since_reading < UPSTREAM_HOURS
    status = "broken" if not pipeline_ok else ("ok" if upstream_ok else "upstream_lag")
    return {
        "status": status,
        "checked_at": now,
        "pipeline": {"last_ok_run": last_ok, "hours_since_ok_run": since_run, "runs_last_24h": int(runs_24h),
                     "stale_after_hours": STALE_HOURS},
        "data": {"sensor_id": sensor_id, "newest_reading": newest, "hours_since_newest": since_reading,
                 "upstream_lag_after_hours": UPSTREAM_HOURS},
        "forecasts": {"model_version": version, "hours_ahead_on_file": int(ahead),
                      "newest_target": newest_target, "last_issued": last_issued},
    }


# ----------------------------------------------------------------------------- /forecast
def station_name(cur, sensor_id):
    row = _one(cur, """
        SELECT l.name FROM sensors s JOIN locations l ON l.location_id = s.location_id
        WHERE s.sensor_id = %s""", (sensor_id,))
    return None if row is None else row[0]


@cached(CACHE_SECONDS["forecast"])
def forecast(sensor_id=SENSOR):
    """The forecasts of the station's served model on file for hours still ahead, oldest target first."""
    spec = SERVED[sensor_id]
    band = tiers_of(spec)[0]["band"]
    with closing(get_conn()) as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT target_time, point, lower, upper, issued_at, origin_time, tier
            FROM forecasts
            WHERE sensor_id = %s AND model_version = %s AND target_time > now()
            ORDER BY target_time""", (sensor_id, spec["version"]))
        rows = cur.fetchall()
        station = station_name(cur, sensor_id)
    return {
        "sensor_id": sensor_id,
        "station": station,
        "model_version": spec["version"],
        "horizon_hours": int(spec["horizon_hours"]),
        "band": f"{band['nominal_coverage']:.0%} interval ({band['method']})",
        "data_as_of": max((r[5] for r in rows), default=None),
        "forecasts": [{"target_time": r[0], "point": r[1], "lower": r[2], "upper": r[3], "issued_at": r[4],
                       "tier": r[6]} for r in rows],
    }


# ----------------------------------------------------------------------------- /stats
@cached(CACHE_SECONDS["stats"])
def stats(sensor_id=SENSOR):
    """Live accuracy (the served version, per tier, and per version), lead time, availability, walk-forward."""
    spec = SERVED[sensor_id]
    version, tiers = spec["version"], tiers_of(spec)
    with closing(get_conn()) as conn, conn.cursor() as cur:
        live = _score(_one(cur, f"SELECT {SCORE_COLUMNS} {SCORED} AND f.model_version = %s",
                           (sensor_id, version)))
        cur.execute(f"SELECT f.tier, {SCORE_COLUMNS} {SCORED} AND f.model_version = %s GROUP BY f.tier ORDER BY f.tier",
                    (sensor_id, version))
        by_tier = [{"tier": row[0], **_score(row[1:])} for row in cur.fetchall()]
        cur.execute(f"SELECT f.model_version, {SCORE_COLUMNS} {SCORED} GROUP BY f.model_version "
                    f"ORDER BY f.model_version", (sensor_id,))
        by_version = [{"model_version": row[0], **_score(row[1:])} for row in cur.fetchall()]
        n, delay, lead, min_lead = _one(cur, """
            SELECT count(*),
                   avg(EXTRACT(EPOCH FROM (issued_at - origin_time)) / 3600),
                   avg(EXTRACT(EPOCH FROM (target_time - issued_at)) / 3600),
                   min(EXTRACT(EPOCH FROM (target_time - issued_at)) / 3600)
            FROM forecasts WHERE sensor_id = %s AND model_version = %s""", (sensor_id, version))
        with_fc, = _one(cur, """
            SELECT count(DISTINCT target_time) FROM forecasts
            WHERE sensor_id = %s AND target_time > now() - interval '7 days' AND target_time <= now()""",
                        (sensor_id,))

    live["note"] = "forecasts whose target hour now has a reading, scored as issued; never revised"
    return {
        "sensor_id": sensor_id,
        "model_version": version,
        "live": live,
        "live_by_tier": by_tier,
        "live_by_version": by_version,
        "lead_time": {"forecasts_issued": int(n), "mean_issue_delay_hours": _r(delay, 1),
                      "mean_lead_hours": _r(lead, 1), "min_lead_hours": _r(min_lead, 1)},
        "availability_7d": {"hours_with_forecast": int(with_fc), "hours": 168, "share": _r(with_fc / 168, 3)},
        "tiers": [{"name": t["name"], "features": len(t["features"]), "needs_hours": t.get("needs_hours"),
                   "walk_forward": t.get("walk_forward")} for t in tiers],
        "walk_forward": spec.get("cascade") or spec.get("walk_forward"),
        "trained_on": tiers[0]["trained_on"],
    }


# ----------------------------------------------------------------------------- /stations
@cached(CACHE_SECONDS["stations"])
def stations():
    """Every served station in the order of models/live.json, the default one first: its sensor, its name, its
    model, and the weather field that model reads (None for a model without weather)."""
    order = [SENSOR] + [sensor for sensor in SERVED if sensor != SENSOR]
    with closing(get_conn()) as conn, conn.cursor() as cur:
        names = {sensor: station_name(cur, sensor) for sensor in order}
    return {"default": SENSOR,
            "stations": [{"sensor_id": sensor, "station": names[sensor], "model_version": SERVED[sensor]["version"],
                          "weather": (SERVED[sensor].get("weather") or {}).get("field")} for sensor in order]}


if __name__ == "__main__":
    for name, fn in [("/health", health), ("/forecast", forecast), ("/stats", stats), ("/stations", stations)]:
        print(f"\n{name}")
        print(json.dumps(fn(), indent=2, default=str))
