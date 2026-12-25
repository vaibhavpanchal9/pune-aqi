"""Do the weather values of rules W and S make sense? Reads the weather tables, changes nothing.

    python -m aqi.rule_w.weather_quality   # Pashan's table -> results/weather_quality.txt
    python -m aqi.rule_w.weather_quality --stations   # the eight stations' tables -> results/station_weather_quality.txt, once

The same idea as quality_report.py for PM2.5: every statement about the weather data points at a number
printed here. It looks for empty and impossible values, a clock that is off (the hottest hour of the day),
and stretches where the values do not move. Nothing is edited or removed: rules W and S use the values as they
came. Every station's table gets exactly the checks that Pashan's got. No PM2.5 is involved.
"""

import argparse
import sys

import pandas as pd

import weather
from aqi import frozen
from aqi.paths import ROOT
from aqi.rule_s import station_weather
from aqi.rule_s.station_hours import STATIONS

RESULT = ROOT / "results" / "weather_quality.txt"
STATION_RESULT = RESULT.parent / "station_weather_quality.txt"
POSSIBLE = {"relative_humidity_2m": (0, 100), "precipitation": (0, None), "cloud_cover": (0, 100),
            "wind_speed_10m": (0, None), "wind_direction_10m": (0, 360)}
CAN_STAND_STILL = ("precipitation", "cloud_cover")      # 0 mm, 0% and 100% for many hours are normal


def one_day(table, day):
    """The seven variables as they came, for previous_day1 or previous_day2."""
    return pd.DataFrame({v: table[f"{v}_previous_day{day}"] for v in weather.VARIABLES})


def impossible(values):
    """Every value outside what its variable can be: hour, variable, value."""
    found = []
    for name, (low, high) in POSSIBLE.items():
        column = values[name]
        out = column < low if high is None else (column < low) | (column > high)
        found += [(hour, name, value) for hour, value in column[out].items()]
    return pd.DataFrame(found, columns=["hour_utc", "variable", "value"])


def longest_still(values):
    """The longest number of hours in a row with exactly the same values."""
    values = pd.DataFrame(values)
    moved = (values != values.shift()).any(axis=1)
    return int(values.groupby(moved.cumsum()).size().max())


def by_hour(values):
    """Average temperature per hour of the day (UTC)."""
    return values["temperature_2m"].groupby(values.index.hour).mean()


def in_india(hour):
    minutes = hour * 60 + 330
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


def report(table, sha):
    """Pashan's table, as text."""
    return "\n".join(["The weather table of rule W: do the values make sense? Written by weather_quality.py.",
                      f"data/weather_gfs_pashan.csv, sha256 {sha}", heading(table, "Pashan"), "", *checks(table)])


def heading(table, place):
    return (f"{len(table)} hours, {table.index.min():%Y-%m-%d %H:%M} to {table.index.max():%Y-%m-%d %H:%M} UTC, "
            f"model GFS, {place}")


def not_there(table):
    return len(pd.date_range(table.index.min(), table.index.max(), freq="h").difference(table.index))


def checks(table):
    """The checks A to G of one table, as lines of text."""
    lines = ["== A. Empty values, hours twice, hours not there",
             f"empty values {int(table.isna().sum().sum())}, hours twice {int(table.index.duplicated().sum())}, "
             f"hours not there {not_there(table)}"]
    for day in weather.DAYS:
        values = one_day(table, day)
        hours, odd = by_hour(values), impossible(values)
        eight = weather.eight(table, day)
        lines += ["", f"== previous_day{day}: B. Ranges of the eight columns",
                  eight.describe().loc[["min", "mean", "max", "std"]].T.round(2).to_string(),
                  "", f"== previous_day{day}: C. The clock. Hottest hour of the day on average "
                  f"{hours.idxmax():02d}:00 UTC = {in_india(hours.idxmax())} in India, coldest "
                  f"{hours.idxmin():02d}:00 UTC = {in_india(hours.idxmin())}",
                  "", f"== previous_day{day}: D. Stuck stretches: the longest run of hours without any change",
                  f"all variables but rain together: {longest_still(values.drop(columns='precipitation'))}"]
        lines += [f"{name}: {longest_still(values[name])}" for name in values if name not in CAN_STAND_STILL]
        lines += ["", f"== previous_day{day}: E. Impossible values: {len(odd)}"]
        if len(odd):
            lines.append(odd.assign(hour_utc=odd["hour_utc"].dt.strftime("%Y-%m-%d %H:%M")).to_string(index=False))
    values = one_day(table, 1)
    months = values.groupby(values.index.strftime("%Y-%m"))
    monthly = pd.DataFrame({"hours": months.size(), "mean temperature": months["temperature_2m"].mean(),
                            "rain, sum in mm": months["precipitation"].sum(),
                            "mean humidity": months["relative_humidity_2m"].mean(),
                            "mean wind speed": months["wind_speed_10m"].mean()})
    same = (table["temperature_2m_previous_day1"] == table["temperature_2m_previous_day2"]).mean()
    lines += ["", "== F. By month (UTC), previous_day1", monthly.round(1).rename_axis("month").to_string(),
              "", "== G. Are the two fields two different forecasts?",
              f"share of hours with the same temperature in previous_day1 and previous_day2: {same:.3f}", ""]
    return lines


# ----------------------------------------------------------------------------- the eight stations
def summary_row(name, table):
    """The main numbers of one table, for the overview: the same checks as below, made short."""
    one = one_day(table, 1)
    return {"station": name, "hours": len(table), "empty values": int(table.isna().sum().sum()),
            "hours twice": int(table.index.duplicated().sum()), "hours not there": not_there(table),
            **{f"impossible, day{day}": len(impossible(one_day(table, day))) for day in weather.DAYS},
            "hottest hour (UTC)": f"{by_hour(one).idxmax():02d}:00",
            "longest still, all but rain (h)": longest_still(one.drop(columns="precipitation")),
            "same temperature in both fields": round(float(
                (table["temperature_2m_previous_day1"] == table["temperature_2m_previous_day2"]).mean()), 3)}


def stations_report(tables):
    """{sensor: (name, table, sha256)} -> text: an overview, then every table with Pashan's checks."""
    overview = pd.DataFrame([summary_row(name, table) for name, table, _ in tables.values()]).set_index("station")
    lines = ["The weather tables of the eight stations (rule S): do the values make sense? Written once by",
             "weather_quality.py --stations, with the checks of results/weather_quality.txt for Pashan. Nothing is edited",
             "or removed: rule S uses the values as they came.", "", "== Overview (previous_day1 where one field is meant)",
             overview.to_string(), ""]
    for sensor, (name, table, sha) in tables.items():
        lines += [f"######## {name} ({sensor})", f"data/weather_gfs_{sensor}.csv, sha256 {sha}", heading(table, name), "",
                  *checks(table)]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Do the weather values make sense? Changes nothing.")
    parser.add_argument("--stations", action="store_true",
                        help="the eight stations' tables -> results/station_weather_quality.txt, once")
    if not parser.parse_args(argv).stations:
        text = report(weather.load(), weather.fingerprint(weather.TABLE))
        RESULT.write_text(text, encoding="utf-8")
        print(text)
        return 0
    if STATION_RESULT.exists():
        print(f"{STATION_RESULT.name} is there already. It is written once.")
        return 1
    tables = {}
    for sensor, name in STATIONS.items():
        path = station_weather.table_of(sensor)
        try:
            sha = frozen.check(path)                     # the frozen table, or nothing
        except frozen.NotFrozen as problem:
            print(f"stopped: {problem}")
            return 1
        tables[sensor] = (name, weather.load(path), sha)
    text = stations_report(tables)
    with STATION_RESULT.open("x", encoding="utf-8") as f:
        f.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
