"""Rule S's feature files: the eight stations from OpenAQ's final values, by the code that made Pashan's.

    python -m aqi.rule_s.station_features --check    # only the check on Pashan
    python -m aqi.rule_s.station_features            # the check, then the eight files and results/station_features.txt, once

One code path. The readings come from an OpenAQ file instead of our table; everything after that is
dataset.from_readings(), the code that made the frozen file: the value policy, the grid, the gap policy, v2's
21 columns and the target. Only the source of the readings changes.

The check comes first. Pashan, built from OpenAQ's values of 16 December and cut to the frozen file's hours,
must give the frozen file again, except in rows that use an hour that was saved early (docs/decisions.md,
2026-12-16 (2)). If any other row differs, it stops and names the rows: no station is built.

A station's file is data/stations/features_<sensor>_frozen_2026-12-18.csv. Its readings end at 12 Nov 23:30 UTC
like Pashan's, and its six windows are cut with Pashan's last usable row, 11 Nov 23:30 UTC, as their end: the
same weeks for every station. A file that is there is never written again. These files hold measured values,
so they stay out of git, like the files they are made from. What is printed and written to
results/station_features.txt is counts only. Nothing is fitted or scored here.
"""

import argparse
import io
import sys

import pandas as pd

import weather
from aqi import frozen
from aqi.explore.early_hours import SAME, touched
from aqi.modelling.splits import walk_forward
from aqi.rule_s.station_hours import LAST, STATIONS
from aqi.rule_s.station_hours import path_of as readings_of
from dataset import from_readings, usable

FOLDER = weather.DATA / "stations"
PASHAN_OPENAQ = weather.DATA / "early_hours" / "openaq_12238693.csv"   # OpenAQ's values of 16 Dec 2026
EARLY_ROWS = weather.DATA.parent / "results" / "rule_w_early_rows.csv"
RESULT = weather.DATA.parent / "results" / "station_features.txt"
END = pd.Timestamp("2026-11-11T23:30Z")       # Pashan's last usable row: the six windows end here
WEEKS = 8                                      # one window, as in splits.walk_forward
AT_LEAST = 2000                                # rule S: scored hours in the six windows together
CLOSE = 1e-9                                   # closer than this, two numbers are the same number


class Stop(Exception):
    """The check failed, or a file is not as it must be. Nothing is written."""


def path_of(sensor):
    return FOLDER / f"features_{sensor}_frozen_2026-12-18.csv"


# ----------------------------------------------------------------------------- reading
def read_openaq(path, column="value"):
    """An OpenAQ file as raw readings, in the form dataset.load_readings() gives them."""
    t = pd.read_csv(path, index_col="ts")
    index = pd.to_datetime(t.index, utc=True).rename(None)
    s = pd.Series(t[column].astype(float).to_numpy(), index=index, name="value")
    return s[~s.index.duplicated(keep="first")].sort_index()


def read_features(source):
    """A feature file (or text) as a table by UTC hour, the way the frozen file is read."""
    f = pd.read_csv(source, index_col="ts", parse_dates=["ts"])
    f.index = pd.DatetimeIndex(pd.to_datetime(f.index, utc=True))
    return f


def as_written(f):
    """A feature table as it reads back from its file, so it is compared the way the frozen file is."""
    text = io.StringIO()
    f.to_csv(text, index_label="ts")
    text.seek(0)
    return read_features(text)


# ----------------------------------------------------------------------------- the check on Pashan
def early_marks(f, now):
    """For every row of `f`: does it use an hour whose value OpenAQ has corrected since? (rule_w.early_rows
    does the same for the usable rows only.)"""
    ours = f.loc[~f["was_filled"].astype(bool), "value"].dropna()
    both = ours.to_frame("ours").join(now.rename("now"), how="inner")
    bad = both.index[(both["ours"] - both["now"]).abs() > SAME]
    return touched(f.index, bad)["any column"]


def differing(a, b):
    """{hour: [columns]} where the tables differ by more than CLOSE. A missing value equals a missing value."""
    if not a.index.equals(b.index) or list(a.columns) != list(b.columns):
        raise Stop("the table built again does not have the frozen file's hours and columns")
    x, y = a.astype(float), b.astype(float)
    off = ~((x - y).abs().le(CLOSE) | (x.isna() & y.isna()))
    return {t: list(off.columns[row]) for t, row in zip(off.index, off.to_numpy()) if row.any()}


def check_pashan():
    """Pashan from OpenAQ's values of 16 Dec must give the frozen file again, except in rows that use an
    early-saved hour. Returns the counts. Raises Stop, naming the rows, if any other row differs."""
    frozen.check(weather.FROZEN)
    frozen.check(PASHAN_OPENAQ)
    frozen.check(EARLY_ROWS)
    old = read_features(weather.FROZEN)
    now = read_openaq(PASHAN_OPENAQ, column="now")
    new, _ = from_readings(now[(now.index >= old.index.min()) & (now.index <= old.index.max())])
    diff = differing(as_written(new), old)
    early = early_marks(old, now)

    usable_early = [t for t in usable(old).index if early[t]]
    if usable_early != list(pd.to_datetime(pd.read_csv(EARLY_ROWS)["ts"], utc=True)):
        raise Stop("the usable rows with an early-saved hour are not the frozen list")
    others = {t: columns for t, columns in diff.items() if not early[t]}
    if others:
        shown = [f"  {t:%Y-%m-%d %H:%M} UTC  {', '.join(columns)}" for t, columns in list(others.items())[:50]]
        raise Stop(f"{len(others)} rows differ that use no early-saved hour (first 50):\n" + "\n".join(shown))
    usable_rows = set(usable(old).index)
    return {"rows": len(old), "same": len(old) - len(diff), "differ": len(diff),
            "usable differ": sum(t in usable_rows for t in diff), "early": int(early.sum()),
            "usable early": len(usable_early)}


# ----------------------------------------------------------------------------- the stations
def build_station(sensor):
    """A station's feature table and counts, from its OpenAQ file (which must be the frozen one)."""
    frozen.check(readings_of(sensor))
    f, counts = from_readings(read_openaq(readings_of(sensor)))
    if f.index.max() != LAST:
        raise Stop(f"{STATIONS[sensor]}: the readings end at {f.index.max()}, not at {LAST} like Pashan's")
    return f, counts


def window_bounds(end=END):
    """(start, end] of the six windows, oldest first, as splits.walk_forward cuts them."""
    ends = [end - pd.DateOffset(weeks=WEEKS * k) for k in range(6)]
    return [(e - pd.DateOffset(weeks=WEEKS), e) for e in reversed(ends)]


def scored(f, end=END):
    """Usable rows in each of the six windows, oldest first. The windows end at Pashan's last usable row."""
    return [len(test) for _, test in walk_forward(usable(f).index, end=end)]


def station_row(name, sensor, f, counts=None):
    hours = scored(f)
    return {"station": name, "sensor": sensor, "first hour (UTC)": f"{f.index.min():%Y-%m-%d %H:%M}",
            "grid hours": len(f), "readings": counts["readings"] if counts else "-",
            "removed by value policy": counts["removed_total"] if counts else "-",
            "filled": int(f["was_filled"].astype(bool).sum()), "usable rows": len(usable(f)),
            **{f"w{i}": n for i, n in enumerate(hours, start=1)}, "scored": sum(hours),
            f"at least {AT_LEAST}": "yes" if sum(hours) >= AT_LEAST else "NO"}


# ----------------------------------------------------------------------------- the report
def check_words(check):
    return [f"OpenAQ's values of 16 Dec 2026, cut to the frozen file's {check['rows']} hours and built again:",
            f"  rows the same as in the frozen file      {check['same']}",
            f"  rows that differ                         {check['differ']} (usable {check['usable differ']}), "
            "every one uses an early-saved hour",
            f"  rows that use an early-saved hour        {check['early']} (usable {check['usable early']}, "
            "the frozen list of rule W)"]


def report(check, rows, shas):
    """Everything as text. Counts only, no measured value."""
    table = pd.DataFrame(rows).set_index("station")
    return "\n".join([
        "Rule S's feature files: the eight stations from OpenAQ's final values, built by station_features.py with",
        "dataset.from_readings(), the code that made Pashan's frozen file. Counts only, no measured value.",
        "Rule S: docs/decisions.md, 2026-12-13 (2). Nothing is fitted or scored here.", "",
        "== The check on Pashan", *check_words(check), "",
        "== The stations",
        f"Readings up to {LAST:%d %b %Y %H:%M} UTC. The windows end at {END:%d %b %Y %H:%M} UTC, Pashan's last "
        "usable row, for every station:",
        *[f"  w{i}: after {a:%d %b %Y %H:%M} to {b:%d %b %Y %H:%M} UTC"
          for i, (a, b) in enumerate(window_bounds(), start=1)],
        f"Rule S needs at least {AT_LEAST} scored hours in the six windows together. Pashan's row is its frozen file.",
        "", table.to_string(), "",
        *[f"sha256 {sha}  {name}" for name, sha in shas.items()], ""])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rule S's feature files, from OpenAQ's final values.")
    parser.add_argument("--check", action="store_true", help="only the check on Pashan")
    args = parser.parse_args(argv)
    try:
        check = check_pashan()
        print("\n".join(["The check on Pashan: passed", *check_words(check)]))
        if args.check:
            return 0
        if RESULT.exists() or any(path_of(sensor).exists() for sensor in STATIONS):
            raise Stop("the station files are built already. They are built once.")
        pashan = read_features(weather.FROZEN)
        built = {sensor: build_station(sensor) for sensor in STATIONS}      # all of them before any is written
        rows, shas = [station_row("Pashan (frozen file)", 12238693, pashan)], {}
        for sensor, (f, counts) in built.items():
            if list(f.columns) != list(pashan.columns):
                raise Stop(f"{STATIONS[sensor]}: the columns are not the frozen file's")
            rows.append(station_row(STATIONS[sensor], sensor, as_written(f), counts))
        for sensor, (f, _) in built.items():
            with path_of(sensor).open("x", encoding="utf-8") as out:
                f.to_csv(out, index_label="ts")
            shas[frozen.name_of(path_of(sensor))] = weather.fingerprint(path_of(sensor))
        text = report(check, rows, shas)
        with RESULT.open("x", encoding="utf-8") as out:
            out.write(text)
        print("", text, sep="\n")
        return 0
    except (Stop, frozen.NotFrozen) as problem:
        print(f"stopped: {problem}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
