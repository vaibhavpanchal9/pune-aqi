"""The weather the hourly job will read: is previous_day1, read live, close enough to the archive?

    python -m aqi.rule_w.weather_live_field          # measures nothing: it names the files it would read
    python -m aqi.rule_w.weather_live_field --run    # once: results/weather_live_field.txt

The live check (weather_live_compare.py) compared the latest forecast in each snapshot with the archive's
final previous_day1. The hourly job will not read the latest forecast. It reads previous_day1 (decisions,
2026-12-18 (15)), and in a few snapshots the two are not the same. So this script makes the live check's
measurement again for the field the job reads: previous_day1 as it was in each snapshot, against the
archive's final previous_day1, with the live check's own code and its own limits. The rule is in
docs/decisions.md, 2026-12-21 (1).

It asks nothing from the internet. It reads only frozen files and stops if one of them is not the frozen
file, or if the same code does not give the live check's own numbers again. It never overwrites its result.
"""

import argparse
import json
import sys

import pandas as pd

import weather
from aqi import frozen
from aqi.paths import ROOT
from aqi.rule_w import weather_live_compare as check
from dataset import usable

RESULT = ROOT / "results" / "weather_live_field.txt"
FIELD = "_previous_day1"            # the field the live check chose for rule W, and the one the hourly job reads
READS = ("list of the snapshots", "archive's values", "weather table", "feature file, hours only",
         "the live check's result")


class Stop(Exception):
    """A reason not to go on."""


# ----------------------------------------------------------------------------- reading
def tables(name):
    """One snapshot as two tables with the same column names: the latest forecast, and FIELD as it was then."""
    saved = json.loads((check.SNAPSHOTS / name).read_text(encoding="utf-8"))
    return check.forecast_table(saved["latest"]), check.forecast_table(saved["previous"], FIELD)


def as_the_job_reads(used):
    """The same snapshots, with FIELD in the place of the latest forecast."""
    return [s._replace(forecast=tables(s.name)[1]) for s in used]


def recorded(path):
    """The eight ratios that decided the live check, as its result file gives them (three decimals)."""
    found = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 5 and parts[0] in weather.COLUMNS:
            found[parts[0]] = float(parts[3])       # name, mean abs difference, std, 20-22 h, 23-26 h
    if set(found) != set(weather.COLUMNS):
        raise Stop(f"{path.name} does not hold the live check's eight numbers")
    return pd.Series(found)[list(weather.COLUMNS)]


def must_be_the_same(mine, theirs):
    """Given the latest forecast, this code must give the live check's numbers again."""
    off = (mine.round(3) - theirs).abs()
    if off.max() > 1e-9:
        raise Stop(f"the live check's numbers do not come out again: {off.idxmax()} is {mine[off.idxmax()]:.3f} "
                   f"here and {theirs[off.idxmax()]:.3f} in its result")


def chose_the_field(path):
    if f"rule W uses {FIELD[1:]}" not in path.read_text(encoding="utf-8"):
        raise Stop(f"the live check did not choose {FIELD[1:]}: this measurement is for that field only")


# ----------------------------------------------------------------------------- reported, decides nothing
def against_the_latest(used, final):
    """One row per snapshot and deciding hour: in how many of the seven variables FIELD is not the latest
    forecast, and whether each of the two is the archive's final value in that hour."""
    rows = []
    for s in used:
        latest, field = tables(s.name)
        ahead = pd.Series(check.hours_ahead(s.asked_at, latest.index), index=latest.index)
        for hour in ahead[ahead.isin(check.DECIDE)].index:
            rows.append({"snapshot": s.name, "asked_at": s.asked_at,
                         "values": int((latest.loc[hour] != field.loc[hour]).sum()),
                         "latest_is_final": bool((latest.loc[hour] == final.loc[hour]).all()),
                         "field_is_final": bool((field.loc[hour] == final.loc[hour]).all())})
    return pd.DataFrame(rows)


def words_about_the_latest(t):
    differ, same = t[t["values"] > 0], t[t["values"] == 0]
    asked = sorted(differ.drop_duplicates("snapshot")["asked_at"])
    n, n_differ = t["snapshot"].nunique(), differ["snapshot"].nunique()
    only_latest = int((differ["latest_is_final"] & ~differ["field_is_final"]).sum())
    only_field = int((differ["field_is_final"] & ~differ["latest_is_final"]).sum())
    return [
        f"snapshots {n}: the same in every value {n - n_differ}, not the same {n_differ}"
        + (f" (asked {', '.join(f'{a:%d %b %H:%M}' for a in asked)} UTC)" if asked else ""),
        f"hours {len(t)}: not the same {len(differ)}",
        f"values {len(t) * len(check.VARIABLES)}: not the same {int(t['values'].sum())}",
        f"in the {len(differ)} hours that are not the same, the archive's final value is: the latest forecast "
        f"only {only_latest}, {FIELD[1:]} only {only_field}, neither {len(differ) - only_latest - only_field}",
        f"in the {len(same)} hours that are the same, both are the archive's final value in "
        f"{int(same['field_is_final'].sum())}"]


# ----------------------------------------------------------------------------- the result
def report(used, bad, archive, archive_asked_at, spread, live, shas=()):
    """The whole result as text. `live` is the live check's eight ratios, made again by this code."""
    differences, left_out = check.pairs(as_the_job_reads(used), archive, archive_asked_at)
    deciding = check.ratios(differences, spread, check.DECIDE)
    reported = check.ratios(differences, spread, check.REPORT)
    reasons = check.too_much(deciding, len(used), check.missing_hours(used))
    table = pd.DataFrame({"latest forecast 20-22 h (the live check)": live,
                          f"{FIELD[1:]} 20-22 h (decides)": deciding, f"{FIELD[1:]} 23-26 h (reported)": reported})
    table.loc["average of the eight"] = [live.mean(), deciding.mean(), reported.mean()]
    in_set = differences["ahead"].isin(check.DECIDE)
    return "\n".join([
        "The weather the hourly job reads. Rule: docs/decisions.md, 2026-12-21 (1).",
        f"{FIELD[1:]} as it was in each snapshot, against the archive's final {FIELD[1:]} for the same hours",
        f"snapshots used {len(used)} ({used[0].name} to {used[-1].name}), files that could not be used {len(bad)}",
        f"archive asked at {archive_asked_at:%Y-%m-%d %H:%M} UTC",
        *[f"sha256 {sha}  {what}" for sha, what in zip(shas, READS)],
        "given the latest forecast, this code gives the live check's eight numbers again: yes",
        f"hours compared: {int(in_set.sum())} that decide, {int((~in_set).sum())} reported, "
        f"{left_out} reported hours left out (archive not final)",
        "", table.round(3).to_string(), "",
        f"limits, the live check's own: average above {check.LIMIT_MEAN:.2f}, or any one above {check.LIMIT_ONE:.2f}",
        *([f"OUTSIDE THE LIMITS: {r}" for r in reasons] + ["nothing follows from this by itself: it is decided anew"]
          if reasons else [f"inside the limits: the hourly job reads {FIELD[1:]}, as planned"]),
        "", f"== Is {FIELD[1:]} the latest forecast? 20 to 22 hours ahead (reported, decides nothing)",
        *words_about_the_latest(against_the_latest(used, archive)), ""])


def spread_in_training():
    """The standard deviation of each column, taken as the live check takes it."""
    features = pd.read_csv(weather.FROZEN, index_col="ts", parse_dates=["ts"])
    return check.spread_in_training(weather.load(), pd.to_datetime(usable(features).index, utc=True))


def run():
    if RESULT.exists():
        raise Stop(f"{RESULT.name} is already there. The measurement is made once.")
    shas = [frozen.check_folder(check.SNAPSHOTS),
            *(frozen.check(p) for p in (check.ARCHIVE, weather.TABLE, weather.FROZEN, check.RESULT))]
    chose_the_field(check.RESULT)
    saved = json.loads(check.ARCHIVE.read_text(encoding="utf-8"))
    archive_asked_at = pd.Timestamp(saved["asked_at"]).tz_convert("UTC")
    archive = check.forecast_table(saved["answer"], FIELD)
    snapshots, bad = check.read_all(check.SNAPSHOTS)
    used = check.counted(snapshots)
    spread = spread_in_training()
    live = check.ratios(check.pairs(used, archive, archive_asked_at)[0], spread, check.DECIDE)
    must_be_the_same(live, recorded(check.RESULT))
    text = report(used, bad, archive, archive_asked_at, spread, live, shas)
    with RESULT.open("x", encoding="utf-8") as f:
        f.write(text)
    print(text)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="The live check's measurement, for the field the hourly job reads.")
    parser.add_argument("--run", action="store_true", help="make the measurement, once")
    args = parser.parse_args(argv)
    if not args.run:
        print("Nothing is measured without --run. It would read, and only if they are the frozen files:")
        for path, what in zip((check.SNAPSHOTS, check.ARCHIVE, weather.TABLE, weather.FROZEN, check.RESULT), READS):
            print(f"  {path.parent.name}/{path.name}  ({what})")
        return 0
    try:
        return run()
    except (Stop, frozen.NotFrozen, ValueError) as problem:
        print(f"stopped: {problem}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
