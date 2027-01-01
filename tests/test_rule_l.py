"""Tests for the report of rule L, on made-up numbers. No database, no internet, no key, no Docker.

    pytest tests/test_rule_l.py -v

The script runs once, by hand, on a day without any AI (docs/decisions.md, 2027-01-01). So every case is tried
here first: 24 counted hours or more, fewer than 24, none; every refusal; a failure at every step; the dry run.
The table of forecasts, OpenAQ, git and the clock are made up. The README, the list of frozen files and the
log are the repository's real ones, copied into an empty folder: the run changes the copies.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from aqi import frozen
from aqi.rule_l import rule_l
from openaq_client import OpenAQError

ROOT = Path(__file__).resolve().parents[1]
HOURS = rule_l.window()                                     # the 336 hours of the report
ON_THE_DAY = pd.Timestamp("2027-01-08T10:15:00+05:30")
KEPT = (rule_l.README, rule_l.DATA_README, rule_l.SUMS, rule_l.LOG, rule_l.CLAUDE)
AVERAGES = ("mae", "bias", "inside", "inside_hours", "width", "mae_both", "same")
WITH_A_READING_AND_AN_ADDRESS = "a value of 41.37 at postgresql://owner:0wnerpass@db.example"      # an error's text


def forecasts_for(targets, point=50.0, lower=45.0, upper=65.0):
    """Rows as the table of forecasts gives them: each written 24 hours before its hour, by the full model."""
    return [(hour.to_pydatetime(), (hour - rule_l.DAY).to_pydatetime(),
             (hour - rule_l.DAY + pd.Timedelta("31min")).to_pydatetime(), point, lower, upper, "full") for hour in targets]


def made_up(counted, before=70.0, low=40.0, high=64.0):
    """MADE UP: forecasts of 50 with a band of 45 to 65 for the first `counted` + 6 hours. The first `counted` hours
    have a final value, by turns `low` and `high`. Of the six others two have none, two have 0 and -1, two have 985
    and 1200. Every hour of the day before the window has the value `before`, or none if `before` is None."""
    targets = list(HOURS[:counted + 6])
    values = {hour: (low if place % 2 == 0 else high) for place, hour in enumerate(targets[:counted])}
    values.update(zip(targets[counted + 2:], (0.0, -1.0, 985.0, 1200.0)))
    if before is not None:
        values.update({hour: before for hour in rule_l.asked_hours()[:24]})
    return forecasts_for(targets), values


class Table:
    """The database, made up: it gives the rows it was made with and counts what it was asked."""

    def __init__(self, rows):
        self.rows, self.asked, self.closed = rows, [], False

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *problem):
        return False

    def execute(self, sql, values):
        self.asked.append((" ".join(sql.split()), values))

    def fetchall(self):
        return self.rows

    def close(self):
        self.closed = True


class World:
    """What the script meets outside itself, all of it made up: the table of forecasts, OpenAQ, git, the clock."""

    def __init__(self, root, rows, values, now=ON_THE_DAY):
        self.root, self.values, self.now = root, values, now
        self.table, self.said, self.openaq_asked, self.openaq_fails = Table(rows), [], 0, None
        self.branch, self.changed = "main", ""

    def connecting(self, environ=None):
        return self.table, "API_DATABASE_URL"

    def pages(self, sensor, start, end):
        self.openaq_asked += 1
        if self.openaq_fails:
            raise self.openaq_fails
        found = [{"value": value, "coverage": {"observedCount": 4},
                  "period": {"datetimeFrom": {"utc": rule_l.stamp(hour)}, "datetimeTo": {"utc": rule_l.stamp(hour + rule_l.HOUR)}}}
                 for hour, value in self.values.items()]
        for first in range(0, len(found), 100):
            yield {"results": found[first:first + 100]}

    def git(self, root, *words):
        if words[0] == "rev-parse":
            return 0, self.branch
        if words[0] == "status":
            return 0, self.changed
        return (0 if words[-1] == rule_l.VALUES else 1), ""            # check-ignore: 0 means ignored

    def run(self):
        return rule_l.run(root=self.root, now=self.now, environ={}, connecting=self.connecting, pages=self.pages,
                          ask=self.git, say=self.said.append)

    def dry_run(self, environ, openaq=lambda: {"results": []}):
        return rule_l.dry_run(root=self.root, now=self.now, environ=environ, connecting=self.connecting, openaq=openaq,
                              ask=self.git, say=self.said.append)

    def shown(self):
        return "\n".join(self.said)


def copy_of_the_repository(root):
    """The files of the repository that the run changes, copied into an empty folder, as they are before the run."""
    for name in KEPT:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, root / name)
    (root / "results").mkdir()
    return as_before_the_run(root)


def as_before_the_run(root):
    """Once the report has been run, the repository's files hold it, and these tests still have to pass: they run
    in CI at every push. So the copies are put back, each file on its own: the README says again that the report
    has not been run, the two files are out of the list of frozen files and of its table, the log is without
    the day's entry, and the two places that the run also writes (what is left, in the README; point 1 of what
    waits, in CLAUDE.md) say again what they say before the run. A file that is as before the run already is left
    as it is."""
    readme = (root / rule_l.README).read_text(encoding="utf-8")
    head, between, tail = rule_l.readme_place(readme)
    if " ".join(between.split()) != rule_l.NOT_RUN:
        count = int(re.search(r"`python -m aqi\.frozen` checks all (\d+)\.", readme).group(1))
        readme = head + rule_l.START + "\n" + rule_l.wrapped(rule_l.NOT_RUN) + "\n" + rule_l.END + tail
        readme = readme.replace(rule_l.FROZEN_COUNT.format(count=count), rule_l.FROZEN_COUNT.format(count=count - 2))
        (root / rule_l.README).write_text(readme, encoding="utf-8")
    listed = rule_l.list_of((root / rule_l.SUMS).read_text(encoding="utf-8"))
    if {rule_l.VALUES, rule_l.FORECASTS} & set(listed):
        for name in (rule_l.VALUES, rule_l.FORECASTS):
            listed.pop(name, None)
        (root / rule_l.SUMS).write_text(rule_l.list_text(listed), encoding="utf-8")
    table = (root / rule_l.DATA_README).read_text(encoding="utf-8")
    mine = ("| `rule_l_forecasts_12236457.csv` |", "| `rule_l/openaq_12236457.csv` |")
    without = "\n".join(row for row in table.split("\n") if not row.startswith(mine))
    if without != table:
        (root / rule_l.DATA_README).write_text(without, encoding="utf-8")
    log = (root / rule_l.LOG).read_text(encoding="utf-8")
    entry = re.search(r"^## \d{4}-\d\d-\d\d(?: \(\d+\))? — the report of rule L is run: .*?(?=^## |\Z)", log, re.M | re.S)
    if entry:
        (root / rule_l.LOG).write_text(log[:entry.start()].rstrip("\n") + "\n" + log[entry.end():], encoding="utf-8")
    head, between, tail = rule_l.left_place((root / rule_l.README).read_text(encoding="utf-8"))
    if " ".join(between.split()) != rule_l.LEFT_BEFORE:
        (root / rule_l.README).write_text(head + rule_l.LEFT_START + "\n" + rule_l.wrapped(rule_l.LEFT_BEFORE) + "\n"
                                          + rule_l.LEFT_END + tail, encoding="utf-8")
    head, between, tail = rule_l.point_place((root / rule_l.CLAUDE).read_text(encoding="utf-8"))
    if " ".join(between.split()) != rule_l.POINT_BEFORE:
        (root / rule_l.CLAUDE).write_text(head + rule_l.POINT_START + "\n" + rule_l.wrapped(rule_l.POINT_BEFORE, "  ", "     ")
                                          + "\n  " + rule_l.POINT_END + tail, encoding="utf-8")
    return root


@pytest.fixture
def repo(tmp_path):
    return copy_of_the_repository(tmp_path / "repository")


def files_in(root):
    """Every file under the folder, with its bytes: to see what a run changed."""
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


def words_of(root, name=rule_l.README):
    return " ".join((root / name).read_text(encoding="utf-8").split())


def outside_the_places(readme):
    """The README without what stands in its two places: there the run changes one number and nothing else."""
    head, _, tail = rule_l.readme_place(readme)
    middle, _, end = rule_l.left_place(tail)
    return head, middle, end


# ------------------------------------------------------------------ what is fixed
def test_the_hours_are_the_336_from_24_december_to_6_january_indian_time_and_the_station_is_nigdi_with_its_live_model():
    assert len(HOURS) == 336 and len(set(HOURS)) == 336
    assert [rule_l.hour_of(HOURS[0]), rule_l.hour_of(HOURS[-1])] == ["24 December 00:00", "6 January 23:00"]
    assert [rule_l.stamp(HOURS[0]), rule_l.stamp(HOURS[-1])] == ["2026-12-23T18:30:00Z", "2027-01-06T17:30:00Z"]
    asked = rule_l.asked_hours()                              # the 24 hours before them too, for "same as now"
    assert len(asked) == 360 and rule_l.hour_of(asked[0]) == "23 December 00:00" and list(asked[24:]) == list(HOURS)
    assert rule_l.ASK_FROM < rule_l.stamp(asked[0]) and rule_l.stamp(asked[-1] + rule_l.HOUR) < rule_l.ASK_TO
    assert rule_l.moment_of(rule_l.NOT_BEFORE) == "Friday 8 January 2027, 00:00 Indian time"
    assert rule_l.NOT_BEFORE - (HOURS[-1] + rule_l.HOUR) == rule_l.DAY          # the last hour has ended 24 hours before
    live = json.loads((ROOT / "models" / "live.json").read_text(encoding="utf-8"))["serve"][str(rule_l.NIGDI)]
    model = json.loads((ROOT / live).read_text(encoding="utf-8"))
    assert (model["sensor_id"], model["version"], model["horizon_hours"]) == (rule_l.NIGDI, rule_l.VERSION, 24)
    assert all(str(rule_l.NIGDI) in name for name in (rule_l.VALUES, rule_l.VALUES_NOTE, rule_l.FORECASTS))
    assert (rule_l.AT_LEAST, rule_l.ABOVE, rule_l.BELOW) == (24, 0, 985)


def test_the_readmes_words_and_the_form_of_the_days_log_entry_are_the_ones_the_log_fixed_on_1_january():
    log = " ".join((ROOT / rule_l.LOG).read_text(encoding="utf-8").replace("\n  > ", "\n").replace("\n> ", "\n").split())
    fixed = [rule_l.NOT_RUN, rule_l.RUN_ON, rule_l.COUNTED, rule_l.AVERAGES, rule_l.SAME, rule_l.SAME_FEW, rule_l.FEW,
             rule_l.NONE, rule_l.CASE_AVERAGES, rule_l.CASE_FEW, rule_l.CASE_NONE,
             rule_l.LEFT_BEFORE, rule_l.LEFT_AFTER, rule_l.POINT_BEFORE, rule_l.POINT_AFTER]       # the last four: 2027-01-01 (3)
    assert [words for words in fixed if words not in log] == []
    entry = " ".join(rule_l.ENTRY.replace("{date}{number}", "{date}").replace("\n", " ").split())
    assert entry in log.replace(" > ", " ")
    assert "## 2027-01-01 — the report of 8 January runs without any AI" in (ROOT / rule_l.LOG).read_text(encoding="utf-8")
    assert "## 2027-01-01 (3) — my answers on the report script" in (ROOT / rule_l.LOG).read_text(encoding="utf-8")


def test_the_table_of_25_december_is_the_one_in_the_document_on_the_datas_quality():
    document = (ROOT / "docs" / "data_quality.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| (\d+ \w+ \d\d:\d\d) to (\d+ \w+ \d\d:\d\d)\s+\| (\d+)\s+\| [^|]+\| (full|no forecast)\s+\|$", document, re.M)
    mine = []
    for first, last, worked_out in rule_l.WORKED_OUT:
        first, last = pd.Timestamp(first, tz=rule_l.INDIA), pd.Timestamp(last, tz=rule_l.INDIA)
        hours = int((last - first) / rule_l.HOUR) + 1
        mine.append((rule_l.hour_of(first), rule_l.hour_of(last), str(hours), "full" if worked_out == "a forecast" else worked_out))
    assert len(rows) == 7 and mine == rows and sum(int(row[2]) for row in rows) == 336
    assert sum(int(row[2]) for row in rows if row[3] == "no forecast") == 128


# ------------------------------------------------------------------ what counts, and the numbers
def numbers(rows, values):
    """The numbers as the run works them out: from the two files' texts, read again."""
    table = pd.DataFrame([list(row) for row in rows], columns=list(rule_l.COLUMNS))
    given = "ts,value,quarters\n" + "".join(f"{rule_l.stamp(hour)},{value!r},4\n" for hour, value in sorted(values.items()))
    return rule_l.numbers_of(rule_l.read_forecasts_text(rule_l.forecasts_text(table)), rule_l.read_values_text(given))


def test_an_hour_counts_with_a_forecast_and_a_final_value_above_0_and_below_985():
    rows = forecasts_for(HOURS[:8])
    values = dict(zip(HOURS[:10], (0.1, 984.9, 0.0, -3.0, 985.0, 2000.0, 50.0)))       # the eighth hour has no value
    values[HOURS[8]] = values[HOURS[9]] = 50.0                                          # and two hours have no forecast
    found = numbers(rows, values)
    assert (found["hours"], found["forecasts"], found["counted"]) == (336, 8, 3)
    assert (found["no_value"], found["too_low"], found["too_high"]) == (1, 2, 2)
    assert found["values_in_window"] == 9 and found["forecasts"] - found["counted"] == 1 + 2 + 2
    assert found["by_day"][0] == ("24 December", 8, 3) and len(found["by_day"]) == 14
    assert sum(day[1] for day in found["by_day"]) == 8 and sum(day[2] for day in found["by_day"]) == 3


def test_the_averages_are_the_ones_worked_out_by_hand():
    # 24 counted hours: forecasts of 50, band 45 to 65; the values are 40 and 64 by turns; the day before, 70 each hour
    found = numbers(*made_up(24))
    assert (found["forecasts"], found["counted"], found["both"]) == (30, 24, 24)
    assert found["mae"] == "12.000"                 # 10 and 14 by turns
    assert found["bias"] == "-2.000"                # +10 and -14 by turns: the forecasts were a little low
    assert (found["inside"], found["inside_hours"]) == ("0.500", 12)       # 64 is inside 45 to 65, 40 is not
    assert found["width"] == "20.0"
    assert (found["mae_both"], found["same"]) == ("12.000", "18.000")      # |70 - 40| and |70 - 64| by turns
    # the edges of the band are inside it, as in the live record
    edge = numbers(forecasts_for(HOURS[:24]), {hour: (45.0 if place % 2 else 65.0) for place, hour in enumerate(HOURS[:24])})
    assert edge["inside"] == "1.000" and edge["both"] == 0
    # a bias that rounds to nothing is written without a sign
    assert rule_l.three(-0.0004) == "0.000" and rule_l.three(-0.0005) == "-0.001"


def test_with_fewer_than_24_counted_hours_there_are_counts_and_no_average_and_24_are_enough():
    for counted, averages in ((0, False), (1, False), (23, False), (24, True), (200, True)):
        found = numbers(*made_up(counted))
        assert found["counted"] == counted and all((key in found) == averages for key in AVERAGES), counted
        assert rule_l.case_of(found) == ("none" if counted == 0 else "averages" if averages else "few")
        text = rule_l.result_text(found, "8 January 2027", ON_THE_DAY, {rule_l.VALUES: "a" * 64, rule_l.FORECASTS: "b" * 64})
        assert ("MAE" in text) == averages and ("no average" in text) == (not averages)
        if not averages:                            # no number with a decimal point anywhere: counts only
            assert re.findall(r"\d\.\d", text + rule_l.readme_words(found, "8 January 2027")) == []


def test_same_as_now_needs_24_hours_of_its_own_and_a_value_that_counts_24_hours_before():
    # 30 counted hours and no value on the day before the window: only the last 6 have a value 24 hours before
    found = numbers(*made_up(30, before=None))
    assert (found["counted"], found["both"]) == (30, 6) and "mae" in found
    assert "mae_both" not in found and "same" not in found
    words = rule_l.readme_words(found, "8 January 2027")
    assert words.endswith('For 6 of these hours OpenAQ also gave a value that counts for the hour 24 hours before. '
                          'That is fewer than 24, so no average is given for "same as now".')
    # a value of 985 the day before is no "now" to repeat
    assert numbers(*made_up(24, before=985.0))["both"] == 0
    # with values on the day before: 24 hours look back at 70, and the 6 after them at the same value as their own
    found = numbers(*made_up(30))
    assert (found["both"], found["mae_both"], found["same"]) == (30, "12.000", "14.400")


def test_the_readmes_words_in_each_case_with_the_numbers_in_their_places():
    start = ("**The report was run on 8 January 2027** ([results/rule_l.txt](results/rule_l.txt)). Of the 336 hours, "
             "Nigdi's model had written a forecast for ")
    assert rule_l.readme_words(numbers(*made_up(30)), "8 January 2027") == (
        start + "36. For 30 of them OpenAQ gave a final value that counts, above 0 and below 985. Over these 30 hours the "
        "forecasts missed by 12.000 µg/m³ on average, and forecast minus reading was -2.000 on average. The 80% band "
        "held 0.500 of the readings and was 20.0 µg/m³ wide on average. For 30 of these hours OpenAQ also gave a value "
        'that counts for the hour 24 hours before. On those the forecasts missed by 12.000 and "same as now" by 14.400.')
    assert rule_l.readme_words(numbers(*made_up(5)), "8 January 2027") == (
        start + "11. For 5 of them OpenAQ gave a final value that counts, above 0 and below 985. That is fewer than 24, "
        "so the report gives counts and no average: over so few hours an average would give single readings away.")
    assert rule_l.readme_words(numbers(*made_up(0)), "8 January 2027") == (
        start + "6. For none of them did OpenAQ give a final value that counts, above 0 and below 985. So the report "
        "gives counts and no average.")
    assert rule_l.readme_words(numbers([], {}), "9 January 2027").startswith("**The report was run on 9 January 2027**")
    # the same words can be read back from the result file alone: that is how the README is held to it
    for counted, before in ((30, 70.0), (30, None), (24, 70.0), (23, 70.0), (1, 70.0), (0, 70.0)):
        found = numbers(*made_up(counted, before=before))
        result = rule_l.result_text(found, "9 January 2027", ON_THE_DAY, {rule_l.VALUES: "a" * 64, rule_l.FORECASTS: "b" * 64})
        assert said_by(result) == rule_l.readme_words(found, "9 January 2027"), (counted, before)


def said_by(result):
    """The README's words, worked out from the text of results/rule_l.txt and from nothing else."""
    def read(words, kind=str):
        line = re.search(rf"^{re.escape(words)}: (\S+)", result, re.M)
        return kind(line.group(1)) if line else None

    found = {"forecasts": read("hours with a forecast of the model", int),
             "counted": read("counted hours (a forecast, and a final value above 0 and below 985)", int),
             "both": read("counted hours whose hour 24 hours before also has a final value above 0 and below 985", int) or 0,
             "mae": read("MAE"), "bias": read("forecast minus reading, on average"),
             "inside": read("share of the readings inside the 80% band"), "width": read("average width of the band"),
             "mae_both": read(f"MAE of the model on these {read('counted hours whose hour 24 hours before also has a final value above 0 and below 985')} hours"),
             "same": read('MAE of "same as now" on them')}
    day = re.search(r"^run on: (\d+ \w+ \d{4}) \(Indian time\)$", result, re.M).group(1)
    return rule_l.readme_words({key: value for key, value in found.items() if value is not None}, day)


def test_the_readme_says_of_the_report_what_the_result_file_says():
    """Before the run: that the report has not been run, and no result file. After it: the fixed words, with the
    numbers of results/rule_l.txt and no others."""
    between = " ".join(rule_l.readme_place((ROOT / rule_l.README).read_text(encoding="utf-8"))[1].split())
    result = ROOT / rule_l.RESULT
    if result.exists():
        assert between == said_by(result.read_text(encoding="utf-8"))
        assert {rule_l.VALUES, rule_l.FORECASTS} <= set(frozen.read_list(ROOT / rule_l.SUMS)) and (ROOT / rule_l.FORECASTS).exists()
    else:
        assert between == rule_l.NOT_RUN and not (ROOT / rule_l.FORECASTS).exists()
        assert not {rule_l.VALUES, rule_l.FORECASTS} & set(frozen.read_list(ROOT / rule_l.SUMS))


# ------------------------------------------------------------------ the run
def test_the_run_writes_the_result_and_every_check_of_the_repository_still_holds(repo, monkeypatch):
    before = files_in(repo)
    world = World(repo, *made_up(30))
    assert world.run() == 0 and world.openaq_asked == 1 and world.table.closed
    after = files_in(repo)
    assert sorted(set(after) - set(before)) == [rule_l.VALUES, rule_l.VALUES_NOTE, rule_l.FORECASTS, rule_l.RESULT]
    assert sorted(name for name in before if before[name] != after[name]) == sorted(KEPT)
    assert [name for name in after if name.endswith(".unfinished")] == []

    # the database was only read, once, for Nigdi's model in the window
    [(sql, values)] = world.table.asked
    assert sql.startswith("SELECT ") and values[:2] == (rule_l.NIGDI, rule_l.VERSION)
    assert [rule_l.stamp(moment) for moment in values[2:]] == [rule_l.stamp(HOURS[0]), rule_l.stamp(HOURS[-1])]

    # the two files are in the list of frozen files, with a row each, and their sha256 is in the log
    shas = {name: rule_l.sha256(after[name]) for name in (rule_l.VALUES, rule_l.FORECASTS)}
    listed = rule_l.list_of(after[rule_l.SUMS].decode())
    assert len(listed) == len(rule_l.list_of(before[rule_l.SUMS].decode())) + 2 and all(listed[name] == sha for name, sha in shas.items())
    rows = [line for line in after[rule_l.DATA_README].decode().splitlines() if line.startswith("|")]
    assert [name for name, sha in listed.items()                              # as tests/test_frozen.py asks it
            if not any(f"`{name.removeprefix('data/')}`" in row and f"`{sha}`" in row for row in rows)] == []
    monkeypatch.setattr(frozen, "ROOT", repo)
    monkeypatch.setattr(frozen, "LIST", repo / rule_l.SUMS)
    monkeypatch.setattr(frozen, "LOG", repo / rule_l.LOG)
    assert [frozen.check(repo / name) for name in shas] == list(shas.values())
    assert after[rule_l.VALUES_NOTE].decode() == f"{shas[rule_l.VALUES]}  2027-01-08T04:45:00Z  {rule_l.VALUES}\n"

    # the README: the words of the case in their place, what is left in its place, one number changed, and nothing else
    text, old = after[rule_l.README].decode(), before[rule_l.README].decode()
    between = rule_l.readme_place(text)[1]
    assert " ".join(between.split()) == rule_l.readme_words(numbers(*made_up(30)), "8 January 2027")
    assert max(len(line) for line in between.splitlines()) <= 110
    counts = (f"checks all {len(listed) - 2}.", f"checks all {len(listed)}.")
    assert outside_the_places(text) == tuple(part.replace(*counts) for part in outside_the_places(old))
    assert "".join(outside_the_places(text)).count(counts[1]) == 1
    assert f"`python -m aqi.frozen` checks all {len(listed)}." in words_of(repo)
    assert set(re.findall(r"report of (\d+ \w+ \d{4})", words_of(repo))) == {"8 January 2027"}       # tests/test_readme.py

    # the log: the old text, and one new entry from the fixed form
    log, old = after[rule_l.LOG].decode(), before[rule_l.LOG].decode()
    assert log.startswith(old.rstrip("\n") + "\n\n## 2027-01-08 — the report of rule L is run: Nigdi's live forecasts")
    entry = log[len(old.rstrip("\n")):]
    assert "(Vaibhav, 8 January 2027)" in entry and "OpenAQ was asked once, on 8 January 2027," in entry
    assert "Of the 336 hours, 36 have a forecast of Nigdi's model, and 30 of those" in entry
    assert "With 30 counted hours the report gives averages." in entry and "{" not in entry

    # the result file: what the README says, and the two files with their sha256
    result = after[rule_l.RESULT].decode()
    for line in ("run on: 8 January 2027 (Indian time)", "hours in the window: 336", "hours with a forecast of the model: 36",
                 "counted hours (a forecast, and a final value above 0 and below 985): 30", "MAE: 12.000",
                 "forecast minus reading, on average: -2.000", "share of the readings inside the 80% band: 0.500 (15 of 30)",
                 "average width of the band: 20.0", "MAE of the model on these 30 hours: 12.000", 'MAE of "same as now" on them: 14.400',
                 "24 December   24  24", "25 December   12   6", "6 January      0   0",
                 "24 December 00:00 to 24 December 16:00    17  a forecast    17",
                 "24 December 17:00 to 25 December 23:00    31  no forecast   19",
                 "1 January 21:00 to 6 January 23:00       123  a forecast     0"):
        assert line in result, line
    assert all(f"{sha}  {name}" in result for name, sha in shas.items())
    assert re.findall(r"^in all +(\d+) +(\d+)$", result, re.M) == [("36", "30"), ("336", "36")]       # the sums of the two tables
    assert world.said[-1].startswith("Now go on in docs/runbook_8_jan.md") and "DONE. The report is written" in world.shown()

    # and put back, as these tests do it once the real report is in the repository: the files of before, again
    as_before_the_run(repo)
    assert all((repo / name).read_bytes() == before[name] for name in (rule_l.SUMS, rule_l.LOG, rule_l.DATA_README))
    assert all(words_of(repo, name) == " ".join(before[name].decode().split()) for name in (rule_l.README, rule_l.CLAUDE))
    once = files_in(repo)
    assert files_in(as_before_the_run(repo)) == once           # put back a second time: nothing more changes


def test_our_forecasts_go_into_git_as_they_were_written_and_hold_no_measured_value(repo):
    rows, values = made_up(30)
    rows[0] = rows[0][:3] + (47.12345678901234, 31.5, 70.25, "full")
    World(repo, rows, values).run()
    lines = (repo / rule_l.FORECASTS).read_text(encoding="utf-8").splitlines()
    assert lines[0] == "target_time,origin_time,issued_at,point,lower,upper,tier" and len(lines) == 1 + 36
    assert lines[1] == "2026-12-23T18:30:00Z,2026-12-22T18:30:00Z,2026-12-22T19:01:00.000000Z,47.12345678901234,31.5,70.25,full"
    # the values are in the other file, which git ignores, hour by hour as OpenAQ gave them
    given = (repo / rule_l.VALUES).read_text(encoding="utf-8").splitlines()
    assert given[0] == "ts,value,quarters" and given[1] == "2026-12-22T18:30:00Z,70.0,4" and len(given) == 1 + 24 + 34


def test_the_two_files_are_frozen_before_any_miss_is_worked_out(repo, monkeypatch):
    seen, real = {}, rule_l.numbers_of

    def watched(forecasts, values):
        seen.update(files_in(repo))
        seen["said"] = list(world.said)
        return real(forecasts, values)

    monkeypatch.setattr(rule_l, "numbers_of", watched)
    world = World(repo, *made_up(30))
    before = files_in(repo)
    world.run()
    # at that moment both files are on the disk, their sha256 has been said, and nothing else is written yet
    note = seen[rule_l.VALUES_NOTE].decode().split()[0]
    assert note == rule_l.sha256(seen[rule_l.VALUES]) and rule_l.RESULT not in seen
    assert f"        {note}  {rule_l.VALUES}" in seen["said"]
    assert f"        {rule_l.sha256(seen[rule_l.FORECASTS])}  {rule_l.FORECASTS}" in seen["said"]
    assert all(seen[name] == before[name] for name in KEPT)
    after = files_in(repo)                                    # and the two files are never touched again
    assert all(after[name] == seen[name] for name in (rule_l.VALUES, rule_l.VALUES_NOTE, rule_l.FORECASTS))


def test_the_run_refuses_before_8_january_a_second_time_off_main_and_over_a_change_that_is_not_committed(repo):
    before = files_in(repo)
    early = World(repo, *made_up(30), now=pd.Timestamp("2027-01-07T23:59:59+05:30"))
    with pytest.raises(rule_l.Stop, match="Thursday 7 January 2027, 23:59 Indian time. The report may run from 8 January 2027"):
        early.run()
    for change, words in ((dict(branch="report-8-jan"), "the branch is main: NO. it is report-8-jan"),
                          (dict(changed=" M README.md\n M docs/decisions.md"), "commit or undo these changes first: README.md, docs/decisions.md")):
        world = World(repo, *made_up(30))
        vars(world).update(change)
        with pytest.raises(rule_l.Stop, match=re.escape(words)):
            world.run()
        assert world.openaq_asked == 0 and world.table.asked == []
    assert files_in(repo) == before and early.openaq_asked == 0

    first = World(repo, *made_up(30), now=rule_l.NOT_BEFORE)               # the first moment that is allowed
    assert first.run() == 0
    done = files_in(repo)
    again = World(repo, *made_up(30))
    with pytest.raises(rule_l.Stop, match="the report has been run already. It runs once"):
        again.run()
    (repo / rule_l.RESULT).unlink()                           # and if somebody took the result away: the README knows
    with pytest.raises(rule_l.Stop, match="does not say any more that the report has not been run"):
        again.run()
    assert again.openaq_asked == 0 and again.table.asked == []
    assert files_in(repo) == {name: data for name, data in done.items() if name != rule_l.RESULT}


def test_a_step_that_fails_leaves_the_repository_as_it_was_and_the_next_try_does_not_ask_openaq_again(tmp_path, monkeypatch):
    for fails_at in ("numbers_of", "result_text", "new_readme", "new_claude", rule_l.SUMS, rule_l.LOG, rule_l.CLAUDE, "Ctrl-C"):
        after_a_failure_at(fails_at, copy_of_the_repository(tmp_path / fails_at.replace("/", "_")), monkeypatch)


def after_a_failure_at(fails_at, repo, monkeypatch):
    before = files_in(repo)
    world = World(repo, *made_up(30))
    with monkeypatch.context() as broken:
        if fails_at in (rule_l.SUMS, rule_l.LOG, rule_l.CLAUDE):       # the disk refuses one file while the results are written
            real = rule_l.os.replace

            def replace(source, target):
                if str(target).endswith(fails_at):
                    raise OSError("the disk is full")
                return real(source, target)

            broken.setattr(rule_l.os, "replace", replace)
        else:
            problem = KeyboardInterrupt() if fails_at == "Ctrl-C" else RuntimeError("something nobody planned for")

            def fails(*args, **more):
                raise problem

            broken.setattr(rule_l, "numbers_of" if fails_at == "Ctrl-C" else fails_at, fails)
        with pytest.raises((OSError, RuntimeError, KeyboardInterrupt)):
            world.run()
    # the repository is as it was. What stays is OpenAQ's answer, outside git, with its note
    after = files_in(repo)
    assert {name: data for name, data in after.items() if name not in (rule_l.VALUES, rule_l.VALUES_NOTE)} == before
    assert world.openaq_asked == 1 and rule_l.VALUES in after and rule_l.VALUES_NOTE in after

    later = World(repo, made_up(30)[0], {}, now=pd.Timestamp("2027-01-09T09:00:00+05:30"))       # OpenAQ would give nothing now
    assert later.run() == 0 and later.openaq_asked == 0
    assert "OpenAQ was asked on 8 January 2027, by an earlier try" in later.shown() and "OpenAQ is not asked again" in later.shown()
    result = (repo / rule_l.RESULT).read_text(encoding="utf-8")
    assert "run on: 9 January 2027 (Indian time)" in result and "OpenAQ asked once, on: 8 January 2027" in result and "MAE: 12.000" in result
    assert "**The report was run on 9 January 2027**" in words_of(repo)
    log = (repo / rule_l.LOG).read_text(encoding="utf-8")
    assert "\n## 2027-01-09 — the report of rule L is run" in log and "OpenAQ was asked once, on 8 January 2027," in log
    assert set(re.findall(r"report of (\d+ \w+ \d{4})", words_of(repo))) == {"8 January 2027"}


def test_when_openaq_does_not_answer_or_gives_nothing_nothing_is_saved_and_a_new_try_asks_again(repo):
    before = files_in(repo)
    world = World(repo, *made_up(30))
    world.openaq_fails = OpenAQError("Gave up on /sensors/12236457/hours after 3 attempts. Last: 503 server error")
    with pytest.raises(rule_l.Stop, match="OpenAQ did not answer: Gave up on .* Nothing was saved, so a new try may ask again"):
        world.run()
    empty = World(repo, made_up(30)[0], {})
    with pytest.raises(rule_l.Stop, match="OpenAQ gave no hour with a value for Nigdi"):
        empty.run()
    assert files_in(repo) == before
    world.openaq_fails = None
    assert world.run() == 0 and world.openaq_asked == 2


def test_a_saved_answer_of_openaq_that_was_changed_or_lost_its_note_stops_the_work(repo):
    world = World(repo, *made_up(30))
    text = rule_l.ask_openaq(world.pages)
    rule_l.save_values(repo, text, ON_THE_DAY)
    assert rule_l.saved_values(repo) == (text, pd.Timestamp("2027-01-08T04:45:00Z"))
    (repo / rule_l.VALUES).write_text(text.replace("40.0", "41.0"), encoding="utf-8")
    with pytest.raises(rule_l.Stop, match="is not the file that was saved when OpenAQ was asked"):
        world.run()
    (repo / rule_l.VALUES).write_text(text, encoding="utf-8")
    (repo / rule_l.VALUES_NOTE).unlink()
    with pytest.raises(rule_l.Stop, match="is there without its note"):
        world.run()
    assert world.openaq_asked == 1 and not (repo / rule_l.RESULT).exists()


def test_every_page_of_openaq_is_read_and_what_was_not_asked_for_is_dropped(repo):
    rows, values = made_up(150)                               # more than one page of the made-up OpenAQ
    values.update({HOURS[0] - 25 * rule_l.HOUR: 500.0, HOURS[-1] + rule_l.HOUR: 500.0, HOURS[200]: None})
    world = World(repo, rows, values)
    lines = rule_l.ask_openaq(world.pages).splitlines()
    assert lines[0] == "ts,value,quarters" and len(lines) == 1 + 24 + 150 + 4 and "500.0" not in "".join(lines)
    assert [line.split(",")[0] for line in lines[1:]] == sorted(line.split(",")[0] for line in lines[1:])
    assert world.openaq_asked == 1
    asked = []
    list(rule_l.ask_openaq(lambda *what: asked.append(what) or iter([{"results": [
        {"value": 12.5, "period": {"datetimeFrom": {"utc": "2026-12-23T18:30:00Z"}}}]}])).splitlines())
    assert asked == [(rule_l.NIGDI, rule_l.ASK_FROM, rule_l.ASK_TO)]


def test_forecasts_that_are_not_one_for_each_hour_of_the_window_stop_the_work_before_openaq_is_asked(repo):
    good = forecasts_for(HOURS[:30])
    outside = forecasts_for([HOURS[-1] + rule_l.HOUR])
    off_the_hour = forecasts_for([HOURS[3] + pd.Timedelta("10min")])
    no_number = [good[0][:3] + (float("nan"), 45.0, 65.0, "full")]
    for rows, words in ((good + good[:1], "two forecasts are for the same hour"), (good + outside, "not one of the 336 hours"),
                        (good + off_the_hour, "not one of the 336 hours"), (no_number + good[1:], "has no number")):
        world = World(repo, rows, made_up(30)[1])
        with pytest.raises(rule_l.Stop, match=words):
            world.run()
        assert world.openaq_asked == 0 and not (repo / rule_l.VALUES).exists() and world.table.closed


def test_no_reading_no_single_miss_and_no_secret_is_printed_or_written_into_the_repository(repo, monkeypatch):
    # MADE UP readings that no count and no average could be taken for: 41.37 and 63.91, and 71.53 the day before
    rows, values = made_up(30, before=71.53, low=41.37, high=63.91)
    world = World(repo, rows, values)
    secrets = {"OPENAQ_KEY": "key-SECRET-1234", "API_DATABASE_URL": "postgresql://reader:pa55word@db.example/aqi",
               "DATABASE_URL": "postgresql://owner:0wnerpass@db.example/aqi"}
    before = files_in(repo)
    assert world.dry_run(secrets) == 0 and world.run() == 0
    # what the run added to the repository: every new file but OpenAQ's values, and every new line of an old file
    written = ""
    for name, data in files_in(repo).items():
        old = set(before.get(name, b"").decode().splitlines())
        written += "" if name == rule_l.VALUES else "\n".join(line for line in data.decode().splitlines() if line not in old)
    for reading in ("41.37", "63.91", "71.53", "8.63", "13.91", "30.16", "7.62"):       # readings, and single misses
        assert reading not in world.shown() and reading not in written, reading
    assert "41.37" in (repo / rule_l.VALUES).read_text(encoding="utf-8")
    for average in ("MAE: 11.270", "on average: -2.640", 'MAE of "same as now" on them: 15.112', "missed by 11.270 µg/m³"):
        assert average in written, average                    # the averages are there
    for secret in ("SECRET", "pa55word", "0wnerpass", "db.example", "postgresql://"):
        assert secret not in world.shown() and secret not in written, secret

    # the real way to the database: the role that can only read first, and no address in what is said
    import psycopg2
    tried = []

    def refuses(address, **how):
        tried.append(address)
        raise psycopg2.OperationalError(f'connection to "{address}" failed: password authentication failed for user "owner"')

    monkeypatch.setattr(psycopg2, "connect", refuses)
    with pytest.raises(rule_l.Stop) as stopped:
        rule_l.connect(secrets)
    assert tried == [secrets["API_DATABASE_URL"], secrets["DATABASE_URL"]]
    assert str(stopped.value) == ("the database did not answer (API_DATABASE_URL: OperationalError; DATABASE_URL: "
                                  "OperationalError). Is this computer online?")
    with pytest.raises(rule_l.Stop, match="the file .env has neither API_DATABASE_URL nor DATABASE_URL"):
        rule_l.connect({"OPENAQ_KEY": "x"})

    class Opened:
        readonly = None

        def set_session(self, readonly):
            self.readonly = readonly

    monkeypatch.setattr(psycopg2, "connect", lambda address, **how: Opened())
    conn, through = rule_l.connect({"DATABASE_URL": secrets["DATABASE_URL"]})
    assert (conn.readonly, through) == (True, "DATABASE_URL")


# ------------------------------------------------------------------ the dry run
def test_the_dry_run_says_that_everything_is_ready_changes_nothing_and_works_out_no_miss(repo, monkeypatch):
    monkeypatch.setattr(rule_l, "numbers_of", lambda *what: pytest.fail("the dry run worked out a miss"))
    before = files_in(repo)
    world = World(repo, *made_up(30), now=pd.Timestamp("2027-01-02T09:30:00+05:30"))
    asked = []
    assert world.dry_run({"OPENAQ_KEY": "k", "DATABASE_URL": "d"}, openaq=lambda: asked.append("the description of PM2.5")) == 0
    assert files_in(repo) == before and world.openaq_asked == 0 and asked == ["the description of PM2.5"]
    assert world.table.closed and len(world.table.asked) == 1           # our forecasts, read as the real run reads them
    assert world.table.asked[0][0].startswith("SELECT target_time, origin_time, issued_at, point, lower, upper, tier FROM forecasts")
    shown = world.shown()
    for line in ("The dry run of the report of rule L. It changes nothing and works out no miss.",
                 "now: Saturday 2 January 2027, 09:30 Indian time",
                 "the real run is allowed from 8 January 2027, 00:00 Indian time: today it would be refused, as it should be",
                 "ok  results/rule_l.txt is not there yet: the report has not been run",
                 "ok  README.md has the place for the report's words, and says that it has not been run",
                 "ok  README.md has the place for what is left", "ok  CLAUDE.md is there",
                 "ok  CLAUDE.md has the place for point 1 of what waits",
                 "ok  data/README.md has the two tables for the two frozen files",
                 "ok  data/SHA256SUMS is in its usual form, without the report's two files",
                 "ok  the branch is main", "ok  the files the run will write have no change that is not committed",
                 "ok  git ignores data/rule_l/openaq_12236457.csv", "ok  git does not ignore data/rule_l_forecasts_12236457.csv",
                 "ok  the file .env has OPENAQ_KEY", "ok  the file .env has API_DATABASE_URL or DATABASE_URL",
                 "ok  the database answers, through API_DATABASE_URL, in a session that can only read",
                 "ok  Nigdi's model (v3) has 36 forecasts in the window, each for another one of the 336 hours, and each is as the run needs it",
                 "       the first is for 24 December 00:00, the last for 25 December 11:00 (Indian time)",
                 "       the window is not over yet: more forecasts can still be written",
                 "ok  OpenAQ answers with this key (asked for the description of PM2.5, not for a reading)",
                 "EVERYTHING IS READY for the real run, apart from the day."):
        assert line in shown.splitlines(), line
    assert "NO " not in shown and len([line for line in shown.splitlines() if line.startswith("ok ")]) == 20      # the runbook says 20
    on_the_day = World(repo, *made_up(30))
    assert on_the_day.dry_run({"OPENAQ_KEY": "k", "API_DATABASE_URL": "d"}) == 0
    assert "today it would be allowed" in on_the_day.shown() and on_the_day.said[-1] == "EVERYTHING IS READY for the real run."
    assert "the window is not over yet" not in on_the_day.shown()


def test_the_dry_run_names_everything_that_is_not_ready(repo):
    readme = (repo / rule_l.README).read_text(encoding="utf-8")
    world = World(repo, *made_up(30))
    world.branch, world.changed = "report-8-jan", " M README.md"
    (repo / rule_l.RESULT).write_text("there already\n", encoding="utf-8")
    (repo / rule_l.README).write_text((repo / rule_l.README).read_text(encoding="utf-8").replace(rule_l.END, ""), encoding="utf-8")
    world.connecting = lambda environ=None: (_ for _ in ()).throw(rule_l.Stop("the database did not answer (DATABASE_URL: OperationalError)"))

    def no_key():
        raise OpenAQError("401 Unauthorized. Your API key is missing or wrong.")

    assert world.dry_run({}, openaq=no_key) == 1
    shown = world.shown()
    for line in ("NO  results/rule_l.txt is not there yet: the report has not been run", "       the report has been run already. It runs once",
                 "NO  README.md has the place for the report's words, and says that it has not been run",
                 "NO  the branch is main", "       it is report-8-jan: type  git switch main",
                 "NO  the files the run will write have no change that is not committed", "       commit or undo these changes first: README.md",
                 "NO  the file .env has OPENAQ_KEY", "NO  the file .env has API_DATABASE_URL or DATABASE_URL",
                 "NO  the database answers", "       the database did not answer (DATABASE_URL: OperationalError)",
                 "NO  OpenAQ answers with this key", "       OpenAQError: 401 Unauthorized. Your API key is missing or wrong.",
                 "NOT READY: 8 of the lines above say NO. Put that right, then start the dry run again."):
        assert line in shown.splitlines(), line
    # forecasts that the real run would stop over are named by the dry run already, and one NO is said as one
    twice = World(repo, forecasts_for(HOURS[:3]) + forecasts_for(HOURS[:1]), {})
    (repo / rule_l.RESULT).unlink()
    twice.dry_run({"OPENAQ_KEY": "k", "DATABASE_URL": "d"})
    assert "NO  Nigdi's forecasts in the window are as the run needs them" in twice.shown().splitlines()
    assert "       two forecasts are for the same hour: the table has one forecast of a model for each hour" in twice.shown().splitlines()
    assert twice.said[-1] == "NOT READY: 2 of the lines above say NO. Put that right, then start the dry run again."
    none_yet = World(repo, [], {}, now=pd.Timestamp("2026-12-24T09:00:00+05:30"))
    (repo / rule_l.README).write_text(readme, encoding="utf-8")       # the README with its place for the words, again
    none_yet.branch = "report-8-jan"
    assert none_yet.dry_run({"OPENAQ_KEY": "k", "DATABASE_URL": "d"}) == 1
    assert "ok  Nigdi's model (v3) has 0 forecasts in the window, each for another one of the 336 hours, and each is as the run needs it" in none_yet.said
    assert none_yet.said[-1] == "NOT READY: 1 of the lines above says NO. Put that right, then start the dry run again."


# ------------------------------------------------------------------ nothing untrue after the run
NOT_ANY_MORE = re.compile(r"has not been run yet|The order of what is left: first the report|which Vaibhav runs by hand with|"
                          r"Vaibhav runs it himself|once the report has been run|Until the report is done|"
                          r"v2\.0 is not (?:set|tagged)|not tagged yet", re.I)


def test_after_the_run_no_sentence_says_any_more_that_the_report_is_left_or_waits_or_has_not_been_run(repo, tmp_path):
    """docs/decisions.md, 2027-01-01 (3). The run writes two more places, in fixed words: what is left, in the
    README, and point 1 of what waits, in CLAUDE.md. After it no document says that the report has not been run, is
    left or waits, or that the tag v2.0 is not set. What the run writes about the tag is true before the tag and
    after it. The log's dated entries and the runbook of the day are not read: they speak of their own day."""
    def untrue(text):
        return NOT_ANY_MORE.findall(" ".join(text.split()))

    documents = [path for path in sorted(ROOT.glob("docs/*.md")) if path.name not in ("decisions.md", "runbook_8_jan.md")]
    assert len(documents) > 5 and [path.name for path in documents if untrue(path.read_text(encoding="utf-8"))] == []

    def places(root):
        readme, claude = ((root / name).read_text(encoding="utf-8") for name in (rule_l.README, rule_l.CLAUDE))
        head, point, tail = rule_l.point_place(claude)
        return rule_l.left_place(readme)[1], point, [*outside_the_places(readme), head, tail,
                                                      (root / rule_l.DATA_README).read_text(encoding="utf-8")]

    # before the run the two places say that the report waits, in the words the log fixed, and only they say it
    left, point, rest = places(repo)
    assert [" ".join(left.split()), " ".join(point.split())] == [rule_l.LEFT_BEFORE, rule_l.POINT_BEFORE]
    assert untrue(left) and untrue(point) and [part[:40] for part in rest if untrue(part)] == []
    assert untrue(rule_l.NOT_RUN) and untrue(rule_l.LEFT_BEFORE) and untrue(rule_l.POINT_BEFORE)

    # after it, here on a later day and with few counted hours: the fixed words with the day, and nothing untrue
    before = files_in(repo)
    assert World(repo, *made_up(5), now=pd.Timestamp("2027-01-09T11:00:00+05:30")).run() == 0
    left, point, rest = places(repo)
    assert " ".join(left.split()) == rule_l.LEFT_AFTER.format(day="9 January 2027")
    assert " ".join(point.split()) == rule_l.POINT_AFTER.format(day="9 January 2027")
    assert point.startswith("\n  1. The report of rule L is run: Vaibhav ran it by hand on 9 January 2027.") and point.endswith("\n  ")
    assert max(len(line) for line in (left + point).splitlines()) <= 110 and "{" not in left + point
    assert untrue(left + point + (repo / rule_l.README).read_text(encoding="utf-8") + "".join(rest)) == []
    was = rule_l.point_place(before[rule_l.CLAUDE].decode())              # CLAUDE.md: point 1, and nothing else
    assert rest[3:5] == [was[0], was[2]]
    for words in (rule_l.LEFT_AFTER, rule_l.POINT_AFTER, rule_l.RUN_ON, rule_l.FEW, rule_l.NONE, rule_l.AVERAGES):
        assert untrue(words) == [], words

    # the repository itself says what its state is: before the real run, or after it with the day of the result file
    left, point, rest = places(ROOT)
    if (ROOT / rule_l.RESULT).exists():
        day = re.search(r"^run on: (\d+ \w+ \d{4}) \(Indian time\)$", (ROOT / rule_l.RESULT).read_text(encoding="utf-8"), re.M).group(1)
        assert [" ".join(left.split()), " ".join(point.split())] == [rule_l.LEFT_AFTER.format(day=day), rule_l.POINT_AFTER.format(day=day)]
        assert untrue((ROOT / rule_l.README).read_text(encoding="utf-8") + (ROOT / rule_l.CLAUDE).read_text(encoding="utf-8")) == []
    else:
        assert [" ".join(left.split()), " ".join(point.split())] == [rule_l.LEFT_BEFORE, rule_l.POINT_BEFORE]
        assert [part[:40] for part in rest if untrue(part)] == []

    # a mark that is missing stops the run before anything is changed, and the dry run names it
    for name, mark, what in ((rule_l.README, rule_l.LEFT_END, "README.md has the place for what is left"),
                             (rule_l.CLAUDE, rule_l.POINT_START, "CLAUDE.md has the place for point 1 of what waits")):
        other = copy_of_the_repository(tmp_path / f"without a mark in {name}")
        (other / name).write_text((other / name).read_text(encoding="utf-8").replace(mark, ""), encoding="utf-8")
        state, world = files_in(other), World(other, *made_up(5))
        with pytest.raises(rule_l.Stop, match=re.escape(f"{what}: NO. {name} does not have the place for ")):
            world.run()
        assert files_in(other) == state and world.openaq_asked == 0 and world.table.asked == []
        assert world.dry_run({"OPENAQ_KEY": "k", "DATABASE_URL": "d"}) == 1 and f"NO  {what}" in world.shown().splitlines()


# ------------------------------------------------------------------ the command, and git
def test_git_ignores_openaqs_values_and_takes_our_forecasts():
    ignored = [subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", name]).returncode
               for name in (rule_l.VALUES, rule_l.VALUES_NOTE, rule_l.FORECASTS)]
    assert ignored == [0, 0, 1]                               # 0: git ignores it. 1: git takes it
    assert [ok for _, ok, _ in rule_l.state_of(ROOT)[2:]] == [True, True]          # the script's own question to git


def test_the_command_says_what_went_wrong_in_plain_words_and_shows_no_error_text(monkeypatch, capsys):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *where: None)
    assert rule_l.main([]) == 0 and "--dry-run" in capsys.readouterr().out
    monkeypatch.setattr(rule_l, "dry_run", lambda: 0)
    assert rule_l.main(["--dry-run"]) == 0 and capsys.readouterr().out == ""

    def stops():
        raise rule_l.Stop("it is too early")

    def breaks():
        raise ValueError(WITH_A_READING_AND_AN_ADDRESS)

    monkeypatch.setattr(rule_l, "run", stops)
    assert rule_l.main(["--run"]) == 1
    assert capsys.readouterr().out.splitlines()[:2] == ["STOPPED: it is too early",
                                                        "Nothing in the repository was changed. docs/runbook_8_jan.md says what to do now."]
    monkeypatch.setattr(rule_l, "run", breaks)
    assert rule_l.main(["--run"]) == 1
    said = capsys.readouterr()
    assert said.out.splitlines()[:2] == ["STOPPED by an error nobody planned for, of the kind ValueError.",
                                         "To see where it happened, type the same command again with  --details  at its end."]
    assert "41.37" not in said.out + said.err and "0wnerpass" not in said.out + said.err
    assert rule_l.main(["--run", "--details"]) == 1
    said = capsys.readouterr()
    assert "in breaks" in said.err and "41.37" not in said.out + said.err and "0wnerpass" not in said.out + said.err
