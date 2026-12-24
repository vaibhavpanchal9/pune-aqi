# Tests

563 automated tests in Python (24 Dec 2026). 514 need nothing but Python. 49 need a Postgres, and get a real one. The frontend in `web/` has tests of its own, run by Vitest: 152 so far.

## Running them

Everything that needs no database (the 49 database tests are skipped):

```bash
python -m pytest -q
```

Everything, with Docker Desktop running:

```bash
docker compose up -d --wait db
TEST_DATABASE_URL=postgresql://aqi:localdev@127.0.0.1:5433/aqi python -m pytest -q --cov=. --cov-report=term
docker compose down
```

How many tests each file holds:

```bash
python -m pytest --collect-only -q | grep "::" | cut -d: -f1 | sort | uniq -c
```

The frontend, in `web/` (Node 26; `npm ci` first):

```bash
npm test            # its tests
npm run check       # lint, type check, tests, build and the size limit, as CI runs them
```

## What is tested where

| File | What it pins down | Needs |
|---|---|---|
| `tests/test_db_integration.py` | The real SQL: `schema.sql`, readings saved once, an ingest run and its row in `ingestion_runs`, `forecast.py` end to end, the queries behind `/forecast`, `/stats` and `/health`, the local copy, the read-only role; two stations and two Pashan models in one table, each answer from its station's served model; rows of another station and model in the tables change no answer for Pashan; `/status` for another served station is about that station's readings and its own model, and Pashan's stays Pashan's; the healthcheck names every live model and counts the hours it missed; a one-tier model with a hole in its week is quiet without a warning, is named when hours with every column got no forecast, is not blamed for hours before its first forecast or for readings that came too late, and its station's old readings are named; when the lines per model fail, one line says so and the verdict, the exit code and every other line are what they were, for green, for upstream lag and for red; the new page's saved answers (`web/fixtures/`) have the parts and the kinds of value that the API builds on a database in the same state, part for part | A local Postgres |
| `tests/test_openaq_client.py` | What the OpenAQ client retries, what it never retries, how long it waits, paging | Nothing (fake internet, fake sleep) |
| `tests/test_api.py` | Status codes and response shapes of the API; since the launch it serves Pashan with v2 and Nigdi with v3; `/forecast`, `/stats`, `/status` and `/health` answer for every served station and for Pashan without a `sensor_id`; a station that is not served gets 404 on all four, in the same words as before; a sensor that is not a number gets 422; `/stations` lists the served stations, the default first; `/status` and `/health` name the commit the API runs, Render's or `unknown` | Nothing (fake queries) |
| `tests/test_healthcheck.py` | The healthcheck's line per model. A model with several tiers: its line, and the warning when it has issued nothing for more than 6 hours or never. A model with one tier: its own line, no warning for being quiet, a warning when an hour had every column and got no forecast, and one when its station's readings are old; Pashan's line is the same with or without Nigdi's model in the list; "every column" is decided by the hourly job's own code | Nothing (made-up numbers and readings) |
| `tests/test_transform.py` | Turning OpenAQ's JSON into rows | Nothing (saved answers in `tests/fixtures/`) |
| `tests/test_page.py` | The live page: `docs/index.html` is exactly what `page/` builds; `build_page.py --check` tells an up-to-date page from a stale one; the saved copy inside the page is the three answers in `page/saved_answers.json`; the page asks `/status`, `/stats` and `/forecast`, never `/health`; a template without its marks is refused; it lists Pashan first, then Nigdi, each with the tiers of its model; for Pashan it asks the three plain addresses as before; every part for one station belongs to a served station, and only Pashan's start visible; Pashan's own sentences are still there; every test number says which kind it is; and every fixed number in the text is held to its source: the weather test to rule W's result, the count of stations to rule S's result and the audit, Nigdi's two windows to rule S's windows (to one decimal from the file itself), what a forecast needs to `dataset.py` and Nigdi's model file, the weeks its range was cut from to the model file, the cost of the early-saved hours to `results/early_hours.txt`, and the link to the eight stations to a heading of the README | Nothing (no network) |
| `tests/test_weather_live_check.py` | The hourly weather snapshots: which model, place and hours are asked for; a snapshot is never overwritten; a failed request is tried again and never ends the run | Nothing (fake internet, fake sleep) |
| `tests/test_weather.py` | The archive of past weather forecasts: only forecasts made a day or two earlier are asked for; a saved month is never asked for again; an answer with other hours, another place or another clock is refused; which hour a row gets; the wind split; a row without weather stops the work | Nothing (fake internet, fake sleep) |
| `tests/test_weather_live_compare.py` | The weather live check, on made-up numbers: which snapshots count; which hours decide; each limit on its own; nothing is compared while counting; not before the archive's values are final, and only once | Nothing (no internet, never the real snapshots) |
| `tests/test_weather_live_field.py` | The live check's measurement for the field the hourly job reads, on made-up numbers: it reads `previous_day1` as it was in the snapshot, not the latest forecast; the live check's own limits, each on its own and exactly at the limit; only the hours 20 to 22 decide; the live check's numbers must come out again first; only frozen files, only once; where the two fields differ, which one is the archive's final value | Nothing (no internet, never the real snapshots) |
| `tests/test_weather_quality.py` | The check of the weather values: impossible values, stuck stretches, a clock that is off, empty and absent hours; every station's table gets Pashan's checks and a line in the overview, written once and only from frozen tables; Pashan's report is still the one in `results/` | Nothing (Pashan's table and report, both in git) |
| `tests/test_station_hours.py` | The download of the eight stations' final values: month by month without a hole; up to the target of rule S's last row; values kept as they came; a saved station is never asked for again; a failure stops and the next run goes on | Nothing (fake OpenAQ) |
| `tests/test_frozen.py` | The fingerprint check: one changed character, a swapped file, a file that is gone or new, or a sha256 that is not in the log stops the work; `data/README.md` has a row with the full sha256 of every frozen file | Nothing |
| `tests/test_rule_w.py` | Rule W on made-up PM2.5 and weather: the 16 columns, each of the three conditions at its limit, the field comes from the live check, and only from a frozen result of it, whose fingerprint rule W's result names; one run only, a failed rule is written down too. That v2 gives 8.911 again is shown by `python rule_w.py`, not by a test: the frozen file is not in git | Nothing (never the real weather table) |
| `tests/test_rule_s.py` | Rule S on made-up PM2.5 and weather: weather or not, and the field, are read from what rule W writes, and an unclear result stops it; each of the three conditions at its limit; a station gets its own table in rule W's field, or v2's 21 columns; every station is cut into Pashan's weeks; one changed number of v1.0 stops it; one run only; a failed station is written down with its reasons; nothing is scored if a file is not frozen. That Pashan gives v1.0's numbers again is shown by `python rule_s.py`, not by a test: the frozen file is not in git | Nothing (never a real station) |
| `tests/test_fit_model.py` | The launch models on made-up rows and weather: a station learns from its frozen file, with or without the 16 columns of its own weather in the chosen field; nothing is read that is not frozen; every tier gets the weather, and a row without it is left out; the saved numbers predict what scikit-learn predicts; the model file tells the live job where and which field to ask; one changed number of v2 stops `--again`; a new station (`--station`) gets a model only if rule S's frozen result serves it, with the full tier alone, fitted on every usable row of its frozen file, with rule S's test numbers for that station in the file, the weather only if rule W let it in, never twice, and nothing when a file it reads is not the frozen one. That v2 comes out again from the frozen file is shown by `python fit_model.py --again`: that file is not in git | Nothing (no real file) |
| `tests/test_forecast_live.py` | The hourly job with several models: since the launch `models/live.json` serves Pashan's v2 and Nigdi's v3, and the job runs them in that order; a file served for another station, or two models under one station and version, are refused; every live model runs and writes its own rows; a model with weather asks once for its own place and field, a model without never asks; without weather that model issues nothing and the run stays green; an error fails the run only after the others ran; when the second model fails, the first one's rows are written already; a second model without a complete week issues nothing and the run stays green; a dry run writes nothing; an origin without its weather is not issued. That the job still gives today's v2 forecasts is shown by a dry run of the old and the new code before every push (docs/runbook.md) | Nothing (made-up readings and models, fake Open-Meteo) |
| `tests/test_live_weather.py` | The weather the hourly job reads: the request that built the archive, at the station's place, never the latest forecast; on time, 6 hours late and 15 hours late, exactly the weather the model learned from; with previous_day2 both hours from it; a model file that wants the latest forecast is refused; three tries 30 s apart, then the station issues nothing; an answer on another clock is not used; an hour without a value stays empty | Nothing (fake Open-Meteo, fake sleep) |
| `tests/test_station_features.py` | Rule S's feature files on made-up readings: a file of OpenAQ's values goes through the same steps as our table; the check on Pashan passes only if every row that differs uses an early-saved hour, and names the other rows; it reads only frozen files; the windows end at Pashan's last row for every station; all eight files and the report are written once, or none at all; the report holds counts only. That Pashan's frozen file comes out again is shown by `python station_features.py --check` | Nothing (no real file) |
| `tests/test_station_weather.py` | The stations' weather: each station asked at its own place and saved in its own folder; Pashan's months and table are left alone; a saved month is not asked for again; a table is written once and must be what its months give; the coordinates in the code are the ones in the log; rows without weather are counted for each field | Nothing (fake internet, fake sleep) |
| `tests/test_early_hours.py` | Counting the hours that were saved too early, and which rows of the feature file use one | Nothing |
| `tests/test_local_tools.py` | `.env` is changed one line at a time; the copy script only writes to this machine; which request "p95" is | Nothing |
| `tests/test_readme_tables.py` | The README's section on December 2026: `results/readme_tables.md` is what the frozen results of rule W and rule S give; the README holds each table exactly as written; `--check` tells a stale file or a stale README; every number with a decimal point in the section is in a result file; the sentences that count (windows better, stations passing each condition) are what the tables hold; the numbers over all scored hours are those in Nigdi's model file; the number of snapshots is the live check's own; a result file that is not the frozen one, or windows that do not give rule S's result, stop the script | Nothing (the files are in git) |
| `tests/test_readme.py` | The README outside its section on December 2026, each number held to the file it comes from: Nigdi's numbers at the top are the ones rule S judged; the stations and the model files it names are the live ones; its count of tests is what pytest collects, and its count of frozen files is the list's; v3 is Pashan's recipe learned from Nigdi's readings; Nigdi's winter window and what its band held are rule S's; the live range, the weeks and hours it was cut from and the example for a forecast of 60 come from the two model files; what a forecast needs is what the code uses, and the hours that had it are those in `results/station_features.txt`; the day of rule L's report follows from the day of the launch; the cost of the early-saved hours is the one in `results/early_hours.txt`, and their two days are the ones in the decisions log and in `data/README.md`; what it calls not built is not built; every script is in the table of what is where; every link points at a heading or a file that is there | Nothing (the files are in git; one test asks pytest to list every test) |
| `tests/test_no_skips.py` | The one rule in `conftest.py`: where `PYTEST_NO_SKIPS` is set, a run in which any test was skipped fails and says why, also when a whole file skips itself; without the variable the same run is green; a run that is red for another reason stays as it is; CI sets the variable where the Python tests run; the database tests are the only tests that can be skipped | Nothing (tiny test files in an empty folder, each run in a process of its own) |
| `tests/test_web_paths.py` | A push of the frontend cannot build or deploy the API: Render builds for the eleven paths of `render.yaml`, none of them is in `web/`, and no file or folder in `web/` is even named like one | Nothing |
| `tests/test_web.py` | What ties the new page in `web/` to the rest of the repository: the stations it knows are the ones today's page lists; every sentence in `web/src/text/fixed.json` is on today's page word for word, and the three sentences about 24-hour averages are today's paragraph whole; a new sentence is in `approved.json` only if the decisions log quotes it; what is reworded or removed from today's page is on a list, `changes.json`, with the day of the yes; the saved answers in `web/fixtures/` hold no measured value: only fields that were looked at, the newest reading as a time and never as a number, every record over no checked hour or over at least 24 | Nothing |
| `tests/test_web_text.py` | The new page's words and fixed numbers. The same words: every piece of text written in today's page, and every piece of words its script puts together, is in the new project in the same words or on the list in `changes.json`; `python tests/test_web_text.py` prints that list of pieces. The fixed numbers, as `tests/test_page.py` holds them for today's page: the weather test's are rule W's, the stations paragraph counts what rule S and the audit found, Nigdi's two windows are rule S's, what a forecast needs is what `dataset.py` and Nigdi's model file use, the weeks the range was cut from are the model file's, the cost of the early-saved hours is the measured one | Nothing |
| the other test files | Features and target, splits, metrics, training, evaluation, error analysis, the band, tiers, the forecast table | Nothing |

## The database tests

Real: Postgres 16, `schema.sql`, and every query in `db.py`, `ingest.py`, `dataset.py`, `forecast.py`, `service.py`, `seed_local.py` and `make_readonly_role.py`.

Fake: OpenAQ. The download functions are replaced by prepared answers, so no test needs the internet or the API key.

These tests create and drop databases, so three rules keep real data safe:

1. The server must be on this machine (`127.0.0.1` or `localhost`). Anything else and nothing runs.
2. They never use the database named in `TEST_DATABASE_URL`. They make two scratch databases beside it, apply `schema.sql` to them, and drop them at the end. The seeded local database is left alone.
3. Before a table is emptied, the fixture checks that the project's own `get_conn()` landed on the scratch database.

## In CI

`.github/workflows/ci.yml` starts an empty `postgres:16-alpine` next to the tests (a service container), at the same address as the local one. The tests run on Python 3.12 and 3.14.

**No test may be skipped in CI.** The job sets `PYTEST_NO_SKIPS=1`, and with it a run in which any test was skipped fails (`conftest.py`). The database tests are the only tests that can be skipped, so this is what shows that they ran. `tests/test_no_skips.py` holds both. On a laptop the variable is not set, and without Docker "48 skipped" is normal.

Coverage has a floor of 55% in CI. It stops coverage from sliding backwards. It was also meant to catch skipped database tests: on 19 Nov 2026, with Python 3.14, coverage was 60.19% with them and 46.88% without. That stopped working as the other tests grew. On 23 Dec 2026 coverage without the database tests was 66.29% (Python 3.14, on the Mac), above the floor. So the floor no longer shows whether they ran; the rule above does.

The frontend has a job of its own, `web`: lint and format (Biome), type check (TypeScript, strict), tests (Vitest), build, and a size limit. It builds the page and deploys nothing.

CI skips a push that only changes `docs/**` or `*.md` files. So a push that changes only `docs/index.html`, a page edited by hand, is not caught by CI. The guard there is to run `python build_page.py --check` and `tests/test_page.py` before the commit. A normal change to the page touches `page/template.html` as well, and that push does run CI.

## The frontend's tests

In `web/src/`, beside the code they test. After stage 3, the data and the words (152 tests):

- `styles/tokens.test.ts`: every colour that carries text has at least 4.5 to 1 against cream and against paper, and every colour of a mark or border at least 3 to 1; sage and line are never the colour of text; the contrast numbers in the decisions log are the ones the colours give.
- `styles/motion.test.ts`: no style file moves anything outside `@media (prefers-reduced-motion: no-preference)`.
- `logic/time.test.ts`: a time is shown in Indian time, whatever clock the reader's device has; an evening in UTC is already the next day in India; the model's dates are written by their UTC day.
- `logic/scale.test.ts`: India's six levels, each ending where today's page says it ends; on the drawn scale every level has the same width; the last level has no end, so the drawn scale stops at 500 and nothing is drawn outside it.
- `logic/hours.test.ts`: the hours ahead on the real forecast: every hour from the first after the moment of asking to the last with a forecast, with its forecast or without; hours without one grouped into runs; the pieces a chart draws, with nothing across a missing hour.
- `logic/record.test.ts`: the record as the page reads it: the main model live and in the test, each size of the model with its hours, the numbers shown only from 24 checked hours on, "short" below seven days of hours.
- `api/shape.test.ts`: the check of an answer's shape: every real saved answer passes; a refusal, an answer of another kind, or one with a part missing or of the wrong kind does not; a forecast in a wrong shape is no answer, a record or a status in a wrong shape is left out and the forecast still shown; how long the answers took.
- `text/sentences.test.ts`: every sentence that is built from numbers, written out in today's page's words, on the real answers of 24 December 2026: the hour, its level, its range, when it was written, the status line, the hours without a forecast, the record, the rule's numbers, "This station's forecast", the facts under "How it runs". And the places that are meant to differ: the record under 24 checked hours, "1 hour", "1 time".
- `text/same-words.test.ts`: today's page as the judge. Today's page (`docs/index.html`, the file that is live) is run on a set of answers, and every sentence it writes is compared with the new project's sentence for the same answers: Pashan and Nigdi as they were, every hour of the forecast, hours without a forecast for both kinds of station, one hour ahead, hours of the smaller models, every state of the job, answers that did not arrive, the saved copy, no answer at all. The one difference that is meant, the rule of 24 hours, is named in the test.
- `old-page.test.ts`: the judge itself: today's page, run here, writes what it wrote that night.
- `explain/explain.test.tsx`: the scale names all six levels and marks the forecast's; ten dots, eight filled; the picture of the air has one speck for each microgram, every one drawn (900 for 900), each always in the same place, and its words are right for 1 and for 0.
- `parts/Answer/Answer.test.tsx`: the answer for an hour; the three sentences about 24-hour averages directly under the scale; the record under the answer; the page with no hour ahead, for a station with one model size and for one with smaller models; a station with nothing checked yet shows the test's numbers by their name; with 1, 5 or 23 hours checked (made-up records) no number of the live record is on the page, and from 24 on it is.
- `App.test.tsx`: one title; for Pashan the page asks the three plain addresses it always asked, and `/stations`; the status line; the two stations as two buttons, and the station in the address; a station the page does not know yet; no answer from the service; the sentences about 24-hour averages are on the page once.
- `rules.test.tsx`: the rule for every state of the page, that a level's name is never shown without the three sentences about 24-hour averages: every hour of the real forecast, a made-up forecast in each of the six levels and at 0 and 900, no hour ahead, no answer, and the whole page through a change of station. The check itself is tested too.

Two things hold for every test, set up in `test-setup.ts`. A test never asks the internet: `fetch` is replaced by one that fails, and each test that needs answers gets the saved ones from `web/fixtures/`. And after every test that drew the whole page, the page is asked the rule above, whatever state the test left it in.

`text/same-words.test.ts` and `old-page.test.ts` need today's page. They go when today's page goes; the written-out sentences in `text/sentences.test.ts` stay.

**The look in a real browser** is not one of these tests and is not in CI: `npm run build && node browser/look.mjs`, in `web/`. It opens the built page in the Chrome that is installed on the Mac, with an empty temporary profile and no window, answers the page from the saved answers, and refuses any other address. It writes pictures into `web/browser/pictures/` (not in git) for a person to look at. For every picture it also checks: no fault that axe can find, nothing sticks out to the side, the picture of the air draws as many specks as its words say, none of them cut off, and no level's name is shown without the three sentences about 24-hour averages. It ends with an error if any check fails.

**The size limit** (`npm run size`, in CI) also checks that no saved answer travels in the built page.

## Not tested, and why

- One-off scripts that were run by hand and print for a person: `explore_api.py`, `audit_sensors.py`, `backfill.py`, `quality_report.py`, `apply_schema.py`, `runsql.py`.
- The `main()` of the training and evaluation scripts. Their functions are tested; the printing is not.
- How the page looks and behaves in a browser. `page/check.js` shows every state of the page in a real browser, for Pashan and for the second station (every hour ahead, hours without a forecast, nothing ahead, nothing checked yet, late readings, no answer, a service that refuses the station, the wait after a change of station), and a person reads what it prints and looks at the pictures. It needs Node and Playwright, which the project does not otherwise use, so it is not in CI.
