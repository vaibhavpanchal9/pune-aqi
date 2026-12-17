"""The final PM2.5 values of the eight new stations, asked again from OpenAQ, as files. For rule S.

    python station_hours.py          # download the stations that are not saved yet, then say what is there

Our own table holds many hours that were saved before they were complete (docs/decisions.md, 2026-12-16 (2)).
Rule S is tested on OpenAQ's final values instead (2026-12-18), so all eight stations are on the same footing.

One file per station: data/stations/openaq_<sensor>.csv, one row per hour in UTC: `value`, and `quarters`,
the number of quarter-hour values the hour is made of. The hours run from 18 Feb 2025 to 12 Nov 2026 23:30
UTC: rule S's last row is 11 Nov 23:30, and what it forecasts is 24 hours later. The frozen file of Pashan
ends at the same hour, so the six windows are the same. Values are kept as they came: the quality rules are
applied later, by dataset.py. A saved station is never asked for again or overwritten.

OpenAQ is asked month by month: one request for all 21 months was answered with "timed out" (18 Dec 2026).

This script reads no database and writes none. A failed request stops it; the stations already saved stay.
"""

import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from openaq_client import OpenAQError, iter_sensor_hours
from weather import fingerprint, month_windows

FOLDER = Path(__file__).resolve().parent / "data" / "stations"
STATIONS = {12236443: "Mhada Colony", 12243017: "Thergaon", 12237996: "Park Street Wakad",
            12236463: "Revenue Colony-Shivajinagar", 12236457: "Transport Nagar-Nigdi", 12248370: "Katraj Dairy",
            12237987: "Gavalinagar", 12238676: "Bhumkar Nagar"}
FIRST_DAY, LAST_DAY = date(2025, 2, 18), date(2026, 11, 13)
LAST = pd.Timestamp("2026-11-12T23:30Z")                   # the target of rule S's last row, 11 Nov 23:30
PAUSE = 1                                                  # seconds between two months


def path_of(sensor):
    return FOLDER / f"openaq_{sensor}.csv"


def ask(sensor):
    """Every hour OpenAQ has for this sensor, up to LAST. The stamp is the start of the hour."""
    rows = {}                                              # by stamp: an hour at the edge of two months comes once
    for start, end in month_windows(FIRST_DAY, LAST_DAY):
        for page in iter_sensor_hours(sensor, f"{start}T00:00:00Z", f"{end + timedelta(days=1)}T00:00:00Z"):
            for r in page["results"]:
                if r.get("value") is not None:
                    rows[r["period"]["datetimeFrom"]["utc"]] = (float(r["value"]), r["coverage"]["observedCount"])
        time.sleep(PAUSE)
    table = pd.DataFrame.from_dict(rows, orient="index", columns=["value", "quarters"])
    table.index = pd.to_datetime(table.index, utc=True)
    table.index.name = "ts"
    return table.sort_index().loc[:LAST]


def save(sensor):
    """Ask, then write the file. Nothing is written if the answer is empty or the request fails."""
    table = ask(sensor)
    if table.empty:
        raise ValueError(f"OpenAQ gave no hours for {STATIONS[sensor]} ({sensor})")
    FOLDER.mkdir(parents=True, exist_ok=True)
    with path_of(sensor).open("x", encoding="utf-8") as f:
        table.to_csv(f, date_format="%Y-%m-%dT%H:%M:%SZ")
    return table


def load(sensor):
    table = pd.read_csv(path_of(sensor), index_col="ts", parse_dates=["ts"])
    table.index = pd.to_datetime(table.index, utc=True)
    return table


def main():
    for sensor, name in STATIONS.items():
        if not path_of(sensor).exists():
            try:
                save(sensor)
            except (OpenAQError, ValueError) as problem:
                print(f"stopped at {name} ({sensor}): {problem}")
                return 1
        table = load(sensor)
        possible = len(pd.date_range(table.index.min(), LAST, freq="h"))
        print(f"{name:28s} {sensor}  {len(table):6d} hours, {table.index.min():%Y-%m-%d} to "
              f"{table.index.max():%Y-%m-%d %H:%M}, {100 * (1 - len(table) / possible):4.1f}% missing, "
              f"{int((table['quarters'] < 4).sum()):5d} made of fewer than 4 quarters, "
              f"{path_of(sensor).stat().st_size} bytes", flush=True)
        print(f"{'':28s} sha256 {fingerprint(path_of(sensor))}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
