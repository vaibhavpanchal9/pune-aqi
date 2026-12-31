"""The new page's words and fixed numbers, held to their sources.

    pytest tests/test_web_text.py -v
    python tests/test_web_text.py          # lists every sentence and piece of today's page

Two things are held here, for the page that is built in web/:

1. The same words. Every sentence and every piece of a sentence of today's page (page/template.html: its
   text, and the words its script puts together) is in the new project in the same words, or on the list
   that comes to Vaibhav for a yes (web/src/text/changes.json). tests/test_web.py holds the other direction:
   a fixed sentence of the new page is on today's page.
2. The fixed numbers. Every number that can change comes from the service. A few are fixed text, and each is
   held to the file it comes from, as tests/test_page.py does for today's page: rule W's report, rule S's
   results and the audit, dataset.py, Nigdi's model file, results/early_hours.txt.

No database and no network.
"""

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = ROOT / "web" / "src" / "text"
TODAY = ROOT / "page" / "template.html"
PASHAN, NIGDI = 12238693, 12236457

# Where the new project keeps words: the fixed sentences, and the code that builds sentences from numbers.
BUILT_IN = ("web/src/text/sentences.ts", "web/src/logic/time.ts", "web/src/logic/scale.ts")

# Pieces of today's script that are in quotes, have a blank in them, and are no words for a visitor.
NOT_WORDS = {"use strict",          # how the script is read by the browser
             "pair single",         # two names of a style
             " naive",              # the second name of a style, added to the first
             " answered "}          # in the message of an error that no visitor sees: "/stats answered 503"
# Single words that today's script shows to a visitor. Others of one word are names of parts of the page.
SHOWN_ALONE = {"midnight", "noon", "night"}


def flat(text):
    """Text as a reader meets it: `&amp;` and its like are characters, and a line break is a blank."""
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def sentences(name):
    return json.loads((TEXT / name).read_text(encoding="utf-8"))


def words():
    """The new page's fixed sentences, one after the other, so that a sentence or a number can be looked for."""
    return " ".join(sentences("fixed.json").values())


def on_the_list():
    """Today's words that are reworded or removed, as changes.json lists them."""
    changes = sentences("changes.json")
    return [entry["today"] for entry in changes["reworded"] + changes["removed"]]


# ------------------------------------------------------------------ the same words
def todays_pieces():
    """Every piece of words on today's page: (those written in the page, those its script puts together)."""
    body = re.split(r"<body[^>]*>", TODAY.read_text(encoding="utf-8"))[-1]      # a comment in the head names "<body>" too
    markup, script = body.split("<script>", 1)
    script = script.split("</script>", 1)[0]

    markup = re.sub(r"<!--.*?-->", "", markup, flags=re.S)                    # a comment says nothing to a visitor
    markup = re.sub(r"<script\b.*?</script>", "", markup, flags=re.S)         # the saved copy and the stations: data
    written = [flat(piece) for piece in re.findall(r">([^<>]+)<", markup)]
    written += [flat(label) for label in re.findall(r'aria-label="([^"]+)"', markup)]
    written = [piece for piece in written if re.search(r"[A-Za-zµ]", piece)]

    code = re.sub(r"//[^\n]*", "", script)
    markup_in_code = re.findall(r"`((?:[^`\\]|\\.)*)`", code, flags=re.S)
    code = re.sub(r"`(?:[^`\\]|\\.)*`", "``", code, flags=re.S)
    quoted = [piece.replace('\\"', '"') for piece in re.findall(r'"((?:[^"\\\n]|\\.)*)"', code)]
    for piece in markup_in_code:                                               # the words inside a drawn piece of markup
        inside = re.findall(r'aria-label="([^"]*)"', piece) + re.findall(r">([^<>]+)<", piece)
        quoted += [part for text in inside for part in re.split(r"\$\{[^}]*\}", text)]
    built = []
    for piece in quoted:
        several = re.search(r"[A-Za-z’']{2,}[^A-Za-z]* [^A-Za-z]*[A-Za-z0-9“]", piece)     # two words with a blank between
        at_an_edge = piece != piece.strip() and re.search(r"[A-Za-z]{2}", piece)         # " hours", "Since "
        if (several or at_an_edge or piece in SHOWN_ALONE) and piece not in NOT_WORDS and flat(piece) not in built:
            built.append(flat(piece))
    return written, built


def test_the_list_of_todays_pieces_is_not_empty_and_holds_what_a_reader_knows():
    written, built = todays_pieces()
    assert len(written) > 60 and len(built) > 80
    assert "Where it loses" in written and "The hours ahead" in written and "Hour of the forecast" in written
    assert "Built by Vaibhav Panchal. One file, no libraries." in written
    for piece in ("Running. Last run at", "No forecast for", "has the same recipe as Pashan, fitted to its own readings",
                  "in the afternoon", "midnight", "hours", "hours. The table under the chart has every value.",
                  "This is a saved copy from"):
        assert piece in built, piece
    assert not any(piece in NOT_WORDS for piece in built)


def test_every_piece_of_text_written_in_todays_page_is_in_the_new_project_or_on_the_list():
    """Each piece of text between two tags must be made up of fixed sentences of the new project, whole and in
    order, or of words that are on the list. Nothing of a piece may be left over."""
    written, _ = todays_pieces()
    stations = sentences("stations.json")
    fixed = sentences("fixed.json")
    known = list(fixed.values()) + on_the_list() + [s["name"] + fixed["titleEnd"] for s in stations]
    known.sort(key=len, reverse=True)
    left_over = {}
    for piece in written:
        rest = f" {piece} "
        for sentence in known:
            while f" {sentence} " in rest:
                rest = rest.replace(f" {sentence} ", " ", 1)
        if rest.strip():
            left_over[piece] = rest.strip()
    assert not left_over, f"not in the new project in the same words, and not on the list: {left_over}"


def test_every_piece_of_words_in_todays_script_is_in_the_new_project_or_on_the_list():
    """A piece may be cut where a sentence ends: today's page writes two sentences into one line where the new
    page has them apart. Each part must be in the fixed sentences or in the code that builds sentences."""
    _, built = todays_pieces()
    new = flat(words() + " " + " ".join((ROOT / path).read_text(encoding="utf-8") for path in BUILT_IN))
    listed = on_the_list()
    missing = []
    for piece in built:
        for part in re.split(r"(?<=[.:]) ", piece):
            part = part.strip()
            if part and part not in new and not any(part in today for today in listed):
                missing.append((piece, part))
    assert not missing, f"not in the new project in the same words, and not on the list: {missing}"


def test_a_sentence_on_the_list_is_really_on_todays_page_or_is_one_of_its_wrong_plurals():
    today = flat(TODAY.read_text(encoding="utf-8"))
    for entry in on_the_list():
        # "1 hours", "1 forecasts", "1 times", "The next 1 hours" and "Forecast and range for the next 1 hours." are
        # not written in today's page: its script makes them when a count is one
        made_by_the_script = re.fullmatch(
            r"1 (hours|forecasts|times)|The next 1 hours|Forecast and range for the next 1 hours\.", entry)
        assert made_by_the_script or entry in today, entry
    plurals = {entry for entry in on_the_list() if re.search(r"\b1 ", entry)}
    assert plurals == {"1 hours", "1 forecasts", "1 times", "The next 1 hours", "Forecast and range for the next 1 hours."}
    assert ' + " hours"' in today and '" forecasts"' in today and '" times in the last 24 hours."' in today
    assert '"The next " + hours.length + " hours"' in today         # the title over the chart, whatever the count
    # and what the chart says of itself to a screen reader, whatever the count
    assert '? "the next " + hours.length :' in today
    assert 'aria-label="Forecast and range for ${which} hours. The table under the chart has every value."' in today


def test_what_waits_for_a_yes_is_not_yet_among_the_fixed_or_the_approved_sentences():
    drafts, fixed, approved = (sentences(name) for name in ("drafts.json", "fixed.json", "approved.json"))
    assert not set(drafts.values()) & (set(fixed.values()) | set(approved.values()))
    changes = sentences("changes.json")
    new_words = {entry["new"] for entry in changes["reworded"]}
    assert approved["step4"] in new_words and approved["builtWith"] in new_words      # a reworded sentence that has its yes
    waiting = {entry["new"] for entry in changes["reworded"] if entry["yes"] is None}
    assert waiting <= set(drafts.values()) | {"1 forecast", "1 hour", "1 time"}         # one without a yes is still a draft


# ------------------------------------------------------------------ the fixed numbers in the new page's text
def test_the_weather_tests_numbers_are_rule_ws():
    from aqi.tools import readme_tables
    from aqi.rule_w import rule_w
    report = rule_w.REPORT.read_text(encoding="utf-8")
    _, without, with_weather, _ = readme_tables.MEAN.findall(report)[0]
    better = re.search(r"better in (\d)$", report, re.M).group(1)
    text = sentences("fixed.json")["weatherTest"]
    assert (f"the average miss was {with_weather} with the weather and {without} without it, and the weather was better in "
            f"{better} of the 6 windows") in text
    assert f"asked for {rule_w.MEAN_AT_MOST} or less and for {rule_w.BETTER_IN} windows" in text
    assert "RULE W: the weather DOES NOT GO IN" in report and "So the weather is not used." in text
    assert "The test was made at Pashan only. By the rule its answer holds for the other stations too" in text


def test_the_stations_paragraph_counts_what_rule_s_and_the_audit_found():
    from aqi.tools import readme_tables
    rows = readme_tables.stations()
    mae = sum("the MAE" in r["fails"] for r in rows)
    band = sum(any(f.startswith("the band") for f in r["fails"]) for r in rows)
    both = sum("the MAE" in r["fails"] and any(f.startswith("the band") for f in r["fails"]) for r in rows)
    passed = [r["station"] for r in rows if r["served"]]
    collected = int(re.search(r"spike/dropout.*?\((\d+) rows\)", (ROOT / "results" / "quality_report_2026-10-30.txt")
                              .read_text(encoding="utf-8"), re.S).group(1))
    assert (collected, len(rows), passed, mae, band, both) == (13, 8, ["Transport Nagar-Nigdi"], 3, 6, 2)
    assert collected - 1 - len(rows) == 4 and len(rows) - len(passed) == 7 and mae + band - both == 7
    text = sentences("fixed.json")["stationsTested"]
    for sentence in ("The service collects readings from 13 stations in the Pune area.",
                     "Four of the others have more than a quarter of their hours missing and were left out.",
                     "The remaining eight were tested in December 2026", "One passed: Transport Nagar-Nigdi.",
                     "The other seven are not shown here.", "For three of them the forecast did not beat “same as now” by enough.",
                     "For six the range did not hold what it promises.", "Two failed on both."):
        assert sentence in text
    assert sentences("fixed.json")["stationsTestedLink"] == "The README lists all eight with their numbers and the reason for each."


def test_nigdis_two_windows_are_rule_ss_to_one_decimal_from_the_file_itself():
    import pandas as pd
    from aqi.rule_s import rule_s
    from aqi.rule_w import rule_w
    folds = pd.read_csv(rule_s.FOLDS)
    nigdi = folds[folds["sensor"] == NIGDI].set_index("fold")
    winter, worst = nigdi.loc[rule_w.WINTER], nigdi.loc[nigdi["mae"].idxmax()]
    assert nigdi["mae"].idxmax() == 6 and winter["mae"] > winter["mae_same_as_now"]
    text = sentences("fixed.json")["losesNigdi"]
    assert f"in the winter window: {winter['mae']:.1f} against {winter['mae_same_as_now']:.1f}." in text
    assert f"{worst['mae']:.1f} on average, against {worst['mae_same_as_now']:.1f} for “same as now”." in text
    pashan = re.search(r"^1\s+\S+\s+\S+\s+\d+\s+([\d.]+)\s+([\d.]+)\s", rule_w.REPORT.read_text(encoding="utf-8"), re.M)
    assert float(pashan.group(2)) > float(pashan.group(1)) and "Pashan's model lost in its winter window too." in text


def test_what_a_forecast_needs_is_what_the_code_and_nigdis_model_file_use():
    import dataset
    spec = json.loads((ROOT / "models" / f"v3_{NIGDI}.json").read_text())
    [tier] = spec["tiers"]
    lags = list(dataset.LAGS)
    assert [f for f in tier["features"] if f == "value" or f.startswith("lag_")] == ["value"] + [f"lag_{k}" for k in lags]
    text = sentences("fixed.json")["ownNeeds"]
    assert 1 + len(lags) == 10 and "from ten readings of this station" in text
    assert f"and those {', '.join(map(str, lags[:-1]))} and {lags[-1]} hours earlier" in text
    assert f"A gap of up to {dataset.MAX_FILL} hours is bridged" in text
    days = sorted({(lag + dataset.HORIZON) // 24 for lag in lags if lag >= 24})          # a forecast is for 24 hours after its start
    assert days == [2, 3, 7, 8] and "on the next day, and again 2, 3, 7 and 8 days after the gap" in text


def test_the_weeks_the_range_was_cut_from_are_the_model_files():
    from datetime import datetime, timedelta
    tier = json.loads((ROOT / "models" / f"v3_{NIGDI}.json").read_text())["tiers"][0]
    last = datetime.fromisoformat(tier["trained_on"]["through"])
    first = last - timedelta(weeks=tier["band"]["calibration_weeks"]) + timedelta(hours=1)
    assert (f"the last {tier['band']['calibration_weeks']} weeks it learned from, {first.day} {first:%B} to "
            f"{last.day} {last:%B %Y}") in sentences("fixed.json")["ownCut"]


def test_the_cost_of_the_early_saved_hours_is_the_measured_one():
    measured = (ROOT / "results" / "early_hours.txt").read_text(encoding="utf-8")
    rows = re.findall(r"^== (.+?) \(\d+\).*?^saved within 72 h of the hour\s+[\d.]+\s+[\d.]+\s+([\d.]+)\s+([\d.]+)", measured, re.S | re.M)
    assert [name for name, _, _ in rows][0] == "Pashan" and len(rows) == 3
    assert all(0.45 <= float(share) <= 0.55 for _, share, _ in rows)                  # "about half", at every station measured
    text = sentences("fixed.json")["early"]
    assert "the hourly job often saves it before all four have arrived" in text       # "often": about half of them
    assert "For about half of the hours the job has saved, the final value is a little different" in text
    assert f"(at Pashan, {float(rows[0][2]):.1f} µg/m³ on average)" in text


def test_the_parts_for_one_station_alone_are_named_for_the_stations_the_service_serves():
    import modelfile
    served = [int(sensor) for sensor in modelfile.live_models()["serve"]]
    assert served == [PASHAN, NIGDI]
    fixed = sentences("fixed.json")
    assert {"recordNotePashan", "recordNoteNigdi", "losesPashan", "losesNigdi"} <= set(fixed)
    today = flat(TODAY.read_text(encoding="utf-8"))
    assert f'data-station="{PASHAN}">{fixed["recordNotePashan"]}</p>' in today
    assert f'data-station="{NIGDI}" hidden>{fixed["recordNoteNigdi"]}</p>' in today
    assert f'data-station="{NIGDI}" id="own-loses" hidden>{fixed["losesNigdi"]}</p>' in today
    assert f'data-station="{PASHAN}">{fixed["losesPashan"]}' in today


def test_the_links_of_the_new_page_lead_to_the_repository_on_github_and_never_to_a_file_beside_the_page():
    """Three links are today's page's own. Three more lead to the documents (the decisions, the API, the runbook):
    they point into the repository on GitHub, because after the switch the page's address no longer serves docs/
    (docs/decisions.md, 2026-12-24 (8))."""
    links = sentences("links.json")
    today = TODAY.read_text(encoding="utf-8")
    repository = "https://github.com/vaibhavpanchal9/pune-aqi"
    assert all(address == repository or address.startswith((repository + "#", repository + "/blob/main/docs/"))
               for address in links.values())
    for name in ("code", "readme", "eightStations"):
        assert f'<a href="{links[name]}">' in today
    assert links["eightStations"].endswith("#eight-more-stations")
    assert "\n### Eight more stations\n" in (ROOT / "README.md").read_text(encoding="utf-8")
    for name in ("decisions", "api", "runbook"):
        document = links[name].removeprefix(repository + "/blob/main/")
        assert document == f"docs/{name}.md" and (ROOT / document).exists()


if __name__ == "__main__":
    in_the_page, by_the_script = todays_pieces()
    print(f"{len(in_the_page)} pieces of text written in today's page:")
    for piece in in_the_page:
        print("   ", piece if len(piece) < 110 else piece[:107] + "...")
    print(f"\n{len(by_the_script)} pieces of words that its script puts together:")
    for piece in by_the_script:
        print("   ", piece)
