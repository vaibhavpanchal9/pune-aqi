"""Step 10 (1/3). Fit the product model ONCE and save it as numbers, not as a pickle.

    python -m aqi.modelling.tiers                           # first: evaluates the tiers -> results/tier_comparison.csv
    python -m aqi.modelling.fit_model                       # reads data/features_12238693.csv -> models/v2.json
    python -m aqi.modelling.fit_model --version v3 --sensor 12236443
    python -m aqi.modelling.fit_model --again               # v2 fitted again from the frozen file must equal models/v2.json
    python -m aqi.modelling.fit_model --station 12236457    # a station that rule S serves -> models/v3_12236457.json

What it fits is what was evaluated, refitted on every row each tier can use:

  point   ridge(alpha=1) on standardised features (train.py: make_ridge), once per tier (tiers.py):
          full (every feature), day (no lag beyond 24 h), short (no lag beyond 3 h)
  band    the residual-ratio 80% band (intervals.py: residual_band with ratio=True), per tier: the point
          model is fitted on everything except the last 8 weeks, its RELATIVE errors on those 8 weeks
          give the 10th and 90th percentile ratios lo_q and hi_q. Then the point model is refitted on all rows.

Why JSON and not joblib/pickle: StandardScaler + Ridge is a mean vector, a scale vector, a coefficient
vector and one intercept. Saved as JSON the model is readable, diffable in git, and needs only numpy to
run (forecast.py). A pickle needs the same scikit-learn version wherever it is loaded and executes code
on load. tests/test_forecast.py checks the JSON reproduces scikit-learn's predictions to 1e-8 and that
forecast.py's band equals intervals.py's band.

The file also records where every number came from: rows and dates each tier was trained on, the
calibration rows, the walk-forward figures read from results/tier_comparison.csv, library versions,
the git commit. Version 1 (models/v1.json, 9 Nov) was the full tier alone and stays in the repository.

--station fits the model of a new station (docs/decisions.md, 2026-12-21 (5)): v2's recipe from the station's
frozen file, the full tier alone because rule S tested no other, and the weather only if rule W let it in. It
takes no choice from outside: rule W's and rule S's frozen results say what is fitted, and for whom.
"""

import argparse
import json
import platform
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import weather
from aqi import frozen
from aqi.modelling.baselines import load_features
from aqi.modelling.intervals import ALPHA, CAL_WEEKS, split_calibration
from aqi.rule_s import rule_s, station_features, station_weather
from dataset import PRIMARY, HORIZON, feature_columns
from modelfile import DEFAULT_MODEL, load_model
from weather_live_check import LATITUDE, LONGITUDE

TARGET = "y"
RIDGE_ALPHA = 1.0             # the same alpha as train.py's make_ridge
STATION_VERSION = "v3"        # a new station's model: v2's recipe for that station (2026-12-18 (15))
STATION_TIERS = ("full",)     # rule S tested the full tier only, so a station gets no other (2026-12-21 (5))


def fit_pipeline(train, cols):
    """The Step 8 ridge: standardise, then Ridge(alpha=1). Returns the fitted scikit-learn pipeline."""
    model = make_pipeline(StandardScaler(), Ridge(alpha=RIDGE_ALPHA))
    model.fit(train[cols], train[TARGET])
    return model


def ratio_quantiles(train, cols, alpha=ALPHA):
    """(lo_q, hi_q, n_calibration): the Step 9 residual-ratio band, measured on the last CAL_WEEKS of train."""
    fit, cal = split_calibration(train)
    if len(fit) < 24 * 30:
        raise ValueError(f"only {len(fit)} rows left to fit on after holding out {CAL_WEEKS} weeks "
                         f"for calibration; the training window is too short")
    cal_pred = pd.Series(fit_pipeline(fit, cols).predict(cal[cols]), index=cal.index)
    ratio = (cal[TARGET] - cal_pred) / cal_pred.clip(lower=1.0)
    return float(np.quantile(ratio, alpha / 2)), float(np.quantile(ratio, 1 - alpha / 2)), int(len(cal))


def pipeline_numbers(model, cols):
    """The four things a StandardScaler + Ridge pipeline is: mean, scale, coef, intercept."""
    scaler, ridge = model.named_steps["standardscaler"], model.named_steps["ridge"]
    return {"features": list(cols),
            "mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
            "coef": ridge.coef_.tolist(), "intercept": float(ridge.intercept_)}


def build_spec(train, cols, version="v1", sensor_id=PRIMARY, horizon=HORIZON):
    """One ridge + band on `cols`, as plain numbers with their provenance. Pure: no files, no database.

    Used once per tier by build_tiered_spec(); on its own it is the single-model layout of v1.
    """
    lo_q, hi_q, n_cal = ratio_quantiles(train, cols)
    model = fit_pipeline(train, cols)
    spec = {
        "version": version,
        "model": "ridge(alpha=1.0) on standardised features: "
                 "point = ((x - mean) / scale) . coef + intercept",
        "sensor_id": int(sensor_id),
        "horizon_hours": int(horizon),
        **pipeline_numbers(model, cols),
        "band": {
            "method": "residual_ratio",
            "nominal_coverage": round(1 - ALPHA, 2),
            "lo_q": lo_q, "hi_q": hi_q,
            "calibration_weeks": CAL_WEEKS, "calibration_rows": n_cal,
            "rule": "lower = point + lo_q * max(point, 1); upper = point + hi_q * max(point, 1); "
                    "point, lower, upper are then clipped at 0",
        },
        "trained_on": {"rows": int(len(train)),
                       "from": train.index.min().isoformat(),
                       "through": train.index.max().isoformat()},
    }
    return spec, model


def build_tiered_spec(f, tier_defs, version="v2", sensor_id=PRIMARY, horizon=HORIZON):
    """The v2 layout: one build_spec() per tier, richest first. `f` is the whole feature table.

    Returns (spec, {tier name: (fitted pipeline, the rows it was trained on)}) -- the second part is
    for the self-check in main() and for the tests.
    """
    tiers, fitted = [], {}
    for t in tier_defs:
        rows = f.dropna(subset=list(t["features"]) + [TARGET])
        one, model = build_spec(rows, t["features"], version=version, sensor_id=sensor_id, horizon=horizon)
        tiers.append({"name": t["name"], "needs_hours": int(t["needs_hours"]),
                      **{k: one[k] for k in ("features", "mean", "scale", "coef", "intercept", "band", "trained_on")}})
        fitted[t["name"]] = (model, rows)
    spec = {
        "version": version,
        "model": "ridge(alpha=1.0) on standardised features, in tiers: for each hour the first tier "
                 "whose features are all present is used. point = ((x - mean) / scale) . coef + intercept",
        "sensor_id": int(sensor_id),
        "horizon_hours": int(horizon),
        "tiers": tiers,
    }
    return spec, fitted


def walk_forward_numbers(path="results/model_comparison.csv"):
    """The Step 8 result the model was chosen on, read from the file -- never typed in."""
    p = Path(path)
    if not p.exists():
        return None
    t = pd.read_csv(p, dtype={"fold": str})
    means = t[t["fold"] == "mean"].set_index("model")["mae"]
    folds = int((t["model"] == "ridge").sum()) - 1
    return {"ridge_mae": round(float(means["ridge"]), 3),
            "persistence_mae": round(float(means["persistence"]), 3),
            "folds": folds, "source": path}


def tier_numbers(path="results/tier_comparison.csv"):
    """{tier name: its out-of-sample figures} from tiers.py's result file; {} if it has not been run."""
    p = Path(path)
    if not p.exists():
        return {}
    counts = {"features", "needs_hours", "usable_rows", "n_common", "n_served"}
    out = {}
    for row in pd.read_csv(p).to_dict("records"):
        clean = {k: (int(v) if k in counts else round(float(v), 3))
                 for k, v in row.items() if k != "tier" and not pd.isna(v)}
        clean["source"] = path
        out[row["tier"]] = clean
    return out


# ----------------------------------------------------------------------------- the launch models (2026-12-18 (15))
def frozen_features(sensor, field=None):
    """The whole feature table of `sensor` from its frozen file, the rows rules W and S tested, with the 16 weather
    columns of `field` (1 or 2) from the station's own frozen weather table, or without weather if `field` is None.
    Both fingerprints are checked first. An hour the weather table does not have stays empty: a tier cannot use
    that row then, just as with a missing lag."""
    path = weather.FROZEN if sensor == PRIMARY else station_features.path_of(sensor)
    frozen.check(path)
    f = station_features.read_features(path)
    if field is None:
        return f
    table = weather.TABLE if sensor == PRIMARY else station_weather.table_of(sensor)
    frozen.check(table)
    return pd.concat([f, weather.lookup(f.index, weather.load(table), field)], axis=1)


def weather_section(sensor, field):
    """What the live job must ask Open-Meteo for this model: where, which model, which field for which hour
    (docs/decisions.md, 2026-12-18 (15)). Both hours come from the field, never from the latest forecast: in a
    late run that can come from a weather run less than 24 hours before the target hour, fresher than training."""
    latitude, longitude = (LATITUDE, LONGITUDE) if sensor == PRIMARY else station_weather.PLACES[sensor]
    return {"source": "Open-Meteo", "model": weather.MODEL, "latitude": latitude, "longitude": longitude,
            "field": f"previous_day{field}",
            "target_hour": f"previous_day{field}",
            "own_hour": f"previous_day{field}",
            "columns": [f"{part}_{name}" for part in ("target", "own") for name in weather.COLUMNS]}


def v2_again(saved_path=DEFAULT_MODEL):
    """Fit v2 again from Pashan's frozen file and compare every fitted number with the saved file. Returns
    (largest difference, how many numbers were compared). Stops if a tier differs in its features, its rows or
    its calibration rows, or if any number differs by more than 1e-9."""
    from aqi.modelling.tiers import tier_defs
    f = frozen_features(PRIMARY)
    spec, _ = build_tiered_spec(f, tier_defs(feature_columns(f)), version="v2", sensor_id=PRIMARY)
    saved = load_model(saved_path)
    if [t["name"] for t in spec["tiers"]] != [t["name"] for t in saved["tiers"]]:
        raise SystemExit("the tiers are not v2's tiers")
    worst, compared = 0.0, 0
    for new, old in zip(spec["tiers"], saved["tiers"]):
        same = (new["features"] == old["features"] and new["trained_on"] == old["trained_on"]
                and new["band"]["calibration_rows"] == old["band"]["calibration_rows"])
        if not same:
            raise SystemExit(f"tier {new['name']}: its features, rows or calibration rows are not v2's")
        numbers = [(new[k], old[k]) for k in ("mean", "scale", "coef")]
        numbers += [([new["intercept"]], [old["intercept"]])]
        numbers += [([new["band"][k]], [old["band"][k]]) for k in ("lo_q", "hi_q")]
        for a, b in numbers:
            worst = max(worst, float(np.abs(np.asarray(a, dtype=float) - np.asarray(b, dtype=float)).max()))
            compared += len(a)
    if worst > 1e-9:
        raise SystemExit(f"v2 does not come out again from the frozen file: a number differs by {worst:.1e}")
    return worst, compared


# ----------------------------------------------------------------------------- a new station (2026-12-21 (5))
def served_by_rule_s(sensor):
    """Stop unless rule S's result, the frozen one, says that this station is served. Returns its sha256."""
    sha = frozen.check(rule_s.REPORT)
    said = dict(re.findall(r"^== .+ \((\d+)\): (SERVED|NOT SERVED)", rule_s.REPORT.read_text(encoding="utf-8"),
                           flags=re.M))
    if said.get(str(sensor)) != "SERVED":
        raise SystemExit(f"rule S does not serve sensor {sensor}: no model is fitted for it")
    return sha


def station_numbers(sensor):
    """The station's figures in rule S's test, from the file rule S wrote, under the names v2's file uses.
    mae_folds is the mean of the six windows, which is what the rule judged. The *_served figures are over all
    scored hours together: each window's figure weighted by its hours."""
    frozen.check(rule_s.FOLDS)
    t = pd.read_csv(rule_s.FOLDS)
    t = t[t["sensor"] == sensor]
    if len(t) != 6:
        raise SystemExit(f"{rule_s.FOLDS.name} has {len(t)} windows for sensor {sensor}, not 6")
    hours = t["n"]

    def over_all_hours(column):
        return round(float((t[column] * hours).sum() / hours.sum()), 3)
    return {"mae_folds": round(float(t["mae"].mean()), 3),
            "persistence_folds": round(float(t["mae_same_as_now"].mean()), 3),
            "n_served": int(hours.sum()), "mae_served": over_all_hours("mae"),
            "persistence_served": over_all_hours("mae_same_as_now"),
            "coverage": round(float(t["coverage"].mean()), 3),
            "worst_fold_coverage": round(float(t["coverage"].min()), 3),
            "coverage_served": over_all_hours("coverage"), "width": round(float(t["width"].mean()), 3),
            "source": f"results/{rule_s.FOLDS.name}"}


def station_spec(sensor):
    """(spec, {tier name: (fitted pipeline, its rows)}) for a station that rule S serves. Every file is checked
    against its fingerprint before it is read, and nothing is chosen here: the weather and its field come from
    rule W's result, the station from rule S's."""
    from aqi.modelling.tiers import tier_defs
    tested = served_by_rule_s(sensor)
    frozen.check(rule_s.RULE_W)                               # first the fingerprint, then what it says
    goes_in, day = rule_s.rule_w_says(rule_s.RULE_W)
    field = day if goes_in else None
    source = weather.FROZEN if sensor == PRIMARY else station_features.path_of(sensor)
    f = frozen_features(sensor, field)
    defs = [tier for tier in tier_defs(feature_columns(f)) if tier["name"] in STATION_TIERS]
    spec, fitted = build_tiered_spec(f, defs, version=STATION_VERSION, sensor_id=sensor)
    numbers = station_numbers(sensor)
    for tier in spec["tiers"]:
        tier["walk_forward"] = {"features": len(tier["features"]), "needs_hours": tier["needs_hours"],
                                "usable_rows": tier["trained_on"]["rows"], **numbers}
    spec["cascade"] = {k: numbers[k] for k in ("n_served", "mae_served", "persistence_served", "source")}
    spec["station"] = rule_s.STATIONS[sensor]
    spec["fitted_from"] = {"file": frozen.name_of(source), "sha256": frozen.check(source)}
    spec["tested_by"] = {"rule": "rule S (docs/decisions.md, 2026-12-21 (4))",
                         "result": f"results/{rule_s.REPORT.name}", "sha256": tested}
    if goes_in:
        spec["weather"] = weather_section(sensor, field)
    return spec, fitted


def check_not_overwriting(path, overwrite=False):
    """A model version is immutable: the forecasts table refers to it by name. Refuse to replace a file.

    On 13 Nov a rerun of this script replaced models/v1.json with a refit that was still called "v1".
    Nothing was issued from it, but from then on "v1" would have meant two different models.
    """
    if Path(path).exists() and not overwrite:
        raise SystemExit(f"{path} already exists. A model version is never overwritten once it may have issued "
                         f"forecasts: fit under a new --version. (Use --overwrite only for a file that was "
                         f"never committed or used.)")


def git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True,
                                       stderr=subprocess.DEVNULL).strip()
    except Exception:                                         # not a git checkout, or git missing
        return None


def provenance():
    return {
        "fitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "versions": {"python": platform.python_version(), "numpy": np.__version__,
                     "pandas": pd.__version__, "scikit-learn": sklearn.__version__},
    }


def largest_gap(spec, fitted):
    """The self-check: for every tier, the saved numbers must predict what the scikit-learn object predicts."""
    from forecast import predict                              # the code that will use the file
    gaps = {}
    for tier in spec["tiers"]:
        model, rows = fitted[tier["name"]]
        point, _, _ = predict(tier, rows, clip=False)
        gaps[tier["name"]] = float(np.abs(point.to_numpy() - model.predict(rows[tier["features"]])).max())
    worst = max(gaps.values())
    if worst > 1e-6:
        raise SystemExit(f"JSON model disagrees with scikit-learn by {worst:.2e}; not saving")
    return worst, len(gaps)


def write_model(spec, fitted, out):
    """Check the file against scikit-learn, write it, and say what is in it."""
    worst, n_tiers = largest_gap(spec, fitted)
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(spec, indent=2) + "\n")

    print(f"model {spec['version']} for sensor {spec['sensor_id']}, {spec['horizon_hours']} h ahead, "
          f"{len(spec['tiers'])} tiers")
    for tier in spec["tiers"]:
        b, t, wf = tier["band"], tier["trained_on"], tier["walk_forward"] or {}
        print(f"  {tier['name']:<5} : {len(tier['features'])} features, needs {tier['needs_hours']} h · "
              f"trained on {t['rows']} rows through {t['through'][:16]} · "
              f"band {b['lo_q']:+.3f} / {b['hi_q']:+.3f} ({b['calibration_rows']} calibration rows) · "
              f"walk-forward MAE {wf.get('mae_folds')}")
    c = spec["cascade"] or {}
    print(f"cascade        : MAE {c.get('mae_served')} on {c.get('n_served')} out-of-sample hours "
          f"(persistence {c.get('persistence_served')}), from {c.get('source')}")
    print(f"self-check     : max |json - sklearn| = {worst:.1e} over {n_tiers} tiers")
    print(f"written        : {out}  ({out.stat().st_size} bytes)")


def fit_station(sensor):
    """Fit a new station's model once and write models/v3_<sensor>.json. Returns the path."""
    out = Path(f"models/{STATION_VERSION}_{sensor}.json")
    check_not_overwriting(out)                                # before any work: fail fast
    try:
        spec, fitted = station_spec(sensor)
    except (rule_s.Stop, frozen.NotFrozen) as problem:
        raise SystemExit(f"stopped: {problem}")
    spec.update(provenance())
    write_model(spec, fitted, out)
    return out


def main(argv=None):
    from aqi.modelling.tiers import tier_defs                               # the tier definitions that were evaluated

    ap = argparse.ArgumentParser()
    ap.add_argument("--sensor", type=int, default=PRIMARY)
    ap.add_argument("--version", default="v2")
    ap.add_argument("--out", default=None, help="default: models/<version>.json")
    ap.add_argument("--overwrite", action="store_true", help="replace an existing model file (never a used one)")
    ap.add_argument("--again", action="store_true",
                    help="fit v2 again from the frozen file and compare it with models/v2.json; writes nothing")
    ap.add_argument("--station", type=int, default=None,
                    help="fit the model of a station that rule S serves, from its frozen file; no other option")
    args = ap.parse_args(argv)

    if args.again:
        worst, compared = v2_again()
        print(f"v2 comes out again from the frozen file: {compared} numbers in 3 tiers, largest difference "
              f"{worst:.1e}. Nothing written.")
        return

    if args.station is not None:
        if args.out or args.overwrite or args.version != "v2" or args.sensor != PRIMARY:
            raise SystemExit("--station takes no other option: the results of rules W and S say what is fitted")
        fit_station(args.station)
        return

    out = Path(args.out or f"models/{args.version}.json")
    check_not_overwriting(out, args.overwrite)                # before any work: fail fast

    f = load_features(args.sensor)
    defs = tier_defs(feature_columns(f))
    spec, fitted = build_tiered_spec(f, defs, version=args.version, sensor_id=args.sensor)

    numbers = tier_numbers()
    if not numbers:
        raise SystemExit("results/tier_comparison.csv not found. Run: python -m aqi.modelling.tiers")
    for tier in spec["tiers"]:
        tier["walk_forward"] = numbers.get(tier["name"])
    spec["cascade"] = numbers.get("cascade (v2)")
    spec.update(provenance())
    write_model(spec, fitted, out)


if __name__ == "__main__":
    main()
