"""The weather live check: was what the live job could read close enough to the archive that rule W uses?

    python -m aqi.rule_w.weather_live_compare            # count the snapshots and check that every file can be read
    python -m aqi.rule_w.weather_live_compare --archive  # from Saturday 19 Dec, 19:30 Indian time: save the archive's values
    python -m aqi.rule_w.weather_live_compare --compare  # once, after that: results/weather_live_check.txt

The rule is in docs/decisions.md: 2026-12-16 (what is compared, the limits) and 2026-12-18 (2) (late
snapshots). In short: the normal forecast field in each snapshot against the archive's final previous_day1
for the same hours. 20, 21 and 22 hours ahead decide; 23 to 26 are reported. For each of the eight columns:
the mean absolute difference, divided by that column's standard deviation in the archive over the hours
that the frozen file's usable rows are forecast for.

Counting shows no difference, on purpose: nobody should see a half result and then choose when to stop.
--compare asks nothing from the internet. It reads only saved files, stops if one of them is not the file that
was frozen (frozen.py), and never overwrites its result.
"""

import argparse
import json
import sys
from collections import namedtuple
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import requests

import weather
from aqi import frozen
from aqi.paths import ROOT
from weather_live_check import MODEL, OUT as SNAPSHOTS, VARIABLES

ARCHIVE = ROOT / "data" / "weather_live_check_archive.json"
RESULT = ROOT / "results" / "weather_live_check.txt"

CLOSES = pd.Timestamp("2026-12-19T13:00Z")         # 18:30 Indian time: later snapshots are not used
ARCHIVE_FROM = pd.Timestamp("2026-12-19T14:00Z")   # 8 h after the last run the deciding hours need (06:00 UTC)
PUBLISHED_AFTER = pd.Timedelta("8h")               # GFS was seen to be out 5.5 to 5.9 hours after its start
DECIDE, REPORT = (20, 21, 22), (23, 24, 25, 26)    # hours ahead
LIMIT_MEAN, LIMIT_ONE = 0.10, 0.25
SNAPSHOTS_NEEDED = 36
HOUR = pd.Timedelta("1h")

Snapshot = namedtuple("Snapshot", "name asked_at place forecast")


# ----------------------------------------------------------------------------- reading
def forecast_table(answer, suffix=""):
    """One API answer as a table with a row per hour (UTC). Stops if a value is missing."""
    if answer["utc_offset_seconds"] != 0:
        raise ValueError("the hours are not in UTC")
    table = pd.DataFrame({v: answer["hourly"][v + suffix] for v in VARIABLES}, dtype=float)
    table.index = pd.to_datetime(answer["hourly"]["time"], utc=True)
    if table.empty or table.isna().any(axis=None):
        raise ValueError("a value is missing")
    return table


def place_of(answer):
    return answer["latitude"], answer["longitude"], answer["elevation"]


def read(path):
    """One snapshot. Raises ValueError with the reason if it cannot be used."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved["model"] != MODEL:
            raise ValueError(f"the model is {saved['model']}")
        asked_at = pd.Timestamp(saved["asked_at"]).tz_convert("UTC")
        for day in weather.DAYS:
            forecast_table(saved["previous"], f"_previous_day{day}")
        return Snapshot(path.name, asked_at, place_of(saved["latest"]), forecast_table(saved["latest"]))
    except (KeyError, TypeError) as problem:
        raise ValueError(f"{type(problem).__name__}: {problem}") from problem


def read_all(folder):
    """(snapshots in order of asking, {file name: reason} for those that cannot be used)."""
    good, bad = [], {}
    for path in sorted(folder.glob("*.json")):
        try:
            good.append(read(path))
        except ValueError as problem:
            bad[path.name] = str(problem)
    return sorted(good, key=lambda s: s.asked_at), bad


# ----------------------------------------------------------------------------- counting
def counted(snapshots):
    """The first snapshot of every clock hour (UTC), up to the moment the set closes."""
    first = {}
    for s in sorted(snapshots, key=lambda s: s.asked_at):
        if s.asked_at < CLOSES:
            first.setdefault(s.asked_at.floor("h"), s)
    return list(first.values())


def missing_hours(used):
    """Hours of the day (UTC) in which no snapshot was asked for."""
    return sorted(set(range(24)) - {s.asked_at.hour for s in used})


# ----------------------------------------------------------------------------- comparing
def hours_ahead(asked_at, hours):
    """From the real time of asking, to the nearest whole hour."""
    return np.floor((hours - asked_at) / HOUR + 0.5).astype(int)


def is_final(hours, archive_asked_at):
    """Was the newest run that started at least 24 hours before the hour surely out when we asked?"""
    return (hours - 24 * HOUR).floor("6h") + PUBLISHED_AFTER <= archive_asked_at


def eight(table):
    """The eight columns of rule W, from a table with the plain variable names."""
    return weather.eight(table.add_suffix("_previous_day1"), 1)


def pairs(used, archive, archive_asked_at):
    """Absolute differences, one row per snapshot and hour 20 to 26 ahead. Also the number of hours left
    out because their archive value was not final. A deciding hour is never left out: then it stops."""
    truth, parts, left_out = eight(archive), [], 0
    for s in used:
        forecast = eight(s.forecast)
        ahead = pd.Series(hours_ahead(s.asked_at, forecast.index), index=forecast.index)
        ahead = ahead[ahead.isin(DECIDE + REPORT)]
        if set(ahead) != set(DECIDE + REPORT):
            raise ValueError(f"{s.name}: the hours 20 to 26 ahead are not all there")
        final = is_final(ahead.index, archive_asked_at) & ahead.index.isin(truth.index)
        if ahead[~final].isin(DECIDE).any():
            raise ValueError(f"{s.name}: the archive has no final value yet for an hour that decides")
        left_out += int((~final).sum())
        ahead = ahead[final]
        difference = (forecast.loc[ahead.index] - truth.loc[ahead.index]).abs()
        parts.append(difference.assign(ahead=ahead, snapshot=s.name))
    return pd.concat(parts), left_out


def ratios(differences, spread, hours):
    """Mean absolute difference per column, divided by the column's standard deviation."""
    chosen = differences[differences["ahead"].isin(hours)]
    return chosen[list(weather.COLUMNS)].mean() / spread


def too_much(deciding, n_snapshots, missing):
    """The reasons why it is too much. An empty list means: rule W uses previous_day1."""
    reasons = []
    if deciding.mean() > LIMIT_MEAN:
        reasons.append(f"the average of the eight, {deciding.mean():.3f}, is above {LIMIT_MEAN:.2f}")
    reasons += [f"{name}, {value:.3f}, is above {LIMIT_ONE:.2f}"
                for name, value in deciding.items() if value > LIMIT_ONE]
    if n_snapshots < SNAPSHOTS_NEEDED:
        reasons.append(f"{n_snapshots} clock hours have a snapshot, {SNAPSHOTS_NEEDED} are needed")
    if missing:
        reasons.append(f"no snapshot in these hours of the day (UTC): {missing}")
    return reasons


def spread_in_training(table, rows):
    """Standard deviation of each column over the hours the rows are forecast for (previous_day1)."""
    hours = pd.DatetimeIndex(rows) + weather.HORIZON + weather.HALF_HOUR
    return weather.eight(table, 1).loc[hours].std()


# ----------------------------------------------------------------------------- the three commands
def count():
    snapshots, bad = read_all(SNAPSHOTS)
    used = counted(snapshots)
    missing = missing_hours(used)
    print(f"files                        : {len(snapshots) + len(bad)}")
    print(f"can be read and are complete : {len(snapshots)}")
    for name, reason in bad.items():
        print(f"  CANNOT BE USED {name}: {reason}")
    print(f"places                       : {len({s.place for s in snapshots})} (must be 1)")
    print(f"clock hours with a snapshot  : {len(used)} of {SNAPSHOTS_NEEDED} needed")
    print(f"hours of the day missing, UTC: {missing or 'none'}")
    if used:
        print(f"first and last asked         : {used[0].asked_at:%d %b %H:%M} and {used[-1].asked_at:%d %b %H:%M} UTC")
    return 1 if bad else 0


def save_archive(now=None):
    """Ask once for the archive's values for every hour the snapshots need. Only after ARCHIVE_FROM."""
    now = now or datetime.now(timezone.utc)
    if now < ARCHIVE_FROM:
        print(f"not before {ARCHIVE_FROM:%d %b %H:%M} UTC: the archive's values are not final yet")
        return 1
    used = counted(read_all(SNAPSHOTS)[0])
    if not used:
        print("there are no snapshots")
        return 1
    first, last = used[0].asked_at + 19 * HOUR, used[-1].asked_at + 27 * HOUR
    try:
        answer = weather.ask(first.date(), last.date())
    except requests.RequestException as problem:
        print(f"stopped: {type(problem).__name__}. Nothing saved; run it again later.")
        return 1
    with ARCHIVE.open("x", encoding="utf-8") as f:
        json.dump({"asked_at": now.isoformat(), "model": MODEL, "answer": answer}, f)
    print(f"saved {ARCHIVE.name}, sha256 {weather.fingerprint(ARCHIVE)}")
    return 0


def report(used, bad, archive, archive_asked_at, spread, shas=()):
    """The whole result as text."""
    differences, left_out = pairs(used, archive, archive_asked_at)
    deciding, reported = ratios(differences, spread, DECIDE), ratios(differences, spread, REPORT)
    missing = missing_hours(used)
    reasons = too_much(deciding, len(used), missing)
    table = pd.DataFrame({
        "mean abs difference": differences[differences["ahead"].isin(DECIDE)][list(weather.COLUMNS)].mean(),
        "std in training": spread, "20-22 h (decides)": deciding, "23-26 h (reported)": reported})
    table.loc["average of the eight", ["20-22 h (decides)", "23-26 h (reported)"]] = [deciding.mean(), reported.mean()]
    in_set = differences["ahead"].isin(DECIDE)
    return "\n".join([
        "The weather live check. Rule: docs/decisions.md, 2026-12-16 and 2026-12-18 (2).",
        f"snapshots used {len(used)} ({used[0].name} to {used[-1].name}), files that could not be used {len(bad)}",
        f"hours of the day without a snapshot (UTC): {missing or 'none'}",
        f"archive asked at {archive_asked_at:%Y-%m-%d %H:%M} UTC",
        *[f"sha256 {sha}  {what}" for sha, what in zip(shas, ("list of the snapshots", "archive's values",
                                                             "weather table", "feature file, hours only"))],
        f"hours compared: {int(in_set.sum())} that decide, {int((~in_set).sum())} reported, "
        f"{left_out} reported hours left out (archive not final)",
        "", table.round(3).to_string(na_rep=""), "",
        f"limits: average above {LIMIT_MEAN:.2f}, or any one above {LIMIT_ONE:.2f}, or fewer than "
        f"{SNAPSHOTS_NEEDED} snapshots, or an hour of the day missing",
        *([f"TOO MUCH: {r}" for r in reasons] or ["not too much"]),
        f"rule W uses previous_day{2 if reasons else 1}", ""])


def compare():
    if RESULT.exists():
        print(f"{RESULT.name} is already there. The comparison is made once.")
        return 1
    if not ARCHIVE.exists():
        print("the archive's values are not saved yet: --archive comes first")
        return 1
    try:
        shas = [frozen.check_folder(SNAPSHOTS), *(frozen.check(p) for p in (ARCHIVE, weather.TABLE, weather.FROZEN))]
    except frozen.NotFrozen as problem:
        print(f"stopped: {problem}")
        return 1
    saved = json.loads(ARCHIVE.read_text(encoding="utf-8"))
    archive_asked_at = pd.Timestamp(saved["asked_at"]).tz_convert("UTC")
    if archive_asked_at < ARCHIVE_FROM:
        print("the archive's values were asked for too early")
        return 1
    snapshots, bad = read_all(SNAPSHOTS)
    used = counted(snapshots)
    if {s.place for s in used} != {place_of(saved["answer"])}:
        print("the snapshots and the archive are not for the same place")
        return 1

    from dataset import usable
    features = pd.read_csv(weather.FROZEN, index_col="ts", parse_dates=["ts"])
    spread = spread_in_training(weather.load(), pd.to_datetime(usable(features).index, utc=True))
    text = report(used, bad, forecast_table(saved["answer"], "_previous_day1"), archive_asked_at, spread, shas)
    with RESULT.open("x", encoding="utf-8") as f:
        f.write(text)
    print(text)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="The weather live check: count, save the archive, compare once.")
    step = parser.add_mutually_exclusive_group()
    step.add_argument("--archive", action="store_true", help="save the archive's final values, once")
    step.add_argument("--compare", action="store_true", help="the comparison, once")
    args = parser.parse_args(argv)
    return save_archive() if args.archive else compare() if args.compare else count()


if __name__ == "__main__":
    sys.exit(main())
