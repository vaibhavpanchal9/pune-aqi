"""Rule W: does the weather forecast make the PM2.5 forecast for Pashan better?

    python -m aqi.rule_w.rule_w                 # v2's 21 columns only: must give v1.0's numbers again. Reads no weather
    python -m aqi.rule_w.rule_w --early-rows    # once: which rows of the frozen file use an hour that was saved too early
    python -m aqi.rule_w.rule_w --run           # once, after the live check: results/rule_w.txt and results/rule_w_folds.csv

The rule is in docs/decisions.md: 2026-12-13 (2) (the three conditions), 2026-12-16 (the 16 columns, the
weather model) and 2026-12-18 (7) (details of this script). The same rows, the same six windows, the same
24-hour gap and the same ridge as v2; only the columns differ. The weather goes in only if all three hold:

  1. the mean of the six windows' MAE is at most 8.733;
  2. it is better than v2 in at least 4 of the 6 windows;
  3. it is not worse than v2 in the winter window, the first one.

--run takes no choice from outside. Which weather field it uses is read from results/weather_live_check.txt,
the result of the live check. It stops if that file is not there or not frozen, if a fingerprint differs, if
v1.0's numbers do not come out again first, or if its own result exists already.

The band and the early-saved hours are reported next to the result and decide nothing. No measured value is
written into a result file: OpenAQ names no licence for them.
"""

import argparse
import re
import sys

import pandas as pd

import weather
from aqi import frozen
from aqi.explore.early_hours import SAME, touched
from aqi.modelling.evaluate import evaluate, persistence, predictions
from aqi.modelling.intervals import METHODS, evaluate_intervals
from aqi.modelling.splits import walk_forward
from aqi.modelling.train import make_ridge
from aqi.paths import ROOT
from dataset import feature_columns, usable

RESULTS = ROOT / "results"
LIVE_CHECK = RESULTS / "weather_live_check.txt"
EARLY_ROWS = RESULTS / "rule_w_early_rows.csv"
REPORT, FOLDS = RESULTS / "rule_w.txt", RESULTS / "rule_w_folds.csv"
OPENAQ_NOW = weather.DATA / "early_hours" / "openaq_12238693.csv"      # OpenAQ's values of 16 Dec 2026

MEAN_AT_MOST, BETTER_IN, WINTER = 8.733, 4, 1                          # the rule; window 1 is the winter
BAND_FROM, BAND_TO = 0.77, 0.85                                        # reported, decides nothing
EQUAL = 1e-6


class Stop(Exception):
    """Something is not as the rule needs it. Nothing is written."""


# ----------------------------------------------------------------------------- v2 again
def load_frozen():
    frozen.check(weather.FROZEN)
    f = pd.read_csv(weather.FROZEN, index_col="ts", parse_dates=["ts"])
    f.index = pd.DatetimeIndex(pd.to_datetime(f.index, utc=True))
    return f


def score(f, folds, name):
    """(MAE per window, band per window) of the ridge on all feature columns of `f`."""
    cols = feature_columns(f)
    mae = evaluate(make_ridge(cols), f, folds, name=name)
    band, _ = evaluate_intervals(METHODS["residual_ratio"], f, folds, cols)
    return mae[mae["fold"] != "mean"].set_index("fold"), band[band["fold"] != "mean"].set_index("fold")


def recorded(results=RESULTS):
    """What v1.0 wrote down for the ridge and its band, window by window."""
    mae = pd.read_csv(results / "model_comparison.csv").query("model == 'ridge' and fold != 'mean'")
    band = pd.read_csv(results / "intervals.csv").query("method == 'residual_ratio' and fold != 'mean'")
    return tuple(t.assign(fold=t["fold"].astype(int)).set_index("fold") for t in (mae, band))


def must_be_the_same(mine, theirs):
    """Stop if v2 does not come out as it was recorded: rows, MAE, coverage, width, in every window."""
    for (now, then), columns in zip(zip(mine, theirs), (["n", "mae"], ["n", "coverage", "width"])):
        off = (now[columns].astype(float) - then[columns].astype(float)).abs()
        if list(now.index) != list(then.index) or not (off <= EQUAL).all(axis=None):
            raise Stop(f"v2 does not come out as recorded:\n{now[columns].to_string()}\nrecorded:\n"
                       f"{then[columns].to_string()}")


def v2_again(f):
    rows = usable(f)
    folds = walk_forward(rows.index)
    v2 = score(rows, folds, "v2")
    must_be_the_same(v2, recorded())
    return rows, folds, v2


# ----------------------------------------------------------------------------- the weather
def chosen_day(path):
    """1 or 2: the field that the live check chose. There is no other way to say it."""
    if not path.exists():
        raise Stop(f"{path.name} is not there: the live check comes first")
    found = re.findall(r"^rule W uses previous_day([12])$", path.read_text(encoding="utf-8"), flags=re.M)
    if len(found) != 1:
        raise Stop(f"{path.name} does not say which field rule W uses")
    return int(found[0])


def with_weather(rows, table, day):
    """The same rows with the 16 weather columns next to the old ones. Stops if one value is missing."""
    joined = pd.concat([rows, weather.weather_columns(rows.index, table, day)], axis=1)
    if len(joined) != len(rows) or len(joined.columns) != len(rows.columns) + 16:
        raise Stop("the weather did not join row by row")
    return joined


# ----------------------------------------------------------------------------- the rule
def conditions(v2, new):
    """[(what is asked, what came out, True or False)] for the three conditions. Nothing is rounded."""
    mean, better = new.mean(), int((new < v2).sum())
    return [
        (f"mean MAE at most {MEAN_AT_MOST}", f"{mean:.3f} (v2 {v2.mean():.3f})", bool(mean <= MEAN_AT_MOST)),
        (f"better than v2 in at least {BETTER_IN} of {len(v2)} windows", f"better in {better}", better >= BETTER_IN),
        (f"not worse than v2 in the winter window ({v2[WINTER]:.3f})", f"{new[WINTER]:.3f}",
         bool(new[WINTER] <= v2[WINTER])),
    ]


# ----------------------------------------------------------------------------- the early-saved hours
def early_rows(f, now):
    """The usable rows that use an hour whose value OpenAQ has corrected since, and where they use it."""
    ours = f.loc[~f["was_filled"].astype(bool), "value"].dropna()
    both = ours.to_frame("ours").join(now.rename("now"), how="inner")
    bad = both.index[(both["ours"] - both["now"]).abs() > SAME]
    marks = touched(usable(f).index, bad)
    return marks[marks["any column"]]


def early_table(rows, folds, early, forecasts):
    """MAE in the last window for all its rows, for those with an early-saved hour, and for the others."""
    last = folds[-1][1]
    hit = last.isin(early)
    parts = {"all rows": last, "with an early-saved hour": last[hit], "the others": last[~hit]}
    return pd.DataFrame({part: {"rows": len(at), **{name: (p[at] - rows.loc[at, "y"]).abs().mean()
                                                    for name, p in forecasts.items()}}
                         for part, at in parts.items()}).T.astype({"rows": int})


# ----------------------------------------------------------------------------- the report
def band_words(name, band):
    mean = band["coverage"].mean()
    note = "" if BAND_FROM <= mean <= BAND_TO else f"  OUTSIDE {BAND_FROM} to {BAND_TO}: a problem of its own"
    return (f"{name}: mean coverage {mean:.3f}, worst window {band['coverage'].min():.3f}, "
            f"mean width {band['width'].mean():.1f}{note}")


def report(day, v2, new, same_as_now, asked, early, shas):
    """Everything as text: the good numbers and the bad ones."""
    (v2_mae, v2_band), (new_mae, new_band) = v2, new
    windows = pd.DataFrame({
        "from": v2_mae["test_from"].dt.strftime("%Y-%m-%d"), "to": v2_mae["test_to"].dt.strftime("%Y-%m-%d"),
        "rows": v2_mae["n"], "same as now": same_as_now["mae"], "v2": v2_mae["mae"],
        "with weather": new_mae["mae"], "change %": 100 * (new_mae["mae"] / v2_mae["mae"] - 1),
        "v2 coverage": v2_band["coverage"], "weather coverage": new_band["coverage"]}).rename_axis("window")
    v2_mean, new_mean = v2_mae["mae"].mean(), new_mae["mae"].mean()
    passed = all(ok for *_, ok in asked)
    return "\n".join([
        "Rule W: the weather forecast as an input, Pashan. Rule: docs/decisions.md, 2026-12-13 (2), 2026-12-16,",
        "2026-12-18 (7). Written once by rule_w.py.",
        f"weather field: previous_day{day}, chosen by the live check; model GFS; 21 old columns + 16 weather columns",
        *[f"sha256 {sha}  {name}" for name, sha in shas.items()],
        "v2 came out exactly as recorded in results/model_comparison.csv and results/intervals.csv", "",
        "== MAE and band per window", windows.round(3).to_string(), "",
        f"mean of the windows: same as now {same_as_now['mae'].mean():.3f}, v2 {v2_mean:.3f}, with weather "
        f"{new_mean:.3f} ({100 * (new_mean / v2_mean - 1):+.1f}%)",
        f"mean bias: v2 {v2_mae['bias'].mean():+.3f}, with weather {new_mae['bias'].mean():+.3f}", "",
        "== The three conditions",
        *[f"{'PASS' if ok else 'FAIL'}  {what}: {got}" for what, got, ok in asked],
        f"RULE W: the weather {'GOES IN' if passed else 'DOES NOT GO IN'}", "",
        "== The 80% band (reported, decides nothing)", band_words("v2", v2_band), band_words("with weather", new_band),
        "", "== The early-saved hours in the last window (reported, decides nothing)", early.round(3).to_string(), ""])


# ----------------------------------------------------------------------------- the three commands
def again():
    rows, folds, (mae, band) = v2_again(load_frozen())
    print(f"{len(rows)} usable rows, {len(feature_columns(rows))} columns, {len(folds)} windows")
    print(mae[["n", "mae", "bias"]].join(band[["coverage", "width"]]).round(3).to_string())
    print(f"mean MAE {mae['mae'].mean():.3f}, mean coverage {band['coverage'].mean():.3f}: as recorded in v1.0")
    return 0


def write_early_rows():
    if EARLY_ROWS.exists():
        raise Stop(f"{EARLY_ROWS.name} is already there")
    now = pd.read_csv(OPENAQ_NOW, index_col="ts", parse_dates=["ts"])["now"]
    now.index = pd.to_datetime(now.index, utc=True)
    early = early_rows(load_frozen(), now)
    with EARLY_ROWS.open("x", encoding="utf-8") as f:
        early.to_csv(f, index_label="ts", date_format="%Y-%m-%dT%H:%M:%SZ")
    print(f"{len(early)} rows use an early-saved hour: {early.sum().to_dict()}")
    print(f"written: results/{EARLY_ROWS.name} (hours only, no measured value)")
    return 0


def run():
    if REPORT.exists() or FOLDS.exists():
        raise Stop("rule W has been run. It is run once.")
    day = chosen_day(LIVE_CHECK)                    # stops if the live check has not written its result
    shas = {frozen.name_of(p): frozen.check(p) for p in (LIVE_CHECK, weather.FROZEN, weather.TABLE, EARLY_ROWS)}
    rows, folds, v2 = v2_again(load_frozen())
    more = with_weather(rows, weather.load(), day)
    new = score(more, folds, "with weather")
    same_as_now = evaluate(persistence, rows, folds, name="same as now").query("fold != 'mean'").set_index("fold")
    asked = conditions(v2[0]["mae"], new[0]["mae"])
    forecasts = {"same as now": predictions(persistence, rows, folds),
                 "v2": predictions(make_ridge(feature_columns(rows)), rows, folds),
                 "with weather": predictions(make_ridge(feature_columns(more)), more, folds)}
    early = pd.to_datetime(pd.read_csv(EARLY_ROWS)["ts"], utc=True)
    text = report(day, v2, new, same_as_now, asked, early_table(rows, folds, early, forecasts), shas)

    both = pd.concat([m.drop(columns="model").join(b[["coverage", "width"]]).assign(model=name)
                      for name, (m, b) in (("v2", v2), ("with weather", new))]).reset_index()
    with FOLDS.open("x", encoding="utf-8") as f:
        both[["model", "fold", "n", "mae", "rmse", "bias", "coverage", "width", "test_from", "test_to"]].to_csv(f, index=False)
    with REPORT.open("x", encoding="utf-8") as f:
        f.write(text)
    print(text)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rule W: the weather forecast as an input.")
    step = parser.add_mutually_exclusive_group()
    step.add_argument("--early-rows", action="store_true", help="write down the rows with an early-saved hour, once")
    step.add_argument("--run", action="store_true", help="the test, once, after the live check")
    args = parser.parse_args(argv)
    try:
        return run() if args.run else write_early_rows() if args.early_rows else again()
    except (Stop, frozen.NotFrozen) as problem:
        print(f"stopped: {problem}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
