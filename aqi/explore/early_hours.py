"""How many stored readings are not what OpenAQ says now? Read-only: it changes no reading and no forecast.

    python -m aqi.explore.early_hours            # ask OpenAQ for every hour of three stations again, then compare
    python -m aqi.explore.early_hours --saved    # compare with the answers saved by the last run

A station sends four quarter-hour values per hour. OpenAQ publishes the hour as soon as the first quarters
are in, and corrects it when the others arrive. ingest.py keeps the first value it sees (ON CONFLICT DO
NOTHING), so an hour collected early stays early. This script counts those hours.

It writes results/early_hours.csv (one row per station and month), results/early_hours.txt (what it
prints), and the answers of OpenAQ into data/early_hours/ (not in git).
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from dataset import LAGS, PRIMARY, HORIZON, usable

STATIONS = {PRIMARY: "Pashan", 12236443: "Mhada Colony", 12243017: "Thergaon"}
FROM = "2025-02-18T00:00:00Z"
SAVED = Path("data") / "early_hours"
FROZEN = Path("data") / "features_12238693_frozen_2026-11-11.csv"
SAME = 0.05                 # µg/m³: a smaller difference is rounding
HOUR = pd.Timedelta("1h")


def openaq_now(sensor_id, until):
    """Every hour OpenAQ has for this sensor: value and how many quarter-hours it is made of."""
    from openaq_client import iter_sensor_hours
    rows = {}
    for page in iter_sensor_hours(sensor_id, FROM, until):
        for r in page["results"]:
            if r.get("value") is not None:
                rows[r["period"]["datetimeFrom"]["utc"]] = (float(r["value"]), r["coverage"]["observedCount"])
    t = pd.DataFrame.from_dict(rows, orient="index", columns=["now", "quarters"])
    t.index = pd.to_datetime(t.index, utc=True)
    return t.sort_index()


def stored(sensor_id):
    """Every stored hour of this sensor: the value, and when it was saved."""
    from db import get_conn
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT measured_at, value, ingested_at FROM measurements "
                    "WHERE sensor_id = %s AND source = 'openaq' ORDER BY measured_at", (sensor_id,))
        rows = cur.fetchall()
    return pd.DataFrame({"stored": [float(r[1]) for r in rows],
                         "saved_at": pd.to_datetime([r[2] for r in rows], utc=True)},
                        index=pd.to_datetime([r[0] for r in rows], utc=True))


def live_forecasts(sensor_id):
    """v2's forecasts as they were written, by target hour. Read only."""
    from db import get_conn
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT target_time, point, lower, upper FROM forecasts "
                    "WHERE sensor_id = %s AND model_version = 'v2' ORDER BY target_time", (sensor_id,))
        rows = cur.fetchall()
    return pd.DataFrame([r[1:] for r in rows], columns=["point", "lower", "upper"],
                        index=pd.to_datetime([r[0] for r in rows], utc=True))


def compare(ours, theirs):
    """The hours both have, with the difference, how old the hour was when saved, and whether it differs."""
    both = ours.join(theirs, how="inner")
    both["diff"] = both["stored"] - both["now"]
    both["age_h"] = (both["saved_at"] - both.index) / HOUR
    both["differs"] = both["diff"].abs() > SAME
    return both


def counts(group):
    d = group.loc[group["differs"], "diff"]
    return pd.Series({"hours": len(group), "differ": len(d), "share": len(d) / len(group),
                      "mean_abs": d.abs().mean(), "median_abs": d.abs().median(), "max_abs": d.abs().max(),
                      "mean_signed": d.mean(), "over_5": int((d.abs() > 5).sum())})


def touched(rows, bad):
    """Which rows use a differing hour, and where: in y, in the current value, in any lag, in any column."""
    bad = set(bad)
    hit = {"y": [t + HORIZON * HOUR in bad for t in rows], "value": [t in bad for t in rows],
           "a lag": [any(t - k * HOUR in bad for k in LAGS) for t in rows]}
    out = pd.DataFrame(hit, index=rows)
    # the 168-hour mean uses the hours t-167 .. t; it is the widest window of any column
    span = pd.date_range(rows.min() - 167 * HOUR, rows.max(), freq="h")
    marks = pd.Series([t in bad for t in span], index=span, dtype=float)
    out["any column"] = out[["y", "value", "a lag"]].any(axis=1) | (marks.rolling(168, min_periods=1).sum().reindex(rows) > 0)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saved", action="store_true", help="use the OpenAQ answers saved by the last run")
    args = ap.parse_args()
    SAVED.mkdir(parents=True, exist_ok=True)
    lines, monthly, pashan = [], [], None

    def say(text=""):
        print(text, flush=True)
        lines.append(str(text))

    for sensor, name in STATIONS.items():
        path = SAVED / f"openaq_{sensor}.csv"
        if not args.saved:
            theirs = openaq_now(sensor, pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"))
            theirs.to_csv(path, index_label="ts")
        theirs = pd.read_csv(path, index_col="ts", parse_dates=["ts"])
        theirs.index = pd.to_datetime(theirs.index, utc=True)
        ours = stored(sensor)
        ours = ours[ours.index <= theirs.index.max()]
        both = compare(ours, theirs)
        if sensor == PRIMARY:
            pashan = both
        live = both["age_h"] < 72
        say(f"== {name} ({sensor}): {len(ours)} stored hours, {len(theirs)} at OpenAQ now, {len(both)} in both")
        say(f"   only stored: {len(ours.index.difference(theirs.index))}, "
            f"only at OpenAQ: {len(theirs.index.difference(ours.index))}")
        say(pd.DataFrame({"saved within 72 h of the hour": counts(both[live]),
                          "saved later (backfill)": counts(both[~live])}).T.round(3).to_string())
        differ = both[both["differs"]]
        say(f"   first differing hours: {', '.join(str(t)[:16] for t in differ.index[:4])}")
        if live.any():
            say(f"   first hour saved within 72 h: {both.index[live].min()}")
            age = both[live].assign(age=np.floor(both.loc[live, "age_h"]).clip(upper=8).astype(int))
            say("   by age of the hour when saved (whole hours, 8 = 8 or more):")
            say(age.groupby("age").apply(counts)[["hours", "differ", "share", "mean_abs"]].round(3).to_string())
        m = both.groupby(both.index.strftime("%Y-%m")).apply(counts).rename_axis("month").reset_index()
        m.insert(0, "station", name)
        monthly.append(m)
        say()

    monthly = pd.concat(monthly, ignore_index=True)
    monthly.to_csv("results/early_hours.csv", index=False, float_format="%.4f")
    say("== hours that differ, by month")
    say(monthly.pivot(index="month", columns="station", values="differ").astype("Int64").to_string())

    f = pd.read_csv(FROZEN, index_col="ts", parse_dates=["ts"])
    f.index = pd.to_datetime(f.index, utc=True)
    rows = usable(f)
    bad = pashan.index[pashan["differs"]]
    marks = touched(rows.index, bad)
    from aqi.modelling.splits import walk_forward
    say(f"\n== the frozen file: {len(rows)} usable rows, how many use an hour that differs")
    parts = {"all rows": rows.index}
    for i, (train, test) in enumerate(walk_forward(rows.index), start=1):
        parts[f"window {i}: train"], parts[f"window {i}: test"] = train, test
    say(pd.DataFrame({k: {"rows": len(v), **marks.loc[v].sum().to_dict()} for k, v in parts.items()}).T.to_string())
    live = live_forecasts(PRIMARY)
    scored = live.join(pashan[["stored", "now", "differs"]], how="inner")
    say(f"\n== v2's live forecasts for Pashan: {len(scored)} have an actual; for {int(scored['differs'].sum())} "
        f"of them that actual is an hour that differs")
    say(f"   MAE against the stored values {(scored['point'] - scored['stored']).abs().mean():.3f}, "
        f"against OpenAQ's values now {(scored['point'] - scored['now']).abs().mean():.3f}")
    inside = {k: scored[k].between(scored["lower"], scored["upper"]).mean() for k in ("stored", "now")}
    say(f"   inside the band: stored {inside['stored']:.3f}, now {inside['now']:.3f}")
    Path("results/early_hours.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("written: results/early_hours.csv, results/early_hours.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
