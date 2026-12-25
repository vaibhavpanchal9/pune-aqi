"""Rule S: which of the eight new stations are good enough to be served?

    python -m aqi.rule_s.rule_s          # Pashan's frozen file through rule S's code, v2's columns: v1.0's numbers again
    python -m aqi.rule_s.rule_s --run    # once, after rule W: results/rule_s.txt and results/rule_s_folds.csv

The rule is in docs/decisions.md: 2026-12-13 (2) (the three conditions) and 2026-12-18 (13) (its details).
Every station: its frozen feature file, Pashan's six windows with the 24-hour gap, rule W's recipe (ridge,
standardised, alpha 1.0), a model of its own. A station is served only if all three hold:

  1. at least 2,000 scored hours in the six windows together;
  2. the mean of the six windows' MAE is at most 0.97 times that of "same as now";
  3. the 80% band holds at least 0.75 of the readings on average, and at least 0.60 in its worst window.

--run takes no choice from outside. Whether the weather goes in, and which field, are read from rule W's result,
results/rule_w.txt. It stops if that file is not there or not frozen, if a fingerprint differs, if v1.0's numbers
do not come out again first, or if its own result exists already. No measured value is written into a result file.
"""

import argparse
import re
import sys

import pandas as pd

import weather
from aqi import frozen
from aqi.modelling.evaluate import evaluate, persistence
from aqi.modelling.splits import walk_forward
from aqi.paths import ROOT
from aqi.rule_s import station_features, station_weather
from aqi.rule_s.station_hours import STATIONS
from aqi.rule_w import rule_w
from dataset import usable

RESULTS = ROOT / "results"
RULE_W = RESULTS / "rule_w.txt"
REPORT, FOLDS = RESULTS / "rule_s.txt", RESULTS / "rule_s_folds.csv"

AT_LEAST = 2000                       # condition 1: scored hours in the six windows together
AT_MOST = 0.97                        # condition 2: the model's mean MAE at most 0.97 times that of "same as now"
BAND_MEAN, BAND_WORST = 0.75, 0.60    # condition 3: coverage of the 80% band, on average and in the worst window


class Stop(Exception):
    """Something is not as the rule needs it. Nothing is written."""


# ----------------------------------------------------------------------------- what rule W decided
def rule_w_says(path):
    """(the weather goes in, its field), read from rule W's result. There is no other way to say it."""
    if not path.exists():
        raise Stop(f"{path.name} is not there: rule W comes first")
    text = path.read_text(encoding="utf-8")
    verdict = re.findall(r"^RULE W: the weather (GOES IN|DOES NOT GO IN)$", text, flags=re.M)
    field = re.findall(r"^weather field: previous_day([12]), ", text, flags=re.M)
    if len(verdict) != 1 or len(field) != 1:
        raise Stop(f"{path.name} does not say clearly whether the weather goes in, and in which field")
    return verdict[0] == "GOES IN", int(field[0])


# ----------------------------------------------------------------------------- one station: the code Pashan goes through
def evaluate_station(rows, end=station_features.END):
    """(the model, "same as now", the band), each one row per window. The windows end at Pashan's last usable
    row, so they are the same weeks for every station."""
    folds = walk_forward(rows.index, end=end)
    model, band = rule_w.score(rows, folds, "model")
    same = evaluate(persistence, rows, folds, name="same as now")
    return model, same[same["fold"] != "mean"].set_index("fold"), band


def station_rows(sensor, day):
    """The station's usable rows from its feature file, with the 16 weather columns of field `day` unless None."""
    rows = usable(station_features.read_features(station_features.path_of(sensor)))
    if day is None:
        return rows
    return rule_w.with_weather(rows, weather.load(station_weather.table_of(sensor)), day)


def conditions(model, same, band):
    """[(what is asked, what came out, True or False)] for the three conditions. Nothing is rounded."""
    hours = int(model["n"].sum())
    mean, base = model["mae"].mean(), same["mae"].mean()
    average, worst = band["coverage"].mean(), band["coverage"].min()
    return [
        (f"at least {AT_LEAST} scored hours", f"{hours}", hours >= AT_LEAST),
        (f"mean MAE at least 3% below same as now ({base:.3f})", f"{mean:.3f} ({100 * (mean / base - 1):+.1f}%)",
         bool(mean <= AT_MOST * base)),
        (f"band: at least {BAND_MEAN} on average and {BAND_WORST} in the worst window",
         f"{average:.3f} on average, {worst:.3f} in window {band['coverage'].idxmin()}",
         bool(average >= BAND_MEAN and worst >= BAND_WORST)),
    ]


# ----------------------------------------------------------------------------- v1.0 again
def recorded(results=None):
    """What v1.0 wrote down, window by window: the ridge, "same as now" and the band."""
    results = results or RESULTS
    models = pd.read_csv(results / "model_comparison.csv")
    band = pd.read_csv(results / "intervals.csv").query("method == 'residual_ratio'")

    def by_window(t):
        t = t[t["fold"] != "mean"]
        return t.assign(fold=t["fold"].astype(int)).set_index("fold")
    return by_window(models[models["model"] == "ridge"]), by_window(models[models["model"] == "persistence"]), by_window(band)


def must_match(what, mine, theirs, columns):
    off = (mine[columns].astype(float) - theirs[columns].astype(float)).abs()
    if list(mine.index) != list(theirs.index) or not (off <= rule_w.EQUAL).all(axis=None):
        raise Stop(f"{what} does not come out as recorded in v1.0:\n{mine[columns].to_string()}\n"
                   f"recorded:\n{theirs[columns].to_string()}")


def v1_again():
    """Pashan's frozen file through evaluate_station(), with v2's columns: v1.0's numbers in every window, or Stop."""
    model, same, band = evaluate_station(usable(rule_w.load_frozen()))
    ridge, same_then, band_then = recorded()
    must_match("the ridge", model, ridge, ["n", "mae"])
    must_match('"same as now"', same, same_then, ["n", "mae"])
    must_match("the band", band, band_then, ["n", "coverage", "width"])
    return model, same, band


# ----------------------------------------------------------------------------- the result
def station_words(name, sensor, model, same, band):
    """(lines of text, served or not) for one station: every window, every condition, and the reasons."""
    asked = conditions(model, same, band)
    served = all(ok for *_, ok in asked)
    failed = "; ".join(what for what, _, ok in asked if not ok)
    windows = pd.DataFrame({
        "from": model["test_from"].dt.strftime("%Y-%m-%d"), "to": model["test_to"].dt.strftime("%Y-%m-%d"),
        "rows": model["n"], "same as now": same["mae"], "model": model["mae"],
        "change %": 100 * (model["mae"] / same["mae"] - 1), "coverage": band["coverage"],
        "width": band["width"]}).rename_axis("window")
    return [f"== {name} ({sensor}): " + ("SERVED" if served else f"NOT SERVED. It fails: {failed}"),
            windows.round(3).to_string(),
            *[f"{'PASS' if ok else 'FAIL'}  {what}: {got}" for what, got, ok in asked],
            f"mean bias {model['bias'].mean():+.3f}", ""], served


def report(goes_in, day, results, shas):
    """Everything as text: every station, served or not, with its numbers."""
    blocks = {sensor: station_words(STATIONS[sensor], sensor, *scores) for sensor, scores in results.items()}
    served = [STATIONS[sensor] for sensor, (_, ok) in blocks.items() if ok]
    weather_words = f"goes in, field previous_day{day}" if goes_in else "does not go in"
    return "\n".join([
        "Rule S: which of the eight new stations are served. Rule: docs/decisions.md, 2026-12-13 (2) and",
        "2026-12-18 (13). Written once by rule_s.py.",
        f"weather: {weather_words}, as rule W decided in results/rule_w.txt",
        *[f"sha256 {sha}  {name}" for name, sha in shas.items()],
        'v1.0 came out again first: Pashan\'s ridge, "same as now" and band, as recorded, in every window', "",
        f"SERVED: {len(served)} of {len(blocks)}: {', '.join(served) or 'none'}", "",
        *[line for lines, _ in blocks.values() for line in lines]])


def folds_table(results):
    """One row per station and window. Errors and coverage only: no measured value."""
    return pd.concat([pd.DataFrame({
        "station": STATIONS[sensor], "sensor": sensor, "fold": model.index, "n": model["n"].to_numpy(),
        "mae": model["mae"].to_numpy(), "mae_same_as_now": same["mae"].to_numpy(), "rmse": model["rmse"].to_numpy(),
        "bias": model["bias"].to_numpy(), "coverage": band["coverage"].to_numpy(), "width": band["width"].to_numpy(),
        "test_from": model["test_from"].to_numpy(), "test_to": model["test_to"].to_numpy()})
        for sensor, (model, same, band) in results.items()], ignore_index=True)


# ----------------------------------------------------------------------------- the two commands
def again():
    model, same, band = v1_again()
    windows = pd.DataFrame({"rows": model["n"], "same as now": same["mae"], "ridge": model["mae"],
                            "coverage": band["coverage"], "width": band["width"]}).rename_axis("window")
    print(windows.round(3).to_string())
    print(f"mean MAE {model['mae'].mean():.3f}, same as now {same['mae'].mean():.3f}, mean coverage "
          f"{band['coverage'].mean():.3f}: as recorded in v1.0")
    return 0


def run():
    if REPORT.exists() or FOLDS.exists():
        raise Stop("rule S has been run. It is run once.")
    goes_in, day = rule_w_says(RULE_W)                    # stops if rule W has not written its result
    shas = {frozen.name_of(RULE_W): frozen.check(RULE_W)}   # and if that result is not frozen
    files = [weather.FROZEN, *(station_features.path_of(sensor) for sensor in STATIONS)]
    if goes_in:
        files += [station_weather.table_of(sensor) for sensor in STATIONS]
    shas.update({frozen.name_of(path): frozen.check(path) for path in files})
    v1_again()
    results = {sensor: evaluate_station(station_rows(sensor, day if goes_in else None)) for sensor in STATIONS}
    text = report(goes_in, day, results, shas)
    table = folds_table(results)
    with FOLDS.open("x", encoding="utf-8") as f:
        table.to_csv(f, index=False)
    with REPORT.open("x", encoding="utf-8") as f:
        f.write(text)
    print(text)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rule S: which of the eight new stations are served.")
    parser.add_argument("--run", action="store_true", help="the test, once, after rule W")
    args = parser.parse_args(argv)
    try:
        return run() if args.run else again()
    except (Stop, rule_w.Stop, frozen.NotFrozen, ValueError) as problem:
        print(f"stopped: {problem}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
