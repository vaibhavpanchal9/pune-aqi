"""Do the weather values of rule W make sense? Reads the weather table, changes nothing.

    python weather_quality.py        # -> results/weather_quality.txt

The same idea as quality_report.py for PM2.5: every statement about the weather data points at a number
printed here. It looks for empty and impossible values, a clock that is off (the hottest hour of the day),
and stretches where the values do not move. Nothing is edited or removed: rule W uses the values as they came.
No PM2.5 is involved.
"""

import sys
from pathlib import Path

import pandas as pd

import weather

RESULT = Path(__file__).resolve().parent / "results" / "weather_quality.txt"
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
    lines = ["The weather table of rule W: do the values make sense? Written by weather_quality.py.",
             f"data/weather_gfs_pashan.csv, sha256 {sha}",
             f"{len(table)} hours, {table.index.min():%Y-%m-%d %H:%M} to {table.index.max():%Y-%m-%d %H:%M} UTC, "
             "model GFS, Pashan", "",
             "== A. Empty values, hours twice, hours not there",
             f"empty values {int(table.isna().sum().sum())}, hours twice {int(table.index.duplicated().sum())}, "
             f"hours not there {len(pd.date_range(table.index.min(), table.index.max(), freq='h').difference(table.index))}"]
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
    return "\n".join(lines)


def main():
    text = report(weather.load(), weather.fingerprint(weather.TABLE))
    RESULT.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
