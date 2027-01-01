"""Rule L, as a report: Transport Nagar-Nigdi's live forecasts against OpenAQ's final values.

    python -m aqi.rule_l.rule_l --dry-run    # any day: is everything there? It changes nothing and works out no miss
    python -m aqi.rule_l.rule_l --run        # once, on 8 January 2027 or on a later day: the report

It is run by hand, without any AI. docs/runbook_8_jan.md says every command of the day and what to see.
The rule is in docs/decisions.md: 2026-12-18 (16), 2026-12-21 (5), 2026-12-23 (3), 2026-12-25 (3), and
2027-01-01, which fixed what is below.

The hours: Nigdi's target hours from 24 December 2026 00:00 to 6 January 2027 23:00 Indian time, 336 hours.
An hour counts if Nigdi's model wrote a forecast for it and OpenAQ gives a final value above 0 and below 985.
With fewer than 24 counted hours the report gives counts and no average.

What --run does, in this order:

  1. it refuses before 8 January 2027, 00:00 Indian time, a second time, and anywhere but on main;
  2. it reads our own forecasts for the 336 hours from the database, with a connection that can only read;
  3. it asks OpenAQ once for Nigdi's final values and saves them outside git, with their sha256;
  4. it writes our forecasts to a file that goes into git, and works out its sha256;
  5. only then it works out the numbers, from those two files;
  6. it writes results/rule_l.txt, the README's words, the two lines in data/SHA256SUMS, the two rows in
     data/README.md and a dated entry in docs/decisions.md.

If a step fails, nothing in the repository is changed. One thing can stay: once OpenAQ has answered, its values
are on this computer, outside git. A second try reads that file and does not ask OpenAQ again.

It prints counts, averages, names of files and sha256, and never a reading, a single miss or a secret.
"""

import argparse
import hashlib
import io
import os
import subprocess
import sys
import textwrap
import traceback

import pandas as pd

import openaq_client
from aqi.paths import ROOT

NIGDI, NAME, VERSION = 12236457, "Transport Nagar-Nigdi", "v3"
FIRST = pd.Timestamp("2026-12-24T00:00:00+05:30")           # the first target hour of the report
LAST = pd.Timestamp("2027-01-06T23:00:00+05:30")            # the last one: 336 hours in all
NOT_BEFORE = pd.Timestamp("2027-01-08T00:00:00+05:30")      # the first moment at which every hour is 24 hours old
HOUR, DAY = pd.Timedelta("1h"), pd.Timedelta("24h")
INDIA = "Asia/Kolkata"
AT_LEAST = 24                                               # fewer counted hours: counts only, no average
ABOVE, BELOW = 0, 985                                       # a value counts if it is above 0 and below 985
ASK_FROM, ASK_TO = "2026-12-22T12:00:00Z", "2027-01-07T00:00:00Z"     # wider than the hours: what is not asked for is dropped

# Where things are, from the top folder of the repository.
VALUES = "data/rule_l/openaq_12236457.csv"                  # OpenAQ's final values: git ignores this file
VALUES_NOTE = "data/rule_l/openaq_12236457.sha256"          # its sha256 and the moment OpenAQ was asked
FORECASTS = "data/rule_l_forecasts_12236457.csv"            # our own forecasts: in git
RESULT = "results/rule_l.txt"
README, DATA_README, SUMS, LOG = "README.md", "data/README.md", "data/SHA256SUMS", "docs/decisions.md"
WRITTEN = (README, DATA_README, SUMS, LOG, RESULT, FORECASTS)        # every file of the repository the run changes
SETTINGS = ("API_DATABASE_URL", "DATABASE_URL")             # the database, in this order: the role that can only read first

COLUMNS = ("target_time", "origin_time", "issued_at", "point", "lower", "upper", "tier")
QUERY = """
    SELECT target_time, origin_time, issued_at, point, lower, upper, tier
    FROM forecasts
    WHERE sensor_id = %s AND model_version = %s AND target_time >= %s AND target_time <= %s
    ORDER BY target_time
"""
COUNT = """
    SELECT count(*), count(DISTINCT target_time), min(target_time), max(target_time)
    FROM forecasts
    WHERE sensor_id = %s AND model_version = %s AND target_time >= %s AND target_time <= %s
"""

# The README's words (docs/decisions.md, 2027-01-01, d). On the day only the numbers in braces are filled in.
START = "<!-- rule L: the report's words, written by aqi/rule_l/rule_l.py (docs/decisions.md, 2027-01-01) -->"
END = "<!-- rule L: end -->"
NOT_RUN = ("**The report has not been run yet.** Vaibhav runs it by hand, once, on 8 January 2027 or on a later day "
           "([docs/runbook_8_jan.md](docs/runbook_8_jan.md)). With fewer than 24 counted hours it gives counts and no "
           "average.")
RUN_ON = ("**The report was run on {day}** ([results/rule_l.txt](results/rule_l.txt)). Of the 336 hours, Nigdi's "
          "model had written a forecast for {forecasts}.")
COUNTED = "For {counted} of them OpenAQ gave a final value that counts, above 0 and below 985."
AVERAGES = ("Over these {counted} hours the forecasts missed by {mae} µg/m³ on average, and forecast minus reading "
            "was {bias} on average. The 80% band held {inside} of the readings and was {width} µg/m³ wide on average.")
SAME = ("For {both} of these hours OpenAQ also gave a value that counts for the hour 24 hours before. On those the "
        'forecasts missed by {mae_both} and "same as now" by {same}.')
SAME_FEW = ("For {both} of these hours OpenAQ also gave a value that counts for the hour 24 hours before. That is "
            'fewer than 24, so no average is given for "same as now".')
FEW = ("That is fewer than 24, so the report gives counts and no average: over so few hours an average would give "
       "single readings away.")
NONE = ("For none of them did OpenAQ give a final value that counts, above 0 and below 985. So the report gives "
        "counts and no average.")
FROZEN_COUNT = "`python -m aqi.frozen` checks all {count}."

# The log entry of the day (the same entry of the log: "the log entry of the day").
ENTRY = """\
## {date}{number} — the report of rule L is run: Nigdi's live forecasts against OpenAQ's final values

**Run once, by hand** (Vaibhav, {day}), with `python -m aqi.rule_l.rule_l --run`, as fixed on 1 January 2027 (2027-01-01).

**Frozen before any miss was worked out.** OpenAQ was asked once, on {asked}, for Nigdi's hours from 23 December 2026 00:00 to 6 January 2027 23:00 Indian time. That file stays out of git. Our own forecasts for the 336 hours were exported from the table of forecasts.

`{sha_values}  data/rule_l/openaq_12236457.csv`

`{sha_forecasts}  data/rule_l_forecasts_12236457.csv`

**The counts.** Of the 336 hours, {forecasts} have a forecast of Nigdi's model, and {counted} of those have a final value above 0 and below 985.

**The result** is in `results/rule_l.txt` and in the README, in the words fixed on 1 January 2027. {case}

**What comes next:** the commit and the push of the report, then the tag v2.0 (`docs/runbook_8_jan.md`).
"""
CASE_AVERAGES = "With {counted} counted hours the report gives averages."
CASE_FEW = "With {counted} counted hours, fewer than 24, the report gives counts and no average."
CASE_NONE = "No hour counts, so the report gives counts and no average."

# The rows that data/README.md gets: every line of data/SHA256SUMS needs one there (tests/test_frozen.py).
FORECASTS_HEADING = "### The report of rule L"
VALUES_HEADING = "## Not in this repository: the PM2.5 measurements"
FORECASTS_ROW = ("| `rule_l_forecasts_12236457.csv` | Transport Nagar-Nigdi: our own forecasts for the 336 hours of rule "
                 "L's report, exported from the table of forecasts on {day}. Forecasts only, no measured value "
                 "([decisions](../docs/decisions.md), 2027-01-01) | `{sha}` |")
VALUES_ROW = ("| `rule_l/openaq_12236457.csv` | Transport Nagar-Nigdi: OpenAQ's final values for 23 December 2026 00:00 "
              "to 6 January 2027 23:00 Indian time, asked once on {day} for rule L's report | `{sha}` |")

# What was worked out on 25 December 2026 for Nigdi (docs/data_quality.md): the hours, in Indian time, and whether
# the gap at the source alone would leave the model with a forecast. The report sets what happened beside it.
WORKED_OUT = (
    ("2026-12-24T00:00", "2026-12-24T16:00", "a forecast"),
    ("2026-12-24T17:00", "2026-12-25T23:00", "no forecast"),
    ("2026-12-26T00:00", "2026-12-26T20:00", "no forecast"),
    ("2026-12-26T21:00", "2026-12-27T20:00", "no forecast"),
    ("2026-12-27T21:00", "2026-12-30T16:00", "a forecast"),
    ("2026-12-30T17:00", "2027-01-01T20:00", "no forecast"),
    ("2027-01-01T21:00", "2027-01-06T23:00", "a forecast"),
)


class Stop(Exception):
    """Something is not as the report needs it. Nothing in the repository is changed."""


# ----------------------------------------------------------------------------- hours and days
def window():
    """The 336 target hours, as stamps in UTC. An hour is named by its start."""
    return pd.date_range(FIRST, LAST, freq="h").tz_convert("UTC")


def asked_hours():
    """The hours OpenAQ is asked for: the 336, and the 24 before them, which "same as now" needs."""
    return pd.date_range(FIRST - DAY, LAST, freq="h").tz_convert("UTC")


def stamp(moment):
    return pd.Timestamp(moment).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def day_of(moment):
    """8 January 2027: the day in India."""
    local = pd.Timestamp(moment).tz_convert(INDIA)
    return f"{local.day} {local:%B %Y}"


def hour_of(moment):
    """24 December 17:00: an hour in Indian time."""
    local = pd.Timestamp(moment).tz_convert(INDIA)
    return f"{local.day} {local:%B %H:%M}"


def moment_of(moment):
    """Friday 8 January 2027, 10:15 Indian time."""
    local = pd.Timestamp(moment).tz_convert(INDIA)
    return f"{local:%A} {local.day} {local:%B %Y}, {local:%H:%M} Indian time"


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------- our own forecasts
def connect(environ=None):
    """(a connection that can only read, the name of the setting it came from). The role that can only read is
    tried first, then the owner's address in a session that can only read. No address and no error text is shown:
    both can hold a name or a password."""
    import psycopg2
    environ = os.environ if environ is None else environ
    names = [name for name in SETTINGS if environ.get(name)]
    if not names:
        raise Stop(f"the file .env has neither {SETTINGS[0]} nor {SETTINGS[1]}: the database cannot be reached")
    kinds = []
    for name in names:
        try:
            conn = psycopg2.connect(environ[name], connect_timeout=30)
            conn.set_session(readonly=True)
            return conn, name
        except Exception as problem:                 # whatever it is: its text is not shown
            kinds.append(f"{name}: {type(problem).__name__}")
    raise Stop(f"the database did not answer ({'; '.join(kinds)}). Is this computer online?")


def read_forecasts(conn):
    """Nigdi's forecasts for the 336 hours, as they were written. Read only."""
    with conn.cursor() as cur:
        cur.execute(QUERY, (NIGDI, VERSION, FIRST.to_pydatetime(), LAST.to_pydatetime()))
        rows = cur.fetchall()
    return pd.DataFrame([list(row) for row in rows], columns=list(COLUMNS))


def count_forecasts(conn):
    """(rows, different hours, the first hour, the last hour) of Nigdi's forecasts in the window. Read only."""
    with conn.cursor() as cur:
        cur.execute(COUNT, (NIGDI, VERSION, FIRST.to_pydatetime(), LAST.to_pydatetime()))
        return cur.fetchone()


def forecasts_text(table):
    """The file of our forecasts: one line per hour, every digit as it is in the table. No measured value."""
    lines = [",".join(COLUMNS)]
    for row in table.itertuples(index=False):
        times = [pd.Timestamp(moment) for moment in (row.target_time, row.origin_time, row.issued_at)]
        times = [moment.tz_localize("UTC") if moment.tzinfo is None else moment.tz_convert("UTC") for moment in times]
        lines.append(",".join([stamp(times[0]), stamp(times[1]), times[2].strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                               repr(float(row.point)), repr(float(row.lower)), repr(float(row.upper)), str(row.tier)]))
    return "\n".join(lines) + "\n"


def read_forecasts_text(text):
    table = pd.read_csv(io.StringIO(text))
    if list(table.columns) != list(COLUMNS):
        raise Stop("the file of our forecasts does not have the columns it should have")
    for column in ("target_time", "origin_time", "issued_at"):
        table[column] = pd.to_datetime(table[column], utc=True, format="ISO8601")
    hours = set(window())
    numbers = table[["point", "lower", "upper"]] = table[["point", "lower", "upper"]].astype(float)
    if table["target_time"].duplicated().any():
        raise Stop("two forecasts are for the same hour: the table has one forecast of a model for each hour")
    if not set(table["target_time"]) <= hours:
        raise Stop("a forecast is for an hour that is not one of the 336 hours of the report")
    if numbers.isna().any().any() or (numbers.abs() == float("inf")).any().any():
        raise Stop("a forecast has no number where it should have one")
    return table


# ----------------------------------------------------------------------------- OpenAQ's final values
def ask_openaq(pages=None):
    """Every hour OpenAQ has for Nigdi from 23 December 00:00 to 6 January 23:00 Indian time, asked once.
    The stamp is the start of the hour, as in our own table. Hours without a value are left out."""
    pages = openaq_client.iter_sensor_hours if pages is None else pages
    wanted = {stamp(hour) for hour in asked_hours()}
    rows = {}
    for page in pages(NIGDI, ASK_FROM, ASK_TO):
        for result in page["results"]:
            at = stamp(pd.Timestamp(result["period"]["datetimeFrom"]["utc"]))
            if result.get("value") is not None and at in wanted:
                quarters = (result.get("coverage") or {}).get("observedCount")
                rows[at] = (float(result["value"]), "" if quarters is None else int(quarters))
    if not rows:
        raise Stop("OpenAQ gave no hour with a value for Nigdi in these 15 days. That is not to be expected")
    return "ts,value,quarters\n" + "".join(f"{at},{value!r},{quarters}\n" for at, (value, quarters) in sorted(rows.items()))


def read_values_text(text):
    """OpenAQ's values by hour. The values stay inside this script: none is printed or written anywhere else."""
    table = pd.read_csv(io.StringIO(text))
    if list(table.columns) != ["ts", "value", "quarters"]:
        raise Stop("the file of OpenAQ's values does not have the columns it should have")
    table["ts"] = pd.to_datetime(table["ts"], utc=True, format="ISO8601")
    if table["ts"].duplicated().any():
        raise Stop("the file of OpenAQ's values has an hour twice")
    return table.set_index("ts")["value"].astype(float)


def saved_values(root):
    """(the text of OpenAQ's values, the moment it was asked) if an earlier try saved them, or None.
    A saved file that is not the one its note describes stops the work: nobody may change the truth."""
    path, note = root / VALUES, root / VALUES_NOTE
    if not path.exists():
        return None
    if not note.exists():
        raise Stop(f"{VALUES} is there without its note {VALUES_NOTE}. Do not delete either: see the runbook")
    sha, asked = note.read_text(encoding="utf-8").split()[:2]
    data = path.read_bytes()
    if sha256(data) != sha:
        raise Stop(f"{VALUES} is not the file that was saved when OpenAQ was asked: its sha256 differs from its note")
    return data.decode("utf-8"), pd.Timestamp(asked)


def save_values(root, text, asked):
    """OpenAQ's answer, outside git. The note first, then the file, each written whole or not at all."""
    folder = (root / VALUES).parent
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in ((VALUES_NOTE, f"{sha256(text)}  {stamp(asked)}  {VALUES}\n"), (VALUES, text)):
        unfinished = root / (name + ".unfinished")
        unfinished.write_text(content, encoding="utf-8")
        os.replace(unfinished, root / name)


# ----------------------------------------------------------------------------- the numbers
def three(number):
    text = f"{number:.3f}"
    return "0.000" if text == "-0.000" else text


def numbers_of(forecasts, values):
    """The counts, and from 24 counted hours on the averages. `forecasts` and `values` are read from the two
    frozen files. Nothing here is a single reading or a single miss."""
    table = forecasts.set_index("target_time").sort_index()
    given = values.reindex(table.index)
    counts = given > ABOVE
    counts &= given < BELOW
    found = {
        "hours": len(window()),
        "forecasts": len(table),
        "values_in_window": int(values.reindex(window()).notna().sum()),
        "no_value": int(given.isna().sum()),
        "too_low": int((given <= ABOVE).sum()),
        "too_high": int((given >= BELOW).sum()),
        "counted": int(counts.sum()),
    }
    scored, truth = table[counts], given[counts]
    before = pd.Series(values.reindex(scored["origin_time"]).to_numpy(), index=scored.index)
    both = (before > ABOVE) & (before < BELOW)
    found["both"] = int(both.sum())
    if found["counted"] >= AT_LEAST:
        miss = scored["point"] - truth
        inside = (truth >= scored["lower"]) & (truth <= scored["upper"])
        found.update(mae=three(miss.abs().mean()), bias=three(miss.mean()), inside=three(inside.mean()),
                     inside_hours=int(inside.sum()), width=f"{(scored['upper'] - scored['lower']).mean():.1f}")
        if found["both"] >= AT_LEAST:
            found.update(mae_both=three(miss[both].abs().mean()), same=three((before[both] - truth[both]).abs().mean()))
    local = table.index.tz_convert(INDIA)
    days = pd.date_range(FIRST.normalize(), LAST.normalize(), freq="D")
    found["by_day"] = [(f"{day.day} {day:%B}", int((local.normalize() == day).sum()),
                        int((counts & (local.normalize() == day)).sum())) for day in days]
    found["spans"] = []
    for first, last, worked_out in WORKED_OUT:
        first, last = pd.Timestamp(first, tz=INDIA), pd.Timestamp(last, tz=INDIA)
        hours = int((last - first) / HOUR) + 1
        seen = int(((local >= first) & (local <= last)).sum())
        found["spans"].append((f"{hour_of(first)} to {hour_of(last)}", hours, worked_out, seen))
    return found


def case_of(found):
    return "none" if found["counted"] == 0 else "few" if found["counted"] < AT_LEAST else "averages"


# ----------------------------------------------------------------------------- the words
def readme_words(found, day):
    """The README's words for this case: the fixed sentences, with the numbers filled in."""
    parts = [RUN_ON]
    case = case_of(found)
    if case == "none":
        parts.append(NONE)
    else:
        parts.append(COUNTED)
        parts += [FEW] if case == "few" else [AVERAGES, SAME if found["both"] >= AT_LEAST else SAME_FEW]
    return " ".join(parts).format(day=day, **{key: value for key, value in found.items() if key not in ("by_day", "spans")})


def wrapped(text):
    return textwrap.fill(text, width=110, break_long_words=False, break_on_hyphens=False)


def result_text(found, day, asked, shas):
    """results/rule_l.txt: counts, and from 24 counted hours on the averages. No single reading, no single miss."""
    lines = [
        "Rule L, as a report: Transport Nagar-Nigdi's live forecasts against OpenAQ's final values.",
        "Rule: docs/decisions.md, 2026-12-18 (16), 2026-12-21 (5), 2026-12-23 (3), 2026-12-25 (3) and 2027-01-01.",
        "Written once by: python -m aqi.rule_l.rule_l --run",
        "Counts and averages only: no single reading and no single miss is in this file.",
        "",
        f"run on: {day} (Indian time)",
        f"station: {NAME} (sensor {NIGDI}), model {VERSION}",
        "the hours: 24 December 2026 00:00 to 6 January 2027 23:00 Indian time",
        f"OpenAQ asked once, on: {day_of(asked)}",
        "",
        "== the counts",
        f"hours in the window: {found['hours']}",
        f"hours with a forecast of the model: {found['forecasts']}",
        f"hours of the window for which OpenAQ gave a value: {found['values_in_window']}",
        f"counted hours (a forecast, and a final value above 0 and below 985): {found['counted']}",
        f"hours with a forecast that do not count: {found['forecasts'] - found['counted']} "
        f"(no value: {found['no_value']}; a value of 0 or less: {found['too_low']}; a value of 985 or more: {found['too_high']})",
        "",
    ]
    case = case_of(found)
    if case == "averages":
        lines += [
            f"== the averages, over the {found['counted']} counted hours",
            f"MAE: {found['mae']}",
            f"forecast minus reading, on average: {found['bias']}",
            f"share of the readings inside the 80% band: {found['inside']} ({found['inside_hours']} of {found['counted']})",
            f"average width of the band: {found['width']}",
            "",
            '== "same as now": the reading of 24 hours before, repeated',
            f"counted hours whose hour 24 hours before also has a final value above 0 and below 985: {found['both']}",
        ]
        if found["both"] >= AT_LEAST:
            lines += [f"MAE of the model on these {found['both']} hours: {found['mae_both']}",
                      f'MAE of "same as now" on them: {found["same"]}']
        else:
            lines += [f'fewer than {AT_LEAST}: no average is given for "same as now"']
    elif case == "few":
        lines += [f"== no average: {found['counted']} counted hours are fewer than {AT_LEAST}",
                  "Over so few hours an average would give single readings away (docs/decisions.md, 2026-12-24 (6))."]
    else:
        lines += ["== no average: no hour counts"]
    lines += ["", "== by day (Indian time): hours with a forecast, counted hours"]
    lines += [f"{name:<12} {forecasts:>3} {counted:>3}" for name, forecasts, counted in found["by_day"]]
    lines += [f"{'in all':<12} {sum(day[1] for day in found['by_day']):>3} {sum(day[2] for day in found['by_day']):>3}"]
    lines += ["", "== what was worked out on 25 December 2026 for the gap at the source alone (docs/data_quality.md),",
              "   and what happened: the hours, what was worked out, the hours that got a forecast"]
    lines += [f"{name:<40} {hours:>3}  {worked_out:<11}  {seen:>3}" for name, hours, worked_out, seen in found["spans"]]
    lines += [f"{'in all':<40} {sum(span[1] for span in found['spans']):>3}  {'':<11}  {sum(span[3] for span in found['spans']):>3}"]
    lines += ["", "== the two files, frozen before any miss was worked out (sha256, file)"]
    lines += [f"{sha}  {name}" for name, sha in shas.items()]
    return "\n".join(lines) + "\n"


def entry_text(found, day, date, number, asked, shas):
    case = {"averages": CASE_AVERAGES, "few": CASE_FEW, "none": CASE_NONE}[case_of(found)]
    return ENTRY.format(date=date, number=number, day=day, asked=day_of(asked), sha_values=shas[VALUES],
                        sha_forecasts=shas[FORECASTS], forecasts=found["forecasts"], counted=found["counted"],
                        case=case.format(counted=found["counted"]))


# ----------------------------------------------------------------------------- the files that change
def list_of(text):
    """{name: sha256} from data/SHA256SUMS, which must be in the form aqi/frozen.py writes."""
    lines = [line.split(maxsplit=1) for line in text.splitlines() if line.strip()]
    listed = {name: sha for sha, name in lines}
    if text != list_text(listed):
        raise Stop(f"{SUMS} is not in its usual form")
    return listed


def list_text(listed):
    return "".join(f"{sha}  {name}\n" for name, sha in sorted(listed.items()))


def readme_place(text):
    """(before, the words between the two marks, after). The marks are in the README once each."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise Stop(f"{README} does not have the place for the report's words")
    before, rest = text.split(START)
    between, after = rest.split(END)
    return before, between, after


def new_readme(text, words, count):
    before, between, after = readme_place(text)
    if " ".join(between.split()) != NOT_RUN:
        raise Stop(f"{README} does not say any more that the report has not been run")
    said = [FROZEN_COUNT.format(count=number) for number in (count - 2, count)]
    if text.count(said[0]) != 1:
        raise Stop(f"{README} does not say once how many files `python -m aqi.frozen` checks")
    return (before + START + "\n" + wrapped(words) + "\n" + END + after).replace(said[0], said[1])


def with_row(text, heading, row):
    """The row as the last one of the first table under this heading."""
    lines = text.split("\n")
    if lines.count(heading) != 1:
        raise Stop(f"{DATA_README} does not have the heading {heading!r} once")
    at = lines.index(heading) + 1
    while at < len(lines) and not lines[at].startswith("|"):
        if lines[at].startswith("#"):
            raise Stop(f"{DATA_README} has no table under {heading!r}")
        at += 1
    if at == len(lines):
        raise Stop(f"{DATA_README} has no table under {heading!r}")
    while at < len(lines) and lines[at].startswith("|"):
        at += 1
    return "\n".join(lines[:at] + [row] + lines[at:])


def new_log(text, entry):
    return text.rstrip("\n") + "\n\n" + entry


def heading_number(log, date):
    """'' for the first entry of a day, ' (2)' for the second, and so on, as the log numbers its entries."""
    already = sum(line.startswith(f"## {date} ") for line in log.splitlines())
    return f" ({already + 1})" if already else ""


def write_all(root, new):
    """Write every file, or none: if one cannot be written, all are put back as they were."""
    old = {name: (root / name).read_bytes() if (root / name).exists() else None for name in new}
    try:
        for name, text in new.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            unfinished = root / (name + ".unfinished")
            unfinished.write_text(text, encoding="utf-8")
            os.replace(unfinished, root / name)
        for name, text in new.items():
            if (root / name).read_text(encoding="utf-8") != text:
                raise Stop(f"{name} is not on the disk as it was written")
    except BaseException:
        put_back(root, old)
        raise


def put_back(root, old):
    for name, data in old.items():
        (root / (name + ".unfinished")).unlink(missing_ok=True)
        if data is None:
            (root / name).unlink(missing_ok=True)
        else:
            (root / name).write_bytes(data)


# ----------------------------------------------------------------------------- git, asked by the script
def git(root, *words):
    done = subprocess.run(["git", "-C", str(root), *words], capture_output=True, text=True)
    if done.returncode not in (0, 1):
        raise Stop(f"git did not answer: git {' '.join(words[:2])}")
    return done.returncode, done.stdout.strip()


def state_of(root, ask=git):
    """What the run needs of the repository, as (what, is it so, what to do). Nothing is changed."""
    _, branch = ask(root, "rev-parse", "--abbrev-ref", "HEAD")
    _, changed = ask(root, "status", "--porcelain", "--", *WRITTEN)
    ignores_values, _ = ask(root, "check-ignore", "-q", VALUES)
    ignores_forecasts, _ = ask(root, "check-ignore", "-q", FORECASTS)
    return [
        ("the branch is main", branch == "main", f"it is {branch}: type  git switch main"),
        ("the files the run will write have no change that is not committed", changed == "",
         "commit or undo these changes first: " + ", ".join(line[3:] for line in changed.splitlines())),
        (f"git ignores {VALUES}", ignores_values == 0, "the values must stay out of git: see .gitignore"),
        (f"git does not ignore {FORECASTS}", ignores_forecasts == 1, "our forecasts must go into git: see .gitignore"),
    ]


def files_of(root):
    """The same for the files: is each as the run needs it? Returns (lines as in state_of, the texts)."""
    texts, found = {}, []
    for name in (README, DATA_README, SUMS, LOG):
        path = root / name
        texts[name] = path.read_text(encoding="utf-8") if path.exists() else None
        found.append((f"{name} is there", texts[name] is not None, "the repository is not complete"))
    if None in texts.values():
        return found, texts

    def is_so(check):
        try:
            check()
            return True, ""
        except Stop as problem:
            return False, str(problem)

    def readme_waits():
        if " ".join(readme_place(texts[README])[1].split()) != NOT_RUN:
            raise Stop("the README does not say any more that the report has not been run")
        if texts[README].count(FROZEN_COUNT.format(count=len(list_of(texts[SUMS])))) != 1:
            raise Stop("the README does not say once how many files are frozen")

    def tables_wait():
        with_row(with_row(texts[DATA_README], FORECASTS_HEADING, "|"), VALUES_HEADING, "|")

    def list_waits():
        if {VALUES, FORECASTS} & set(list_of(texts[SUMS])):
            raise Stop("the two files of the report are in the list of frozen files already")

    found.append((f"{RESULT} is not there yet: the report has not been run", not (root / RESULT).exists(),
                  "the report has been run already. It runs once"))
    for what, check in ((f"{README} has the place for the report's words, and says that it has not been run", readme_waits),
                        (f"{DATA_README} has the two tables for the two frozen files", tables_wait),
                        (f"{SUMS} is in its usual form, without the report's two files", list_waits)):
        ok, problem = is_so(check)
        found.append((what, ok, problem))
    return found, texts


def must_hold(found):
    for what, ok, to_do in found:
        if not ok:
            raise Stop(f"{what}: NO. {to_do}")


# ----------------------------------------------------------------------------- the run
def run(root=ROOT, now=None, environ=None, connecting=connect, pages=None, ask=git, say=print):
    """The report, once. Returns 0. Raises Stop, or whatever went wrong, with the repository as it was."""
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now).tz_convert("UTC")
    if now < NOT_BEFORE:
        raise Stop(f"it is {moment_of(now)}. The report may run from 8 January 2027, 00:00 Indian time: "
                   "before that OpenAQ's values for the last hours are not final")
    if (root / RESULT).exists():
        raise Stop(f"{RESULT} is there: the report has been run already. It runs once")
    needs, texts = files_of(root)
    must_hold(needs + state_of(root, ask))
    day, date = day_of(now), f"{pd.Timestamp(now).tz_convert(INDIA):%Y-%m-%d}"

    say("1 of 5  our own forecasts for the 336 hours: asking the database, which is only read ...")
    conn, through = connecting(environ)
    try:
        table = read_forecasts(conn)
    finally:
        conn.close()
    text_forecasts = forecasts_text(table)
    read_forecasts_text(text_forecasts)                      # stops here if the table is not as it should be
    say(f"        {len(table)} forecasts, read through {through}")

    kept = saved_values(root)
    if kept:
        text_values, asked = kept
        say(f"2 of 5  OpenAQ was asked on {day_of(asked)}, by an earlier try. Its answer is read from {VALUES}:")
        say("        OpenAQ is not asked again")
    else:
        say("2 of 5  OpenAQ's final values: asking OpenAQ, once ...")
        try:
            text_values = ask_openaq(pages)
        except openaq_client.OpenAQError as problem:
            raise Stop(f"OpenAQ did not answer: {str(problem)[:160]}. Nothing was saved, so a new try may ask again")
        asked = now
        read_values_text(text_values)
        save_values(root, text_values, asked)
        say(f"        saved outside git: {VALUES}")

    say("3 of 5  the two files are frozen before any miss is worked out:")
    new = {FORECASTS: text_forecasts}
    write_all(root, new)
    try:
        shas = {VALUES: sha256((root / VALUES).read_bytes()), FORECASTS: sha256((root / FORECASTS).read_bytes())}
        for name, sha in shas.items():
            say(f"        {sha}  {name}")

        say("4 of 5  working out the numbers from these two files ...")
        found = numbers_of(read_forecasts_text((root / FORECASTS).read_text(encoding="utf-8")),
                           read_values_text((root / VALUES).read_text(encoding="utf-8")))
        listed = list_of(texts[SUMS])
        listed.update(shas)
        data_readme = with_row(texts[DATA_README], FORECASTS_HEADING, FORECASTS_ROW.format(day=day, sha=shas[FORECASTS]))
        data_readme = with_row(data_readme, VALUES_HEADING, VALUES_ROW.format(day=day_of(asked), sha=shas[VALUES]))
        rest = {
            RESULT: result_text(found, day, asked, shas),
            README: new_readme(texts[README], readme_words(found, day), len(listed)),
            SUMS: list_text(listed),
            DATA_README: data_readme,
            LOG: new_log(texts[LOG], entry_text(found, day, date, heading_number(texts[LOG], date), asked, shas)),
        }
        say("5 of 5  writing the result, the README's words, the list of frozen files and the log entry ...")
        write_all(root, rest)
    except BaseException:
        put_back(root, {FORECASTS: None})
        raise

    say("")
    say(f"DONE. The report is written: {RESULT}")
    say(f"   hours in the window:         {found['hours']}")
    say(f"   hours with a forecast:       {found['forecasts']}")
    say(f"   counted hours:               {found['counted']}")
    say("   the report gives:            " + {"averages": "averages", "few": "counts and no average (fewer than 24 counted hours)",
                                               "none": "counts and no average (no hour counts)"}[case_of(found)])
    say(f"   files that changed:          {', '.join(WRITTEN)}")
    say("Now go on in docs/runbook_8_jan.md, at the step after the run: check the result, then commit and push.")
    return 0


# ----------------------------------------------------------------------------- the dry run
def dry_run(root=ROOT, now=None, environ=None, connecting=connect, openaq=None, ask=git, say=print):
    """Is everything there that the run needs? Changes nothing, asks OpenAQ for no reading, works out no miss.
    Returns 0 if the run would work apart from the day, and 1 if something has to be put right first."""
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now).tz_convert("UTC")
    environ = os.environ if environ is None else environ
    openaq = (lambda: openaq_client._get(f"/parameters/{openaq_client.PM25_PARAMETER_ID}")) if openaq is None else openaq
    wrong = 0

    def line(what, ok, to_do=""):
        nonlocal wrong
        wrong += not ok
        say(f"{'ok ' if ok else 'NO '} {what}" + ("" if ok or not to_do else f"\n       {to_do}"))

    say("The dry run of the report of rule L. It changes nothing and works out no miss.")
    say(f"now: {moment_of(now)}")
    say("the real run is allowed from 8 January 2027, 00:00 Indian time: "
        + ("today it would be allowed" if now >= NOT_BEFORE else "today it would be refused, as it should be"))
    say("")
    found, _ = files_of(root)
    for what, ok, to_do in found + state_of(root, ask):
        line(what, ok, to_do)
    line("the file .env has OPENAQ_KEY", bool(environ.get("OPENAQ_KEY")), "OpenAQ cannot be asked without it")
    line(f"the file .env has {SETTINGS[0]} or {SETTINGS[1]}", any(environ.get(name) for name in SETTINGS),
         "the database cannot be reached without one of them")
    try:
        conn, through = connecting(environ)
        try:
            rows, hours, first, last = count_forecasts(conn)
        finally:
            conn.close()
        line(f"the database answers, through {through}, in a session that can only read", True)
        line(f"Nigdi's model ({VERSION}) has one forecast for each hour it wrote one for: {rows} forecasts for {hours} "
             f"of the 336 hours", rows == hours, "two forecasts for one hour: that cannot be")
        if rows:
            say(f"       the first is for {hour_of(first)}, the last for {hour_of(last)} (Indian time)")
        if now < LAST + HOUR:
            say("       the window is not over yet: more forecasts can still be written")
    except Stop as problem:
        line("the database answers", False, str(problem))
    try:
        openaq()
        line("OpenAQ answers with this key (asked for the description of PM2.5, not for a reading)", True)
    except Exception as problem:
        line("OpenAQ answers with this key", False, f"{type(problem).__name__}: {str(problem)[:160]}")
    say("")
    say("EVERYTHING IS READY for the real run, apart from the day." if not wrong and now < NOT_BEFORE else
        "EVERYTHING IS READY for the real run." if not wrong else
        f"NOT READY: {wrong} of the lines above say NO. Put them right, then start the dry run again.")
    return 1 if wrong else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rule L as a report: Nigdi's live forecasts against OpenAQ's final values.")
    step = parser.add_mutually_exclusive_group()
    step.add_argument("--dry-run", action="store_true", help="any day: check that everything is there; change nothing")
    step.add_argument("--run", action="store_true", help="once, on 8 January 2027 or later: the report")
    parser.add_argument("--details", action="store_true", help="after an error nobody planned for: show where it happened")
    args = parser.parse_args(argv)
    if not (args.dry_run or args.run):
        parser.print_help()
        return 0
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")                       # the settings, for this script alone: no value of it is shown
    try:
        return run() if args.run else dry_run()
    except Stop as problem:
        print(f"STOPPED: {problem}")
    except KeyboardInterrupt:
        print("STOPPED by Ctrl-C.")
    except Exception as problem:                     # its text is not shown: it could hold a value or an address
        print(f"STOPPED by an error nobody planned for, of the kind {type(problem).__name__}.")
        if args.details:                             # where it happened, line by line, without the error's own text
            traceback.print_tb(problem.__traceback__)
        else:
            print("To see where it happened, type the same command again with  --details  at its end.")
    print("Nothing in the repository was changed. docs/runbook_8_jan.md says what to do now.")
    if args.run and (ROOT / VALUES).exists():
        print(f"OpenAQ has answered, and its answer is kept in {VALUES}: a new try reads it and does not ask again.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
