"""The tables of the README's section on December 2026, written from the result files.

    python -m aqi.tools.readme_tables            # -> results/readme_tables.md
    python -m aqi.tools.readme_tables --check    # change nothing: do that file and the README hold what the results give?

No number in those tables is typed by hand. Every one is read from the results of rule W and rule S
(results/rule_w.txt, results/rule_s.txt, results/rule_s_folds.csv), which are frozen: the script stops if one
of them is not the frozen file. The README holds each table exactly as it is written here, and
tests/test_readme_tables.py fails when the three disagree.

Three tables:
  the weather test     Pashan with and without the weather forecast, window by window (rule W)
  the eight stations   what rule S judged, the mean of the six windows, and each station's result with its reason
  the served station   the same model over all its scored hours together: each window weighted by its hours
"""

import argparse
import re
import sys

import pandas as pd

from aqi import frozen
from aqi.paths import ROOT
from aqi.rule_s import rule_s
from aqi.rule_w import rule_w

TABLES = ROOT / "results" / "readme_tables.md"
README = ROOT / "README.md"
WINDOW = re.compile(r"^(\d)\s+(\d{4}-\d\d-\d\d)\s+(\d{4}-\d\d-\d\d)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+"
                    r"(-?[\d.]+)\s+[\d.]+\s+[\d.]+\s*$", re.M)
MEAN = re.compile(r"^mean of the windows: same as now ([\d.]+), v2 ([\d.]+), with weather ([\d.]+) \(([+-][\d.]+)%\)$", re.M)
VERDICT = re.compile(r"^== (.+) \((\d+)\): (SERVED|NOT SERVED)", re.M)


class Stop(Exception):
    """A result file is not what the tables need. Nothing is written."""


def day(text):
    d = pd.Timestamp(text)
    return f"{d.day} {d:%b %Y}"


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(r) + " |" for r in rows)])


# ----------------------------------------------------------------------------- rule W
def weather_table():
    """Rule W's six windows and their mean, with the numbers as rule W printed them."""
    frozen.check(rule_w.REPORT)
    text = rule_w.REPORT.read_text(encoding="utf-8")
    windows, mean = WINDOW.findall(text), MEAN.findall(text)
    if len(windows) != 6 or len(mean) != 1:
        raise Stop(f"{rule_w.REPORT.name} does not hold six windows and their mean")
    rows = [[f"{n}: {day(start)} to {day(end)}" + (", the winter window" if int(n) == rule_w.WINTER else ""),
             f"{int(hours):,}", same, without, with_weather, f"{float(change):+.1f}%"]
            for n, start, end, hours, same, without, with_weather, change in windows]
    same, without, with_weather, change = mean[0]
    rows.append(["**Mean of the six windows**", "", same, without, with_weather, f"{float(change):+.1f}%"])
    return table(["Window", "Scored hours", "“Same as now”", "Without weather", "With weather", "Change"], rows)


# ----------------------------------------------------------------------------- rule S
def stations():
    """One row of numbers per station, in rule S's order, from rule S's windows. Stops unless each verdict
    and each printed number is the one in rule S's result."""
    frozen.check(rule_s.FOLDS)
    frozen.check(rule_s.REPORT)
    folds = pd.read_csv(rule_s.FOLDS)
    report = rule_s.REPORT.read_text(encoding="utf-8")
    said = {int(sensor): verdict == "SERVED" for _, sensor, verdict in VERDICT.findall(report)}
    out = []
    for sensor, t in folds.groupby("sensor", sort=False):
        hours, same, model = int(t["n"].sum()), t["mae_same_as_now"].mean(), t["mae"].mean()
        average, worst, worst_window = t["coverage"].mean(), t["coverage"].min(), int(t.loc[t["coverage"].idxmin(), "fold"])
        fails = [what for what, ok in (("too few hours", hours >= rule_s.AT_LEAST),
                                       ("the MAE", model <= rule_s.AT_MOST * same),
                                       ("the band's average", average >= rule_s.BAND_MEAN),
                                       ("the band's worst window", worst >= rule_s.BAND_WORST)) if not ok]
        row = {"sensor": int(sensor), "station": t["station"].iloc[0], "hours": hours, "same": same, "model": model,
               "change": 100 * (model / same - 1), "average": average, "worst": worst, "worst_window": worst_window,
               "served": not fails, "fails": fails, "n": t["n"], "folds": t}
        printed = (f"({same:.3f}): {model:.3f} ({row['change']:+.1f}%)",
                   f"{average:.3f} on average, {worst:.3f} in window {worst_window}")
        if said.get(row["sensor"]) != row["served"] or not all(p in report for p in printed):
            raise Stop(f"{row['station']}: the windows in {rule_s.FOLDS.name} do not give what {rule_s.REPORT.name} says")
        out.append(row)
    if len(out) != len(said):
        raise Stop(f"{rule_s.FOLDS.name} and {rule_s.REPORT.name} do not hold the same stations")
    return out


def stations_table(rows):
    """What rule S judged: the mean of the six windows, and the result with its reason."""
    return table(["Station", "Scored hours", "“Same as now”", "Model", "Change", "Band, average", "Band, worst window", "Result"],
                 [[r["station"], f"{r['hours']:,}", f"{r['same']:.3f}", f"{r['model']:.3f}", f"{r['change']:+.1f}%",
                   f"{r['average']:.3f}", f"{r['worst']:.3f} (window {r['worst_window']})",
                   "**passes**" if r["served"] else "fails: " + ", ".join(r["fails"])] for r in rows])


def served_table(rows):
    """The stations that pass, over all their scored hours together: each window weighted by its hours."""
    def over_all_hours(r, column):
        return float((r["folds"][column] * r["n"]).sum() / r["n"].sum())
    out = []
    for r in rows:
        if r["served"]:
            same, model = over_all_hours(r, "mae_same_as_now"), over_all_hours(r, "mae")
            out.append([r["station"], f"{r['hours']:,}", f"{same:.3f}", f"{model:.3f}", f"{100 * (model / same - 1):+.1f}%",
                        f"{over_all_hours(r, 'coverage'):.3f}"])
    return table(["Station", "Scored hours", "“Same as now”", "Model", "Change", "Band"], out)


# ----------------------------------------------------------------------------- the file, and the README
def tables():
    """{title: table}, in the order of the file."""
    rows = stations()
    return {"The weather test at Pashan, window by window": weather_table(),
            "The eight stations as rule S judged them: the mean of the six windows": stations_table(rows),
            "The station that passes, over all its scored hours together": served_table(rows)}


def render():
    """The whole file as text."""
    parts = ["# The tables of the README's section on December 2026", "",
             "Written by `readme_tables.py` from `results/rule_w.txt`, `results/rule_s.txt` and `results/rule_s_folds.csv`.",
             "Do not edit this file: run the script. MAE is in µg/m³; the band is the share of readings inside the 80% band.", ""]
    for title, text in tables().items():
        parts += [f"## {title}", "", text, ""]
    return "\n".join(parts)


def missing_from_readme():
    """The titles of the tables that the README does not hold exactly as they are written here."""
    readme = README.read_text(encoding="utf-8")
    return [title for title, text in tables().items() if text not in readme]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write the tables of the README's section on December 2026.")
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if the file or the README is out of date")
    args = parser.parse_args(argv)
    try:
        built = render()
        if not args.check:
            TABLES.write_text(built, encoding="utf-8")
            print(f"written: results/{TABLES.name}")
        same = TABLES.exists() and TABLES.read_text(encoding="utf-8") == built
        missing = missing_from_readme()
    except (Stop, frozen.NotFrozen) as problem:
        print(f"stopped: {problem}")
        return 1
    print(f"results/{TABLES.name}: " + ("what the result files give" if same else "NOT what the result files give. Run: python -m aqi.tools.readme_tables"))
    print("README.md: " + ("holds every table as written" if not missing else "does NOT hold: " + "; ".join(missing)))
    return 0 if same and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
