"""Tests for the README outside its section on December 2026: what came into it with the launch of 23 Dec 2026.

    pytest tests/test_readme.py -v

No number goes into the README unless a file of the repository holds it. tests/test_readme_tables.py does that
for the section on December 2026. This file does it for the rest: where Nigdi's model loses, the early-saved
hours, the day of rule L's report, the sizes of the page, and the counts of tests, stations and files. Every
file read here is in git: the README, results/, the two live model files, models/live.json, data/SHA256SUMS,
the CI workflow and the frontend's size script. No database and no network. One test asks pytest itself how many tests there are; that takes a few seconds.
"""

import json
import re
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd

import dataset
import modelfile
from aqi import frozen
from aqi.explore import early_hours
from aqi.rule_l import rule_l
from aqi.rule_s import rule_s
from aqi.rule_w import rule_w
from aqi.tools import readme_tables

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
PASHAN, NIGDI = 12238693, 12236457
LOSES = "## Where Nigdi's model loses, and what is not known yet"


def readme():
    return README.read_text(encoding="utf-8")


def words(text=None):
    """A text with every run of blanks and line breaks as one blank, so a sentence can be looked for."""
    return " ".join((readme() if text is None else text).split())


def part(heading):
    """One part of the README as words: from its heading to the next heading of the same level or above it."""
    text = readme()
    start = text.index(f"\n{heading}\n") + 1
    after = re.search(rf"\n#{{1,{len(heading.split()[0])}}} ", text[start:])
    return words(text[start:start + after.start()] if after else text[start:])


def spec_of(sensor):
    return json.loads((ROOT / json.loads((ROOT / "models" / "live.json").read_text(encoding="utf-8"))["serve"][str(sensor)])
                      .read_text(encoding="utf-8"))


def nigdi_windows():
    """Rule S's six windows for Nigdi, with every digit."""
    folds = pd.read_csv(rule_s.FOLDS)
    return folds[folds["sensor"] == NIGDI].set_index("fold")


def day(d):
    return f"{d.day} {d:%B %Y}"


# ------------------------------------------------------------------ the top of the README
def test_nigdis_numbers_at_the_top_are_the_ones_rule_s_judged():
    nigdi = next(r for r in readme_tables.stations() if r["sensor"] == NIGDI)
    assert nigdi["served"]
    average = f"{nigdi['average']:.3f}"                              # 0.764, as rule S printed it
    held = f"{100 * nigdi['average']:.1f}%"                          # as a percentage, like Pashan's in the same cell
    assert held == f"{100 * float(average):.1f}%"                    # 0.764 is 76.4%: nothing is rounded a second time
    assert (f"Transport Nagar-Nigdi: {-nigdi['change']:.1f}% better as the mean of its six test windows "
            f"({nigdi['model']:.3f} against {nigdi['same']:.3f}), and its band held {held} of the actuals.") in words()
    printed = rule_s.REPORT.read_text(encoding="utf-8")              # the same numbers, as rule S printed them
    assert f"({nigdi['same']:.3f}): {nigdi['model']:.3f} ({nigdi['change']:+.1f}%)" in printed
    assert f"{average} on average" in printed


def test_the_stations_and_the_model_files_the_readme_names_are_the_live_ones():
    live = json.loads((ROOT / "models" / "live.json").read_text(encoding="utf-8"))
    assert live["serve"] == {str(PASHAN): "models/v2.json", str(NIGDI): f"models/v3_{NIGDI}.json"} and live["also_run"] == []
    audit = (ROOT / "results" / "quality_report_2026-10-30.txt").read_text(encoding="utf-8")
    collected = int(re.search(r"spike/dropout.*?\((\d+) rows\)", audit, re.S).group(1))
    assert (collected, len(live["serve"])) == (13, 2)
    text = words()
    assert "collects PM2.5 readings from 13 air-quality stations around Pune, forecasts the next day for two of them" in text
    assert "13 stations are collected and two are served: Pashan, and since 23 December 2026 Transport Nagar-Nigdi." in text
    assert "Each of the two stations has a model of its own." in text
    assert (f"`models/live.json` names them: `models/v2.json` for Pashan and `models/v3_{NIGDI}.json` for Transport "
            "Nagar-Nigdi.") in text
    assert f'curl "https://pune-aqi-api.onrender.com/forecast?sensor_id={NIGDI}"' in text


def test_the_readme_counts_the_tests_as_pytest_collects_them():
    """Asked in a process of its own, so the answer is the same whether this file runs alone or with the others."""
    listed = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
                            cwd=ROOT, capture_output=True, text=True, timeout=300).stdout.splitlines()
    tests = [line for line in listed if "::" in line]
    database = [line for line in tests if line.startswith("tests/test_db_integration.py::")]
    assert 500 < len(tests) < 600, "the README says 'more than 500 automated tests'. Correct it there and here."
    assert f"more than 500 automated tests, {len(database)} of them against a real Postgres" in words()


def test_the_frozen_files_are_as_many_as_the_readme_says():
    assert f"`python -m aqi.frozen` checks all {len(frozen.read_list(frozen.LIST))}." in words()


# ------------------------------------------------------------------ where Nigdi's model loses
def test_v3_is_pashans_recipe_learned_from_nigdis_readings():
    spec, pashan = spec_of(NIGDI), spec_of(PASHAN)
    [tier] = spec["tiers"]                                           # the full model alone
    full = pashan["tiers"][0]
    assert spec["version"] == "v3" and tier["name"] == full["name"] == "full" and spec["model"] == pashan["model"]
    assert tier["features"] == full["features"] and len(tier["features"]) == 21
    assert {k: tier["band"][k] for k in ("method", "nominal_coverage", "calibration_weeks")} == \
        {k: full["band"][k] for k in ("method", "nominal_coverage", "calibration_weeks")}
    through = datetime.fromisoformat(tier["trained_on"]["through"])
    text = part(LOSES)
    assert f"Transport Nagar-Nigdi is served by `models/v3_{NIGDI}.json`." in text
    assert (f"the same {len(tier['features'])} columns, the same ridge, and a band cut the same way, from "
            f"{tier['trained_on']['rows']:,} hours up to {day(through)}. It has the full model alone.") in text


def test_nigdis_winter_window_and_what_its_band_held_are_rule_ss():
    windows, text = nigdi_windows(), part(LOSES)
    winter = windows.loc[rule_w.WINTER]
    assert winter["mae"] > winter["mae_same_as_now"]
    assert f"it lost to \"same as now\": {winter['mae']:.3f} against {winter['mae_same_as_now']:.3f}." in text
    printed = rule_s.REPORT.read_text(encoding="utf-8")
    block = printed[printed.index(f"== Transport Nagar-Nigdi ({NIGDI})"):].split("\n\n")[0]
    assert re.search(rf"^{rule_w.WINTER}\s.*\s{winter['mae_same_as_now']:.3f}\s+{winter['mae']:.3f}\s", block, re.M)
    pashan = re.search(r"^1\s+\S+\s+\S+\s+\d+\s+([\d.]+)\s+([\d.]+)\s", rule_w.REPORT.read_text(encoding="utf-8"), re.M)
    assert float(pashan.group(2)) > float(pashan.group(1)) and "Pashan's model lost in its winter window too." in text

    tier, held = spec_of(NIGDI)["tiers"][0], windows["coverage"]
    aim = tier["band"]["nominal_coverage"]
    assert f"The band aims at {aim:.2f}." in text
    assert (f"it held {held.mean():.3f} as the mean of the six windows and {tier['walk_forward']['coverage_served']} over all "
            f"scored hours, and it was under {aim:.2f} in five of the six windows.") in text
    assert (len(held), int((held < aim).sum())) == (6, 5)
    assert held.mean() >= rule_s.BAND_MEAN and f"The rule asked for {rule_s.BAND_MEAN}, so it passed." in text


def band_for(tier, point):
    """(lower, upper) as whole numbers for a forecast of `point`, by the rule written in the model file."""
    band = tier["band"]
    assert band["rule"].startswith("lower = point + lo_q * max(point, 1); upper = point + hi_q * max(point, 1)")
    return round(point + band["lo_q"] * max(point, 1)), round(point + band["hi_q"] * max(point, 1))


def test_the_range_of_nigdis_live_model_is_the_one_in_its_file():
    tier, text = spec_of(NIGDI)["tiers"][0], part(LOSES)
    band = tier["band"]
    last = datetime.fromisoformat(tier["trained_on"]["through"])
    first = last - timedelta(weeks=band["calibration_weeks"]) + timedelta(hours=1)
    assert (f"the last {band['calibration_weeks']} weeks it learned from, {first.day} {first:%B} to {day(last)}: "
            f"{band['calibration_rows']} hours") in text
    low, high = band_for(tier, 60)
    pashan_low, pashan_high = band_for(spec_of(PASHAN)["tiers"][0], 60)
    assert (f"For a forecast of 60 it runs from {low} to {high}; with Pashan's numbers it would run from {pashan_low} to "
            f"{pashan_high}.") in text
    assert high - 60 > 60 - low and high - low > pashan_high - pashan_low     # wider above than below, and wide


def test_what_a_forecast_needs_and_how_many_hours_had_it():
    text, lags = part(LOSES), list(dataset.LAGS)
    tier = spec_of(NIGDI)["tiers"][0]
    assert [f for f in tier["features"] if f == "value" or f.startswith("lag_")] == ["value"] + [f"lag_{k}" for k in lags]
    assert 1 + len(lags) == 10 and "A forecast is made from ten of the station's readings" in text
    assert f"and those of {', '.join(map(str, lags[:-1]))} and {lags[-1]} hours before it." in text
    assert f"A gap of up to {dataset.MAX_FILL} hours is bridged" in text
    days = sorted({(lag + dataset.HORIZON) // 24 for lag in lags if lag >= 24})          # a forecast is for 24 hours after its start
    assert days == [2, 3, 7, 8] and "on the next day, and again 2, 3, 7 and 8 days after the gap" in text

    counted = (ROOT / "results" / "station_features.txt").read_text(encoding="utf-8")
    hours, usable = map(int, re.search(rf"^Transport Nagar-Nigdi\s+{NIGDI}\s+\S+ \S+\s+(\d+)\s+\d+\s+\d+\s+\d+\s+(\d+)\s",
                                       counted, re.M).groups())
    pashan_hours, pashan_usable = map(int, re.search(rf"^Pashan \(frozen file\)\s+{PASHAN}\s+\S+ \S+\s+(\d+)\s+-\s+-\s+\d+\s+(\d+)\s",
                                                     counted, re.M).groups())
    assert usable == tier["trained_on"]["rows"] and hours == pashan_hours
    assert (f"Of the {hours:,} hours in the file the model learned from, {usable:,} had all ten readings and a reading a day "
            f"later to check against. At Pashan it is {pashan_usable:,} of {pashan_hours:,}") in text


# ------------------------------------------------------------------ the report of rule L
def report_days(launch):
    """(the first day, the fourteenth day, the day of the check) of rule L's report (docs/decisions.md,
    2026-12-18 (16)). The 14 days begin on the day after the launch. The check is on the first whole day on which
    the last hour, 23:00 Indian time on the fourteenth day, is at least 24 hours old."""
    first = launch + timedelta(days=1)
    last = first + timedelta(days=13)
    old_enough = datetime.combine(last, time(23)) + timedelta(hours=24)
    return first, last, old_enough.date() + timedelta(days=1)


def test_the_day_of_the_report_follows_from_the_day_of_the_launch():
    assert report_days(date(2026, 12, 24)) == (date(2026, 12, 25), date(2027, 1, 7), date(2027, 1, 9))   # as planned on 18 Dec
    about = json.loads((ROOT / "models" / "live.json").read_text(encoding="utf-8"))["about"]
    launch = datetime.strptime(re.search(r"Since the launch of (\d+ \w+ \d{4})", about).group(1), "%d %B %Y").date()
    first, last, check = report_days(launch)
    text = words()
    assert f"### Transport Nagar-Nigdi, since {day(launch)}" in text
    assert f"the 14 days from {day(first)} to {day(last)}, every hour for which Nigdi's model wrote a forecast" in text
    assert (f"**The day of the check:** {day(check)}, the first whole day on which every one of these hours is at least "
            "24 hours old.") in text
    named = re.findall(r"report of (\d+ \w+ \d{4})", text)               # wherever the report is named, it is that day
    assert len(named) >= 3 and set(named) == {day(check)}


# ------------------------------------------------------------------ the early-saved hours
def test_the_cost_of_the_early_saved_hours_is_the_measured_one():
    measured = (ROOT / "results" / "early_hours.txt").read_text(encoding="utf-8")
    text = part("### The early-saved hours")
    number = r"\s+(\S+)"
    stations = re.findall(r"^== ([^\n(]+) \(\d+\):.*?^saved within 72 h of the hour" + number * 8 + r"\s*$.*?^saved later \(backfill\)"
                          + number * 2, measured, re.S | re.M)
    assert [row[0] for row in stations] == ["Pashan", "Mhada Colony", "Thergaon"]
    for name, hours, differ, share, mean, _, largest, signed, over_5, _, later_differ in stations:
        assert f"| {name} | {int(float(hours)):,} | {int(float(differ))} | {share} | {mean} | {largest} | {int(float(over_5))} |" in text
        assert float(later_differ) == 0                                   # "None of the hours loaded in the backfill differs."
    assert "None of the hours loaded in the backfill differs." in text
    assert f"A difference up to {early_hours.SAME} counts as rounding." in text
    assert f"At Pashan the average difference with its sign is {stations[0][7]}." in text

    pashan = measured[:measured.index("== Mhada Colony")]
    by_age = {int(age): (float(differ), share) for age, differ, share in
              re.findall(r"^(\d)\s+[\d.]+\s+([\d.]+)\s+([\d.]+)\s+\S+\s*$", pashan, re.M)}
    assert sorted(by_age) == [2, 3, 4, 5, 6, 7, 8] and all(by_age[age][0] == 0 for age in (5, 6, 7, 8))
    assert (f"At Pashan {by_age[2][1]} of the hours saved 2 to 3 hours after their stamp differ, {by_age[3][1]} of those saved "
            "an hour later, and none of those saved 5 hours after it or later.") in text

    rows, touched = re.search(r"^all rows\s+(\d+)\s+\d+\s+\d+\s+\d+\s+(\d+)\s*$", measured, re.M).groups()
    windows = re.findall(r"^window (\d): (train|test)\s+(\d+)\s+\d+\s+\d+\s+\d+\s+(\d+)\s*$", measured, re.M)
    assert len(windows) == 12 and [(w, kind, n) for w, kind, _, n in windows if int(n)] == [("6", "test", touched)]
    in_window_6 = next(n for w, kind, n, _ in windows if (w, kind) == ("6", "test"))
    assert (f"{touched} of the frozen file's {int(rows):,} rows use such an hour. All {touched} are in the test part of window 6, "
            f"which has {in_window_6} rows. No training row of any window uses one, and no row of windows 1 to 5.") in text

    checked, early = re.search(r"^== v2's live forecasts for Pashan: (\d+) have an actual; for (\d+) of them", measured, re.M).groups()
    stored, now = re.search(r"MAE against the stored values ([\d.]+), against OpenAQ's values now ([\d.]+)", measured).groups()
    inside_stored, inside_now = re.search(r"inside the band: stored ([\d.]+), now ([\d.]+)", measured).groups()
    assert f"On that day {checked} forecasts had been checked, {early} of them against such an hour." in text
    assert (f"Against OpenAQ's values the MAE would be {now} instead of {stored}, and the share inside the band {inside_now} "
            f"instead of {inside_stored}.") in text
    assert float(now) < float(stored) and float(inside_now) > float(inside_stored)      # "a little worse ..., not better"


def test_the_days_of_the_early_saved_hours_are_the_ones_in_the_log_and_beside_the_saved_files():
    """results/early_hours.txt names no day. The log does: the entry that measured them, and the entry that decided
    the repair. data/README.md says on which day OpenAQ gave the values the measurement was made from."""
    log = (ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
    [measured] = re.findall(r"^## (\d{4}-\d\d-\d\d) \(\d+\) — half of the hours the live job stores were saved too early "
                            r"\(measured, nothing changed\)$", log, re.M)
    [decided] = re.findall(r"^## (\d{4}-\d\d-\d\d) — early hours: both values will be kept, but only after the live check$", log, re.M)
    given = re.findall(r"^\| `early_hours/openaq_\d+\.csv` \| [^|]*?OpenAQ's values as given on (\d+ \w+ \d{4})",
                       (ROOT / "data" / "README.md").read_text(encoding="utf-8"), re.M)
    measured, decided = date.fromisoformat(measured), date.fromisoformat(decided)
    assert len(given) == 3 and {datetime.strptime(d, "%d %b %Y").date() for d in given} == {measured}
    text = part("### The early-saved hours")
    assert f"This was found on {day(measured)} and measured the same day, by asking OpenAQ again" in text
    assert f"**The repair** was decided on {day(decided)}." in text


# ------------------------------------------------------------------ what is not built, and the map
def test_what_the_readme_calls_not_built_is_not_built():
    text = part("## What is not built or not finished")
    models = [modelfile.load_model(path) for path in modelfile.live_models()["run"]]
    assert [len(modelfile.tiers_of(spec)) for spec in models] == [3, 1] and "Nigdi's has the full model alone" in text
    assert all("weather" not in spec for spec in models) and "no model asks for it" in text
    assert (ROOT / "live_weather.py").exists() and "import live_weather" in (ROOT / "forecast.py").read_text(encoding="utf-8")
    # the report of rule L: its script is written, Vaibhav runs it by hand, and the tag v2.0 comes right after it
    written = [*ROOT.glob("rule_l.py"), *ROOT.glob("aqi/**/rule_l.py")]
    assert written == [ROOT / "aqi" / "rule_l" / "rule_l.py"] and (ROOT / "docs" / "runbook_8_jan.md").exists()
    # what is left: the words for before the run, or the words for after it, as the log fixed both (2027-01-01 (3))
    left, result = words(rule_l.left_place(readme())[1]), ROOT / rule_l.RESULT
    if result.exists():
        ran = re.search(r"^run on: (\d+ \w+ \d{4}) \(Indian time\)$", result.read_text(encoding="utf-8"), re.M).group(1)
        assert left == rule_l.LEFT_AFTER.format(day=ran) and left in text
    else:
        assert left == rule_l.LEFT_BEFORE and left in text
    assert "the tag v2.0 is set when the report is pushed" in rule_l.LEFT_AFTER.lower() and "which is set when the report is pushed" in rule_l.LEFT_BEFORE
    # what is not part of v2.0 is named as not built: the repair, and the move of the live files, still at the top
    live = [path.name for path in ROOT.glob("*.py") if path.name not in ("build_page.py", "conftest.py")]
    assert len(live) == 13 and "**The 13 live files are still in the top folder.**" in text
    assert "decided, not started. It is not part of v2.0." in text and "the move is not part of v2.0." in text
    # the live page is the React project in web/. It has words of its own for a refused station, so the README
    # no longer calls them not built
    approved = json.loads((ROOT / "web" / "src" / "text" / "approved.json").read_text(encoding="utf-8"))
    assert approved["refused"] == "The service has no forecast for this station." and "refused station" not in text
    # CI deploys the page, and the old page is still in the repository as the way back
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "uses: actions/deploy-pages@" in ci and (ROOT / "web" / "package.json").exists()
    assert (ROOT / "page" / "template.html").exists() and (ROOT / "docs" / "index.html").exists()
    assert "built from `page/` into `docs/index.html`, is still in the repository as the way back." in text
    where = part("## What is where")
    assert "`web/` (the live page: React, TypeScript, Vite; its own tests and a job in CI, which also deploys it)" in where
    assert "| The old page, kept as the way back | `page/` (its template, fonts and saved answers), `build_page.py`" in where


def test_the_sizes_of_the_two_pages_are_the_ones_the_size_script_wrote():
    """web/scripts/size.mjs wrote four files (their first lines say how). The newest, "round_2b", is of the build
    of the second round of 31 December 2026 with its last wording: the README's sizes are its numbers. The one
    of 25 December 2026 is of the build of the switch: the limits that CI holds are its sizes plus a tenth, and
    they did not change. Between them are the build of the first round of 31 December 2026 and, as "round_2",
    the second round's build before its last wording: each step made the page a little larger."""
    written = lambda day: (ROOT / "results" / f"page_size_{day}.txt").read_text(encoding="utf-8")
    size = lambda lines, name: int(re.search(rf"^{name} +(\d+) bytes", lines, re.M).group(1))
    now, before_the_last_wording = written("2026-12-31_round_2b"), written("2026-12-31_round_2")
    first_round, at_the_switch = written("2026-12-31"), written("2026-12-25")
    new, old, script, fonts = (size(now, name) for name in ("in all", "the old page", "JavaScript", "fonts"))
    text = part("## How it is built")
    assert f"A first visit loads {new:,} bytes, counted as a browser receives them: {script:,} of JavaScript and {fonts:,} of typefaces among them." in text
    assert (f"The old page was one hand-written file of {old:,} bytes "
            "([results/page_size_2026-12-31_round_2b.txt](results/page_size_2026-12-31_round_2b.txt), "
            "the build of the second round of 31 December 2026).") in text
    assert new > old, "the README says that the new page is the heavier one"
    assert size(at_the_switch, "in all") < size(first_round, "in all") < size(before_the_last_wording, "in all") < new
    # the limits that CI holds are the sizes of 25 December plus a tenth, rounded up to the next hundred
    assert ("its limits, which are the sizes of 25 December 2026 plus a tenth "
            "([results/page_size_2026-12-25.txt](results/page_size_2026-12-25.txt)).") in text
    limits = re.search(r"const LIMITS = \{ JavaScript: ([\d_]+), styles: ([\d_]+), fonts: ([\d_]+) \}",
                       (ROOT / "web" / "scripts" / "size.mjs").read_text(encoding="utf-8"))
    limits = [int(n.replace("_", "")) for n in limits.groups()]
    up = lambda bytes_: -(-bytes_ * 11 // 1000) * 100
    kinds = ("JavaScript", "styles", "fonts")
    assert limits == [up(size(at_the_switch, kind)) for kind in kinds]
    # and the newest build is inside them, though it is larger than the build of the switch
    assert all(size(at_the_switch, kind) <= size(now, kind) <= limit for kind, limit in zip(kinds, limits))


def test_every_script_of_the_repository_is_in_the_table_of_what_is_where():
    """In the rows of the table, not in the words around it. A script at the top by its name; a script of the package
    aqi/ by its full path, or by its name in a row that names its folder too: so the table says where it is."""
    section = readme().split("\n## What is where\n")[1].split("\n## ")[0]
    rows = [line for line in section.splitlines() if line.startswith("| ")]
    table = "\n".join(rows)
    assert sorted(p.name for p in ROOT.glob("*.py") if f"`{p.name}`" not in table) == []
    package = [p.relative_to(ROOT) for p in ROOT.glob("aqi/**/*.py") if p.name != "__init__.py"]
    named = [p for p in package if f"`{p}`" in table or any(f"`{p.parent}/`" in row and f"`{p.name}`" in row for row in rows)]
    assert len(package) > 30 and [str(p) for p in package if p not in named] == []
    assert "`models/`" in table and "`live.json`" in table and "`data/SHA256SUMS`" in table


def anchor(heading):
    """The address GitHub gives a heading: small letters, no punctuation, a hyphen for every blank."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def test_every_link_inside_the_readme_points_at_a_heading_or_a_file_that_is_there():
    text = readme()
    headings = {anchor(h) for h in re.findall(r"^#{1,6} (.+)$", text, re.M)}
    links = re.findall(r"\]\(([^)\s]+)\)", text)
    inside = [link[1:] for link in links if link.startswith("#")]
    files = [link for link in links if not link.startswith(("#", "http"))]
    assert len(inside) >= 12 and [a for a in inside if a not in headings] == []
    assert len(files) >= 30 and [f for f in files if not (ROOT / f).exists()] == []
