"""Tests that tie the new page in web/ to the rest of the repository.

    pytest tests/test_web.py -v

The frontend has tests of its own in web/, run by Vitest. These need Python, or guard a rule of the repository:

- what the new page knows about the stations is what today's page lists;
- the page's words: a sentence of today's page is on the new page word for word, and a new sentence is there
  only with Vaibhav's yes, which the decisions log records (docs/decisions.md, 2026-12-24);
- the saved answers in web/fixtures hold no measured PM2.5 value. Readings stay out of git
  (docs/decisions.md, 2026-12-18 (5)).
"""

import html
import json
import re
from pathlib import Path

import build_page

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
TEXT = WEB / "src" / "text"
TODAY = ROOT / "page" / "template.html"          # today's page, as it is written
LOG = ROOT / "docs" / "decisions.md"
SAVED = sorted((WEB / "fixtures").rglob("*.json"))

# Every field a saved answer may hold. None of them is a reading. A field that is not in this list fails the
# test below: somebody must look at it before an answer with it is saved in git.
KNOWN_FIELDS = {
    # /stations
    "default", "stations[].sensor_id", "stations[].station", "stations[].model_version", "stations[].weather",
    # /status: the job, the TIME of the newest reading, and what is on file
    "status", "commit", "checked_at",
    "pipeline.last_ok_run", "pipeline.hours_since_ok_run", "pipeline.runs_last_24h", "pipeline.stale_after_hours",
    "data.sensor_id", "data.newest_reading", "data.hours_since_newest", "data.upstream_lag_after_hours",
    "forecasts.model_version", "forecasts.hours_ahead_on_file", "forecasts.newest_target", "forecasts.last_issued",
    # /forecast: our own forecasts
    "sensor_id", "station", "model_version", "horizon_hours", "band", "data_as_of", "generated_at",
    "forecasts[].target_time", "forecasts[].target_time_ist", "forecasts[].lead_hours", "forecasts[].point",
    "forecasts[].lower", "forecasts[].upper", "forecasts[].issued_at", "forecasts[].tier",
    # /stats: the record as averages over the checked hours, live and in the test
    *(f"{record}.{field}" for record in ("live", "live_by_tier[]", "live_by_version[]")
      for field in ("scored_hours", "mae", "bias", "coverage_80", "mean_width", "persistence_mae", "first_scored", "last_scored")),
    "live.note", "live_by_tier[].tier", "live_by_version[].model_version",
    "lead_time.forecasts_issued", "lead_time.mean_issue_delay_hours", "lead_time.mean_lead_hours", "lead_time.min_lead_hours",
    "availability_7d.hours_with_forecast", "availability_7d.hours", "availability_7d.share",
    "tiers[].name", "tiers[].features", "tiers[].needs_hours",
    *(f"tiers[].walk_forward.{field}" for field in (
        "features", "needs_hours", "usable_rows", "mae_folds", "persistence_folds", "n_common", "mae_common", "n_served",
        "mae_served", "persistence_served", "coverage", "worst_fold_coverage", "coverage_served", "width", "source")),
    "walk_forward.n_served", "walk_forward.mae_served", "walk_forward.persistence_served", "walk_forward.source",
    "trained_on.rows", "trained_on.from", "trained_on.through",
    # a refusal (HTTP 404)
    "detail",
}
A_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|\+00:00)")
AT_LEAST = 24          # a record in a saved answer is over no checked hour, or over at least this many


def fields_of(value, path=""):
    """Every (field, value) of an answer, a list's entries under "name[]"."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from fields_of(inner, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for inner in value:
            yield from fields_of(inner, path + "[]")
    else:
        yield path, value


def records_of(value):
    """Every record of checked forecasts in an answer: the dicts that say how many hours they are over."""
    if isinstance(value, dict):
        if "scored_hours" in value:
            yield value
        for inner in value.values():
            yield from records_of(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from records_of(inner)


def saved():
    return {path.relative_to(WEB).as_posix(): json.loads(path.read_text(encoding="utf-8")) for path in SAVED}


def as_read(markup):
    """Text as a reader meets it: `&amp;` and its like are characters, and a line break is a blank."""
    return re.sub(r"\s+", " ", html.unescape(markup)).strip()


def sentences(name):
    return json.loads((TEXT / name).read_text(encoding="utf-8"))


def test_the_stations_the_new_page_knows_are_the_ones_the_old_page_lists():
    known = json.loads((WEB / "src" / "text" / "stations.json").read_text(encoding="utf-8"))
    assert known == json.loads(build_page.stations())                 # from models/live.json and the model files
    assert [(s["name"], s["tiers"]) for s in known] == [("Pashan", 3), ("Transport Nagar-Nigdi", 1)]


# ------------------------------------------------------------------ the page's words
def test_every_fixed_sentence_of_the_new_page_is_on_todays_page_word_for_word():
    today = as_read(TODAY.read_text(encoding="utf-8"))
    fixed = sentences("fixed.json")
    assert len(fixed) >= 18
    not_there = {key: text for key, text in fixed.items() if text not in today}
    assert not not_there, f"not on today's page in these words: {not_there}"


def test_the_sentences_about_24_hour_averages_are_todays_paragraph_whole():
    footer = TODAY.read_text(encoding="utf-8").split("<footer>")[1].split("</footer>")[0]
    about_the_scale = [as_read(p) for p in re.findall(r"<p>(.*?)</p>", footer, re.S) if "24-hour averages" in p]
    note = sentences("fixed.json")["scaleNote"]
    assert about_the_scale == [note]                                  # the whole paragraph, and nothing added
    assert [part[:4] for part in note.split(". ")] == ["The ", "That", "Here"] and note.endswith("as a guide.")


def test_a_new_sentence_is_on_the_page_only_with_a_yes_that_the_log_records():
    """`approved.json` holds the sentences that today's page does not have and Vaibhav said yes to. Each is
    quoted in the decisions log, where the yes is written down. What still waits is in `drafts.json`."""
    log = as_read(LOG.read_text(encoding="utf-8"))
    approved, drafts, fixed = (sentences(name) for name in ("approved.json", "drafts.json", "fixed.json"))
    assert approved["specks"] == " specks: one for each microgram of fine dust that the forecast expects in a cubic metre of air."
    for key, text in approved.items():
        assert text.strip() in log, f"approved.json, {key}: the log does not quote it, so no yes is on record"
    every = [*approved.values(), *drafts.values(), *fixed.values()]
    assert len(set(every)) == len(every)                              # no sentence is in two of the three files


def test_what_is_reworded_or_removed_from_todays_page_is_on_a_list_with_its_yes():
    """`changes.json` is the list that comes to Vaibhav: today's words, the new words, where, and the day of his
    yes. Without a yes the entry waits (`yes` is null). With one, the decisions log must quote the new words."""
    log = as_read(LOG.read_text(encoding="utf-8"))
    changes = sentences("changes.json")
    assert set(changes) == {"reworded", "removed"}
    for entry in changes["reworded"]:
        assert set(entry) == {"today", "new", "where", "yes"} and entry["today"] != entry["new"] and entry["where"]
    for entry in changes["removed"]:
        assert set(entry) == {"today", "why", "yes"} and entry["why"]
    for entry in changes["reworded"] + changes["removed"]:
        assert entry["yes"] is None or re.fullmatch(r"2026-12-\d\d|2027-01-\d\d", entry["yes"])
        if entry["yes"]:
            assert entry.get("new", entry["today"]) in log, f"{entry}: the log does not quote it"
    assert ("1 hours", "1 hour") in [(entry["today"], entry["new"]) for entry in changes["reworded"]]


# ------------------------------------------------------------------ the saved answers
def test_every_field_of_a_saved_answer_is_one_that_has_been_looked_at_and_none_is_a_reading():
    answers = saved()
    assert len(answers) >= 8
    for name, answer in answers.items():
        new = {field for field, _ in fields_of(answer)} - KNOWN_FIELDS
        assert not new, f"{name} holds fields nobody has looked at: {sorted(new)}"
    named_like_a_reading = [f for f in KNOWN_FIELDS if re.search(r"value|measured|observed|actual|pm25|pm2_5|concentration", f)]
    assert named_like_a_reading == []


def test_the_newest_reading_is_in_a_saved_answer_as_a_time_and_never_as_a_number():
    about_readings = [(name, field, value) for name, answer in saved().items() for field, value in fields_of(answer)
                      if "reading" in field]
    assert {field for _, field, _ in about_readings} == {"data.newest_reading"}
    assert len(about_readings) >= 2 and all(value is None or A_TIME.fullmatch(value) for _, _, value in about_readings)


def test_no_record_in_a_saved_answer_is_one_hours_reading_in_disguise():
    """The record is an average over the checked hours. Over a single hour it is no average: its `bias` is that
    hour's forecast minus its reading, and the forecast was public the day before, so the reading could be worked
    out. So a saved answer's record is over no checked hour at all, or over at least a day of hours."""
    records = [(name, record) for name, answer in saved().items() for record in records_of(answer)]
    assert len(records) >= 7
    for name, record in records:
        hours = record["scored_hours"]
        assert hours == 0 or hours >= AT_LEAST, f"{name}: a record over {hours} checked hours"
        if hours == 0:
            assert [record[field] for field in ("mae", "bias", "persistence_mae", "coverage_80")] == [None] * 4
