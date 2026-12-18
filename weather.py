"""The archive of past weather forecasts for Pashan, as files, and the 16 weather columns of rule W.

    python weather.py            # download the months that are not saved yet, then build one table

Source: Open-Meteo's Previous Runs API, model GFS. `previous_day1` is the forecast from the newest run that
started at least 24 hours before the hour, `previous_day2` at least 48 hours before. Both are downloaded;
the live check (docs/decisions.md, 2026-12-16) decides which one rule W uses. The weather that really
happened is never asked for: a forecast made a day ahead cannot know it.

Each month's answer is saved as it came in data/weather/, and a saved month is never asked for again or
overwritten. The first failed request stops the download; run it again later and it goes on from there.
The table is data/weather_gfs_pashan.csv, one row per hour in UTC. Its fingerprint is printed.
station_weather.py uses the same functions for the eight stations, each at its own place and in its own folder.

Nothing is filled in. If a row needs an hour that the archive does not have, weather_columns() stops.
This script reads no PM2.5 value and no database. From the frozen file it takes the hours only.
"""

import hashlib
import json
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from weather_live_check import LATITUDE, LONGITUDE, MODEL, PREVIOUS, VARIABLES

DATA = Path(__file__).resolve().parent / "data"
MONTHS = DATA / "weather"
TABLE = DATA / "weather_gfs_pashan.csv"
FROZEN = DATA / "features_12238693_frozen_2026-11-11.csv"
FIRST, LAST = date(2025, 2, 25), date(2026, 11, 13)     # the frozen file's usable rows and their targets
DAYS = (1, 2)                                           # previous_day1 and previous_day2
PAUSE = 5                                               # seconds between requests: large or fast ones were refused

HALF_HOUR = pd.Timedelta("30min")                       # a reading stamped 02:30 covers 02:30-03:30: its middle is 03:00
HORIZON = pd.Timedelta("24h")
COLUMNS = ("temperature_2m", "relative_humidity_2m", "precipitation", "cloud_cover", "surface_pressure",
           "wind_speed_10m", "wind_east", "wind_north")


# ----------------------------------------------------------------------------- download
def month_windows(first=FIRST, last=LAST):
    """(first day, last day) of every month from `first` to `last`, both included."""
    windows, start = [], first
    while start <= last:
        next_month = (start.replace(day=1) + timedelta(days=32)).replace(day=1)
        windows.append((start, min(next_month - timedelta(days=1), last)))
        start = next_month
    return windows


def ask(start, end, place=None):
    """One request: every variable, both previous days, hours in UTC. `place` is (latitude, longitude),
    Pashan's if none is given."""
    latitude, longitude = place or (LATITUDE, LONGITUDE)
    answer = requests.get(PREVIOUS, timeout=60, params={
        "latitude": latitude, "longitude": longitude, "models": MODEL, "timezone": "GMT",
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "hourly": ",".join(f"{v}_previous_day{d}" for d in DAYS for v in VARIABLES)})
    answer.raise_for_status()
    return answer.json()


def download(folder=None, place=None):
    """Save every month that is not saved yet, in `folder` (Pashan's if none is given), asked at `place`.
    Raises at the first failed request."""
    folder = folder or MONTHS
    folder.mkdir(parents=True, exist_ok=True)
    asked = 0
    for start, end in month_windows():
        path = folder / f"{start}_{end}.json"
        if path.exists():
            continue
        if asked:
            time.sleep(PAUSE)
        month = ask(start, end, place)
        asked += 1
        hours_of(month, start, end)                     # a wrong answer is not saved
        with path.open("x", encoding="utf-8") as f:
            json.dump(month, f)
        print(f"saved {path.name}", flush=True)
    return asked


# ----------------------------------------------------------------------------- one table
def hours_of(month, start, end):
    """The month's answer as a table. Stops if it is not exactly the hours that were asked for, in UTC."""
    if month["utc_offset_seconds"] != 0:
        raise ValueError(f"{start}: the hours are not in UTC")
    table = pd.DataFrame(month["hourly"])
    table.index = pd.to_datetime(table.pop("time"), utc=True)
    table.index.name = "valid_utc"
    expected = pd.date_range(start.isoformat(), f"{end}T23:00", freq="h", tz="UTC")
    if not table.index.equals(expected):
        raise ValueError(f"{start}: {len(table)} hours came back, {len(expected)} were asked for")
    return table.astype(float)


def build(folder=None):
    """All saved months of `folder` (Pashan's if none is given) as one table. Stops if the place or the units
    changed on the way."""
    folder = folder or MONTHS
    tables, places = [], set()
    for start, end in month_windows():
        month = json.loads((folder / f"{start}_{end}.json").read_text(encoding="utf-8"))
        places.add((month["latitude"], month["longitude"], month["elevation"],
                    json.dumps(month["hourly_units"], sort_keys=True)))
        tables.append(hours_of(month, start, end))
    if len(places) != 1:
        raise ValueError(f"the place or the units are not the same in every month: {places}")
    return pd.concat(tables)


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path=TABLE):
    table = pd.read_csv(path, index_col="valid_utc", parse_dates=["valid_utc"])
    table.index = pd.to_datetime(table.index, utc=True)
    return table


# ----------------------------------------------------------------------------- the 16 columns
def eight(table, day):
    """The eight columns of one previous day. The wind becomes an east-west and a north-south part, because
    359 degrees and 1 degree are almost the same wind but far apart as numbers. The direction says where
    the wind comes FROM, so a west wind (270) blows towards the east: wind_east is positive."""
    one = pd.DataFrame({v: table[f"{v}_previous_day{day}"] for v in VARIABLES})
    angle = np.radians(one.pop("wind_direction_10m"))
    one["wind_east"] = -one["wind_speed_10m"] * np.sin(angle)
    one["wind_north"] = -one["wind_speed_10m"] * np.cos(angle)
    return one[list(COLUMNS)]


def lookup(rows, table, day):
    """The 16 columns for the rows stamped `rows`, missing hours as NaN."""
    values = eight(table, day)
    rows = pd.DatetimeIndex(rows)
    own = values.reindex(rows + HALF_HOUR).set_axis(rows).add_prefix("own_")
    target = values.reindex(rows + HORIZON + HALF_HOUR).set_axis(rows).add_prefix("target_")
    return pd.concat([target, own], axis=1)


def weather_columns(rows, table, day):
    """lookup(), but it stops if a single value is missing. Nothing is ever filled in."""
    joined = lookup(rows, table, day)
    missing = int(joined.isna().any(axis=1).sum())
    if missing:
        raise ValueError(f"previous_day{day}: {missing} of {len(joined)} rows have no complete weather")
    return joined


def main():
    try:
        download()
    except requests.RequestException as problem:
        print(f"stopped: {type(problem).__name__}. The saved months are kept; run it again later.")
        return 1
    table = build()
    if TABLE.exists():
        if not load().equals(table):
            print(f"{TABLE.name} is already there and is not what the saved months give. Nothing written.")
            return 1
    else:
        with TABLE.open("x", encoding="utf-8") as f:
            table.to_csv(f, date_format="%Y-%m-%dT%H:%M:%SZ")
    print(f"{TABLE.name}: {len(table)} hours, {table.index.min()} to {table.index.max()}")
    print(f"sha256 {fingerprint(TABLE)}")

    from dataset import usable
    frozen = pd.read_csv(FROZEN, index_col="ts", parse_dates=["ts"])
    rows = pd.to_datetime(usable(frozen).index, utc=True)
    for day in DAYS:
        missing = int(lookup(rows, table, day).isna().any(axis=1).sum())
        print(f"previous_day{day}: {missing} of the frozen file's {len(rows)} usable rows have no complete weather")
    return 0


if __name__ == "__main__":
    sys.exit(main())
