"""The archive of past weather forecasts at the eight stations' own places, as files. For rule S.

    python -m aqi.rule_s.station_weather    # download the months that are not saved yet, then one table per station

The choice is in docs/decisions.md, 2026-12-18 (9): if rule W adopts weather, each station gets the weather of
its own place, asked at OpenAQ's coordinates, with the field that the live check picks for Pashan. Both fields
are saved, as for Pashan; this script chooses nothing.

The same code as Pashan's (weather.py): the same model, variables, months and checks; only the place and the
folders differ. Months go to data/weather_stations/<sensor>/. A saved month is never asked for again or
overwritten, and the first failed request stops the download. Tables: data/weather_gfs_<sensor>.csv, written
once. Pashan's months and table are not touched.

It reads no PM2.5 value and no database. From the stations' feature files it takes the hours only, to count the
rows that would have no complete weather.
"""

import json
import sys
import time

import requests

import weather
from aqi.rule_s.station_hours import STATIONS

PLACES = {                   # (latitude, longitude) from OpenAQ's API, 18 Dec 2026: docs/decisions.md, 2026-12-18 (9)
    12236443: (18.57304, 73.927715),      # Mhada Colony
    12243017: (18.616318, 73.765797),     # Thergaon
    12237996: (18.59051, 73.77946),       # Park Street Wakad
    12236463: (18.530085, 73.849598),     # Revenue Colony-Shivajinagar
    12236457: (18.664282, 73.763966),     # Transport Nagar-Nigdi
    12248370: (18.45445, 73.854155),      # Katraj Dairy
    12237987: (18.63673, 73.82487),       # Gavalinagar
    12238676: (18.60577, 73.749976),      # Bhumkar Nagar
}
FOLDER = weather.DATA / "weather_stations"


def months_of(sensor):
    return FOLDER / str(sensor)


def table_of(sensor):
    return weather.DATA / f"weather_gfs_{sensor}.csv"


def grid_point(folder):
    """Where the answers come from: the model's grid point next to the place, and its height in metres."""
    month = json.loads(sorted(folder.glob("*.json"))[0].read_text(encoding="utf-8"))
    return month["latitude"], month["longitude"], month["elevation"]


def save(sensor):
    """Download the missing months, then write the table once. Returns (table, months asked). Raises ValueError
    if a table is there that the saved months do not give."""
    asked = weather.download(months_of(sensor), PLACES[sensor])
    table = weather.build(months_of(sensor))
    path = table_of(sensor)
    if path.exists():
        if not weather.load(path).equals(table):
            raise ValueError(f"{path.name} is there and is not what the saved months give. Nothing written.")
    else:
        with path.open("x", encoding="utf-8") as f:
            table.to_csv(f, date_format="%Y-%m-%dT%H:%M:%SZ")
    return table, asked


def uncovered(sensor, table):
    """{day: rows}: usable rows of the station's feature file without complete weather in that field. Empty if
    the feature file is not built yet. Only the file's hours are used."""
    from dataset import usable
    from aqi.rule_s.station_features import path_of, read_features
    if not path_of(sensor).exists():
        return {}
    rows = usable(read_features(path_of(sensor))).index
    return {day: int(weather.lookup(rows, table, day).isna().any(axis=1).sum()) for day in weather.DAYS}


def main():
    print(f"{'Pashan (for comparison)':28s} grid point {grid_point(weather.MONTHS)}")
    shas, asked = {}, 0
    for sensor, name in STATIONS.items():
        if asked:
            time.sleep(weather.PAUSE)
        try:
            table, asked = save(sensor)
        except requests.RequestException as problem:
            print(f"stopped at {name} ({sensor}): {type(problem).__name__}. The saved months are kept; run it again later.")
            return 1
        except ValueError as problem:
            print(f"stopped at {name} ({sensor}): {problem}")
            return 1
        shas[sensor] = weather.fingerprint(table_of(sensor))
        print(f"{name:28s} {sensor}  {len(table)} hours, {table.index.min():%Y-%m-%d %H:%M} to "
              f"{table.index.max():%Y-%m-%d %H:%M} UTC, grid point {grid_point(months_of(sensor))}", flush=True)
        print(f"{'':28s} sha256 {shas[sensor]}", flush=True)
        missing = uncovered(sensor, table)
        print(f"{'':28s} " + ("; ".join(f"previous_day{day}: {n} usable rows without complete weather"
                                         for day, n in missing.items()) or "feature file not built yet"), flush=True)
    twins = {sha for sha in shas.values() if list(shas.values()).count(sha) > 1}
    print(f"stations with the very same table: {[s for s, sha in shas.items() if sha in twins] or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
