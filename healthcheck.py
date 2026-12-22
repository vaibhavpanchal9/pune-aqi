"""Is the pipeline alive?

    python healthcheck.py

Run it first thing every day (ten seconds). It also runs as the last step of
the GitHub Actions job. It answers two different questions separately:

  * Did OUR job run successfully recently?        -> if not, exit 1 (job turns red)
  * Is THEIR data (CPCB via OpenAQ) fresh?         -> if not, warn but exit 0;
                                                      nothing on our side can fix it

Mixing the two means the alarm blames you for their outage. On 26 Oct 2026 the
whole Pune feed stopped for three days while this job ran fine every two hours.

Every model in models/live.json gets a line too: when it last issued, how many hours ahead it has on
file, and how many origin hours of the day before had a reading but got no forecast from it (their
target hours have passed, so those forecasts are lost). A model quiet for more than QUIET_HOURS is
named in a warning, for example while Open-Meteo gives no weather; that does not turn the job red
(docs/decisions.md, 2026-12-18 (15)).

A model with one tier only, like a station's v3 with the full tier alone, is different: it issues
nothing for an hour whose last 7 days of readings are not complete, so it is often quiet and that is
normal. It is not warned about for being quiet. It is warned about when an hour of the day before had
every column and still got no forecast, and when its station's own readings are old
(docs/decisions.md, 2026-12-21 (5)). The lines per model never decide the verdict and never stop it.
"""

import os                # NEW
import sys

from db import get_conn
from modelfile import live_models, load_model, tiers_of

STALE_HOURS = 12          # no successful run for this long = OUR pipeline is broken
UPSTREAM_HOURS = 6       # NEW: newest reading older than this = THEIR feed is lagging
QUIET_HOURS = 6           # a model that issued nothing for this long is named in a warning; the job stays green

LAST_ISSUED = """
    SELECT EXTRACT(EPOCH FROM (now() - max(issued_at))) / 3600, count(*) FILTER (WHERE target_time > now())
    FROM forecasts WHERE sensor_id = %s AND model_version = %s"""
MISSED = """
    SELECT count(*) FROM measurements m
    WHERE m.sensor_id = %s AND m.source = 'openaq'
      AND m.measured_at > now() - interval '48 hours' AND m.measured_at <= now() - interval '24 hours'
      AND NOT EXISTS (SELECT 1 FROM forecasts f
                      WHERE f.sensor_id = m.sensor_id AND f.model_version = %s AND f.origin_time = m.measured_at)"""


# For a model with one tier: the hours among MISSED that this model could have been asked about. The reading
# arrived before its target hour began, and that target hour came after the model's first forecast was written.
MISSED_IN_TIME = """
    SELECT m.measured_at FROM measurements m
    WHERE m.sensor_id = %s AND m.source = 'openaq'
      AND m.measured_at > now() - interval '48 hours' AND m.measured_at <= now() - interval '24 hours'
      AND m.ingested_at < m.measured_at + interval '24 hours'
      AND m.measured_at + interval '24 hours' > (SELECT min(issued_at) FROM forecasts
                                                 WHERE sensor_id = %s AND model_version = %s)
      AND NOT EXISTS (SELECT 1 FROM forecasts f
                      WHERE f.sensor_id = m.sensor_id AND f.model_version = %s AND f.origin_time = m.measured_at)
    ORDER BY m.measured_at"""
NEWEST_READING = """
    SELECT EXTRACT(EPOCH FROM (now() - max(measured_at))) / 3600 FROM measurements
    WHERE sensor_id = %s AND source = 'openaq'"""


def seen_of(cur, spec):
    """(version, sensor, hours since it last issued or None, hours ahead on file, origin hours of the day before
    with a reading and no forecast) for one model."""
    version, sensor = spec["version"], int(spec["sensor_id"])
    cur.execute(LAST_ISSUED, (sensor, version))
    since, ahead = cur.fetchone()
    cur.execute(MISSED, (sensor, version))
    return version, sensor, None if since is None else float(since), int(ahead), int(cur.fetchone()[0])


def models_seen(cur):
    """[seen_of(model)] for every model in models/live.json."""
    return [seen_of(cur, load_model(path)) for path in live_models()["run"]]


def one_tier(spec):
    """True for a model with a single tier, like a station's v3 with the full tier alone."""
    return len(tiers_of(spec)) == 1


def with_every_column(spec, hours):
    """How many of these origin hours have every column of the model's tier, by the hourly job's own code
    (forecast.py) on the readings in the table now. pandas and forecast.py are imported here and not at the top:
    the API imports this module for two numbers and has neither."""
    if not hours:
        return 0
    import pandas as pd
    import forecast
    hours = pd.DatetimeIndex(pd.to_datetime(list(hours), utc=True))
    since = hours.min() - pd.Timedelta(days=forecast.LOOKBACK_DAYS)
    f = forecast.feature_rows(forecast.load_readings(int(spec["sensor_id"]), since=since.to_pydatetime()))
    rows = f.loc[f.index.intersection(hours)]
    return int(forecast.assign_tiers(rows, tiers_of(spec)).notna().sum())


def alone_seen(cur, spec):
    """For a model with one tier: (how many hours of the day before had every column and got no forecast,
    hours since its station's newest reading or None)."""
    version, sensor = spec["version"], int(spec["sensor_id"])
    cur.execute(MISSED_IN_TIME, (sensor, sensor, version, version))
    could = with_every_column(spec, [row[0] for row in cur.fetchall()])
    cur.execute(NEWEST_READING, (sensor,))
    age = cur.fetchone()[0]
    return could, None if age is None else float(age)


def alone_lines(seen, could, reading_age, late_hours=UPSTREAM_HOURS):
    """(line, [(label, warning)]) for a model with one tier. Being quiet is no warning for it."""
    version, sensor, since, ahead, missed = seen
    when = "never issued" if since is None else f"issued {since:.1f} h ago"
    reading = "no reading yet" if reading_age is None else f"newest reading {reading_age:.1f} h old"
    line = (f"  model {version} {sensor:<10}: {when}, {ahead} h ahead on file, "
            f"{missed} hours of the day before without a forecast, {could} of them with every column; {reading}")
    warnings = []
    if could:
        warnings.append(("MISSED", f"{version} for sensor {sensor} issued nothing for {could} hours of the day "
                                   f"before that had every column"))
    if reading_age is None or reading_age > late_hours:
        warnings.append(("LATE", f"sensor {sensor} has no reading yet" if reading_age is None else
                         f"the newest reading of sensor {sensor} is {reading_age:.1f} h old"))
    return line, warnings


def model_lines(seen, quiet_hours=QUIET_HOURS):
    """(lines, warnings): one line per model; a model quiet for longer than quiet_hours also gets a warning."""
    lines, warnings = [], []
    for version, sensor, since, ahead, missed in seen:
        when = "never issued" if since is None else f"issued {since:.1f} h ago"
        lines.append(f"  model {version} {sensor:<10}: {when}, {ahead} h ahead on file, "
                     f"{missed} hours of the day before without a forecast")
        if since is None or since > quiet_hours:
            warnings.append(f"{version} for sensor {sensor} has issued nothing "
                            + ("yet" if since is None else f"for {since:.1f} h"))
    return lines, warnings


def model_report(cur):
    """(lines, [(label, warning)]) for every model in models/live.json, in the order of the list."""
    lines, warnings = [], []
    for path in live_models()["run"]:
        spec = load_model(path)
        seen = seen_of(cur, spec)
        if one_tier(spec):
            line, more = alone_lines(seen, *alone_seen(cur, spec))
            lines.append(line)
            warnings += more
        else:
            ours, quiet = model_lines([seen])
            lines += ours
            warnings += [("QUIET", warning) for warning in quiet]
    return lines, warnings


def main():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM measurements")
        total_rows = cur.fetchone()[0]

        cur.execute("""
            SELECT max(measured_at),
                   EXTRACT(EPOCH FROM (now() - max(measured_at))) / 3600
            FROM measurements
        """)
        latest, hours_stale = cur.fetchone()

        cur.execute("""
            SELECT min(measured_at), max(measured_at),
                   count(DISTINCT sensor_id)
            FROM measurements
        """)
        first_reading, last_reading, n_sensors = cur.fetchone()

        cur.execute("""
            SELECT status, count(*)
            FROM ingestion_runs
            WHERE run_at > now() - interval '24 hours'
            GROUP BY status ORDER BY status
        """)
        recent_runs = cur.fetchall()

        cur.execute("""
            SELECT run_at, status, rows_inserted, error_text
            FROM ingestion_runs ORDER BY run_at DESC LIMIT 1
        """)
        last_run = cur.fetchone()

        # The number that eventually goes on your resume.
        cur.execute("""
            SELECT EXTRACT(DAY FROM (now() - min(run_at)))
            FROM ingestion_runs WHERE status IN ('ok', 'partial')
        """)
        days_running = cur.fetchone()[0]

        # NEW: age of OUR last successful run — this decides red or green.
        cur.execute("""
            SELECT EXTRACT(EPOCH FROM (now() - max(run_at))) / 3600
            FROM ingestion_runs WHERE status IN ('ok', 'partial')
        """)
        hours_since_ok_run = cur.fetchone()[0]

    try:                              # the lines per model are extra: they never decide the verdict or stop it
        with get_conn() as conn, conn.cursor() as cur:
            lines, warnings = model_report(cur)
    except Exception as problem:
        lines, warnings = [f"  models              : no lines per model ({type(problem).__name__}: {problem})"], []

    print("=" * 58)
    print("  PUNE AQI PIPELINE HEALTH")
    print("=" * 58)
    print(f"  total rows          : {total_rows:,}")
    print(f"  distinct sensors    : {n_sensors}")
    print(f"  data range          : {first_reading}  ->  {last_reading}")
    print(f"  hours since newest  : {hours_stale:.1f}" if hours_stale is not None
          else "  hours since newest  : no data yet")
    print(f"  days collecting     : {int(days_running) if days_running else 0}")
    print("-" * 58)
    print("  runs in last 24h    :", ", ".join(f"{s}={c}" for s, c in recent_runs) or "none")
    if last_run:
        run_at, status, inserted, err = last_run
        print(f"  last run            : {run_at:%Y-%m-%d %H:%M}  {status}  (+{inserted} rows)")
        if err:
            print(f"  last error          : {err[:120]}")
    print("-" * 58)
    for line in lines:
        print(line)
    for label, warning in warnings:
        print(f"  {label}: {warning}. The job stays green (docs/runbook.md).")
        if os.getenv("GITHUB_ACTIONS"):
            print(f"::warning::{warning}")
    print("=" * 58)

    # NEW from here down: two verdicts instead of one.
    pipeline_ok = hours_since_ok_run is not None and hours_since_ok_run < STALE_HOURS
    upstream_ok = hours_stale is not None and hours_stale < UPSTREAM_HOURS

    if not pipeline_ok:
        age = f"{hours_since_ok_run:.1f} h ago" if hours_since_ok_run is not None else "never"
        print(f"  STATUS: BROKEN — last successful run: {age} (limit {STALE_HOURS} h).")
        print("  Check the Actions tab: did the schedule fire? Are the two secrets")
        print("  still valid? Read 'last error' above.\n")
        return 1

    if not upstream_ok:
        age = f"{hours_stale:.1f} h old" if hours_stale is not None else "absent"
        print(f"  STATUS: OK (our job runs) — UPSTREAM LAG: newest reading is {age}.")
        print("  Nothing to fix here. If it lasts more than a day, note the dates")
        print("  in docs/data_quality.md.\n")
        if os.getenv("GITHUB_ACTIONS"):
            # GitHub turns this line into a yellow annotation on the run page.
            print(f"::warning::upstream lag: newest reading is {age}; our job is fine")
        return 0

    print("  STATUS: OK\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())