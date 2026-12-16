"""Is the weather the live job would read the same as the weather the archive gives for that hour later?

    python weather_live_check.py            # save one snapshot of the hours ahead -> data/weather_live_check/
    python weather_live_check.py --hourly   # one now, then one every hour at two minutes past, until Ctrl-C

Rule W is tested on an archive of past weather forecasts (Open-Meteo, previous_day1). The live job cannot
read that archive: it reads the latest forecast there is when it runs. A weather run takes hours to be
published, so the archive can hold a run that was not out yet when the job needed it, and the test would
then be kinder than real life. This script writes down what could really be read, and when. The comparison
with the archive comes two days later; its rule is in docs/decisions.md, 2026-12-16.

Each snapshot keeps the answers as they came, with the time of asking. A snapshot is never overwritten.
No PM2.5 is involved, no database and no key.
"""

import argparse
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent / "data" / "weather_live_check"
LATITUDE, LONGITUDE = 18.536457, 73.805454       # Panchawati_Pashan, from the locations table
MODEL = "gfs_global"
VARIABLES = ("temperature_2m", "relative_humidity_2m", "precipitation", "cloud_cover", "surface_pressure",
             "wind_speed_10m", "wind_direction_10m")
LATEST = "https://api.open-meteo.com/v1/forecast"
PREVIOUS = "https://previous-runs-api.open-meteo.com/v1/forecast"
MINUTE = 2                      # past the hour: the hourly job starts at :00 and takes about a minute
TRIES, WAIT = 3, 60             # a failed request is tried again after a minute, three times in all


def ask(url, names):
    """One request for the next three days, hours in UTC."""
    answer = requests.get(url, timeout=60, params={
        "latitude": LATITUDE, "longitude": LONGITUDE, "models": MODEL, "timezone": "GMT",
        "forecast_days": 3, "hourly": ",".join(names)})
    answer.raise_for_status()
    return answer.json()


def save():
    """Ask once and keep the answers in a new file. Returns its path."""
    asked_at = datetime.now(timezone.utc)
    snapshot = {
        "asked_at": asked_at.isoformat(), "model": MODEL,
        "latest": ask(LATEST, VARIABLES),
        "previous": ask(PREVIOUS, [f"{v}_previous_day{d}" for d in (1, 2) for v in VARIABLES])}
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{asked_at:%Y-%m-%dT%H%M%S}Z.json"
    with path.open("x", encoding="utf-8") as f:            # "x": fails if the file is already there
        json.dump(snapshot, f)
    return path


def save_with_retries():
    """save(), but a failed request costs at most this hour's snapshot and never ends the run."""
    for attempt in range(1, TRIES + 1):
        try:
            path = save()
        except requests.RequestException as problem:
            print(f"try {attempt} of {TRIES} failed: {type(problem).__name__}", flush=True)
            if attempt < TRIES:
                time.sleep(WAIT)
        else:
            print(f"saved {path.name}  ({len(list(OUT.glob('*.json')))} snapshots so far)", flush=True)
            return path
    print("no snapshot for this hour", flush=True)
    return None


def next_start(now):
    """The next time the clock shows MINUTE past an hour, after `now`."""
    start = now.replace(minute=MINUTE, second=0, microsecond=0)
    return start if start > now else start + timedelta(hours=1)


def wait_until(moment):
    """Look at the clock every 20 seconds. One long sleep would come out late after the laptop has slept."""
    while datetime.now(timezone.utc) < moment:
        time.sleep(20)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Save what the live job could read of the weather now.")
    parser.add_argument("--hourly", action="store_true", help="go on, one snapshot every hour, until Ctrl-C")
    args = parser.parse_args(argv)
    if not args.hourly:
        return 0 if save_with_retries() else 1
    try:
        while True:
            save_with_retries()
            wait_until(next_start(datetime.now(timezone.utc)))
    except KeyboardInterrupt:
        print("stopped")
        return 0


if __name__ == "__main__":
    sys.exit(main())
