# pune-aqi

PM2.5 forecasts for Pune, 24 hours ahead, running live: an hourly job collects readings and writes
forecasts, a public API serves them, a page shows them. `README.md` is the map ("How it works",
"What is where", "Run it"). `docs/decisions.md` is the dated record of every decision and its reason.
Read the README and the newest entries of the decisions log before changing how anything behaves.

## Where the work stands

- **This repository rests now** (since 26 Dec 2026; `docs/decisions.md`, "2026-12-26 (5)"). Work here again only
  when Vaibhav asks. The hourly job, the API and the page run on by themselves.
- **v1.0** is tagged (30 Nov 2026): one station (Pashan, sensor 12238693), model `models/v2.json`.
- **Live since the launch of 23 Dec 2026** (commit 2f5f93f): two stations. Pashan with `models/v2.json`
  (three tiers) and Transport Nagar-Nigdi (sensor 12236457) with `models/v3_12236457.json` (the full
  tier alone). `models/live.json` says what the hourly job runs and what the API serves. The weather was
  tested and is not used (rule W). Seven more stations were tested and are not served (rule S).
- **Read before touching the models, the hourly job or the API:** `docs/decisions.md`, entries
  "2026-12-13 (2)" (the plan and the rules W, S and L), "2026-12-21 (5)" (the plan after the tests),
  "2026-12-23 (2)" (the launch) and "2026-12-23 (3)" (what waits).
- **The page is a React project, in `web/`, and it is live** since the switch of 25 Dec 2026 (commit 4d32e80;
  `docs/decisions.md`, "2026-12-25 (7)"). The last job of `ci.yml` deploys it, on main alone and only when every
  other job of the same run has passed (`docs/deploy.md`, last section). The old page (`page/`,
  `docs/index.html`) is not live any more: it stays in the repository as the way back until Vaibhav decides
  ("2026-12-25 (8)"). The rules the page is built by: `docs/decisions.md`, entries "2026-12-24" and
  "2026-12-24 (2)", and for its words and its rules "2026-12-24 (4)", "2026-12-24 (6)" and "2026-12-24 (8)".
  One round of fixes is live since 31 Dec 2026 (commit 5e71aba): "2026-12-31" (what changed and by which
  rules; it changes two sentences of "2026-12-24 (9)"), "2026-12-31 (2)" (what was built, and what waits for
  a decision) and "2026-12-31 (3)" (how it went live).
  A second round is live since 31 Dec 2026, 23:03 (commit e629b8c): "2026-12-31 (4)" (two new sentences, a
  sign while the page asks again and one wrong plural, with every wording for every state),
  "2026-12-31 (5)" (what was built and checked, and what waits for a decision), "2026-12-31 (6)" (one
  more wording, the chart's own words for one forecast, and the route to live) and "2026-12-31 (7)" (how it
  went live).
  Read them before touching `web/`. It does not depend on the report, the repair or the tag below.
- **34 Python files are in the package `aqi/`**: 33 since 26 Dec 2026 (`docs/decisions.md`, "2026-12-26", with the
  table from old name to new name), in `tools`, `explore`, `modelling`, `rule_w` and `rule_s`, and `aqi/frozen.py`;
  and since 1 Jan 2027 `aqi/rule_l/rule_l.py`, the report of rule L. They are started
  from the top folder, `python -m aqi.explore.runsql ...`, and imported as `from aqi.modelling import splits`.
  The 13 files that the API or the hourly job loads lie at the top until the API's deploy in January. They
  import nothing from `aqi/`: the API's image does not hold it.
- **What waits, in this order** (point 1 says when it is done; for point 2, `git tag` shows it):
  - For the page, apart from the numbered points: the saved answers are saved again (`web/fixtures/`, and with
    them the saved copy), as a small deploy of its own, and then Vaibhav decides when the old page's files go
    (`docs/decisions.md`, "2026-12-25 (8)"). Both wait for a normal day at the source, not for 28 December: the
    source went silent again on 25 December (`docs/data_quality.md`, the second gap; "2026-12-26 (3)").
    A normal day means ("2026-12-26 (6)"): at the moment of saving, Pashan's `/status` says `ok` and Pashan has
    at least 20 hours ahead on file (`forecasts.hours_ahead_on_file`). No condition on the size, and none for
    Nigdi yet: that is decided after the report of point 1. It rests on 1 to 22 December: both held in 370 of
    528 hours, and on 21 of the 22 days in at least one hour.
  - For the order in the repository, apart from them too: the 13 files at the top that the API or the hourly job
    loads move into `aqi/` as well, together, with the API's next deploy and never before the report of
    point 1 ("2026-12-25 (8)"; what has to change with them: the end of "2026-12-26"). That is after the tag
    v2.0 and not part of it ("2027-01-01").
  - Three small things, apart from them too ("2026-12-26 (5)"):
    - The ten places that were never filled in: `docs/data_sources.md` lines 22, 28 and 43,
      `docs/data_inventory.md` lines 9, 12, 15 and 18, and `docs/decisions.md` lines 15, 26 and 33. Each is
      filled from a file of the repository, or it says "not recorded". For the three in the log, ask Vaibhav
      first how: old entries are not rewritten.
    - A test for `aqi/modelling/baselines.py`. It has none (`docs/testing.md`, "Not tested, and why").
    - An option for `aqi/modelling/tiers.py` to write to another file. As it is, it writes over two result
      files that the README links (`docs/runbook.md`, "Model versions and tiers").
  <!-- rule L: point 1 is written by aqi/rule_l/rule_l.py on the day of the report (docs/decisions.md, 2027-01-01 (3)) -->
  1. The report of rule L: Nigdi's live numbers for 24 Dec 2026 to 6 Jan 2027, against OpenAQ's final
     values. Vaibhav runs it himself, by hand and without any AI, once, on 8 Jan 2027 or on a later day:
     `python -m aqi.rule_l.rule_l --run` (`docs/runbook_8_jan.md`; "2027-01-01", which fixed the script, the
     README's words for every case and the rule of 24 counted hours). Never start `--run`, not for him and not
     to try it: it asks OpenAQ once and writes the result. `--dry-run` changes nothing, but ask first: it
     reads the cloud database. `results/rule_l.txt` is there once the report has been run.
  <!-- rule L: end of point 1 -->
  2. The tag v2.0. Vaibhav sets it himself when the report is pushed ("2027-01-01"). `git tag` shows whether
     it is there: once it is, this point is done. Everything below comes after the tag and is not part of v2.0.
  3. The repair of the early-saved hours: both values kept for every hour ("2026-12-18", first entry).
     It also closes the gap in which a late run could store a forecast after its hour began. It does not
     start before the report is done: until the repair, hours are saved as they are now.
  4. With the next deploy of the API: the decision on `/stats`. From a record over few checked
     hours, and from the forecasts themselves, single readings can be worked out ("2026-12-24 (5)": the
     finding, a proposal, and why it waits). Until then `/stats` stays as it is. The new page shows a
     record's numbers only from 24 checked hours on ("2026-12-24 (6)").

## Commands

- `source .venv/bin/activate` first. Python 3.14 here; the API's Docker image is Python 3.12; CI runs both.
- Tests: `python -m pytest -q`. One file: `python -m pytest tests/test_api.py -q`. The database
  tests are skipped unless `TEST_DATABASE_URL` points at a local Postgres (`docs/testing.md`). CI runs them all,
  and in CI a run with any skipped test fails (`PYTEST_NO_SKIPS`, `conftest.py`).
- The frontend: `cd web`, `npm ci`, then `npm run check` (lint, type check, tests, build, size limit). Node 26.
  `npm run dev` shows the page on this Mac from the saved answers; a word in the address opens a state
  (`web/README.md`). After a build, `npm run look` and `npm run walk` check it in the Mac's own Chrome: not in CI.
- Lint: `python -m pyflakes *.py aqi tests/*.py`
- The old page (not live, kept as the way back): edit `page/template.html`, then `python build_page.py`.
  `--check` only compares.
- Health of the live pipeline: `python healthcheck.py` (it reads the cloud database).
- The live record: `python -m aqi.explore.runsql sql/11_forecasts.sql` and `python -m aqi.explore.runsql sql/12_band.sql`.
- What the hourly job would write, without writing it: `python forecast.py --dry-run`
- The latest runs of the hourly job and of CI (public, no token):
  `curl -s "https://api.github.com/repos/vaibhavpanchal9/pune-aqi/actions/workflows/ingest.yml/runs?per_page=3"`
  and the same with `ci.yml`. Read `created_at`, `head_sha`, `status`, `conclusion`.

## A push to main is a deploy

- Every hour a scheduler starts `.github/workflows/ingest.yml` on main: `ingest.py --hours-back 72`,
  then `forecast.py`, against the cloud Postgres. A broken file on main that either script imports
  breaks the next hourly run.
- Render rebuilds and redeploys the public API when a push touches a file listed under `buildFilter`
  in `render.yaml`. The Docker build runs `tests/test_api.py`; if that fails there is no new image.
  If the API starts importing another module or package, add it to the `Dockerfile`, to `buildFilter`
  and to `requirements-api.txt` (`docs/deploy.md`, `docs/docker.md`).
- A push to main that runs CI deploys the page from `web/`, when every job of that run has passed
  (`docs/deploy.md`, last section). `docs/` is no longer served.
- CI does not run for commits that only change documents or results. Such a push deploys nothing.

## Ask first

Stop and ask before each of these, and say exactly what it will do:

- `git commit`, `git push`, `git tag`. Stage files by name, never with `git add -A` or `git add .`.
- Anything that writes to the cloud database: `ingest.py`, `forecast.py` without `--dry-run`, the scripts
  `backfill.py`, `apply_schema.py` and `make_readonly_role.py` in `aqi/tools/`, or SQL that is not a plain
  `SELECT`.
  Before a change to the schema, copy the `forecasts` table to a file outside the repository.
- A change to what the API serves or what the hourly job writes: model version, stations, tiers.
- A new dependency, a new outside service, or anything that could cost money. Free tiers only.
- Any download: an npm package, a font, a browser. No package may run a script while it is installed
  (`web/.npmrc`); never approve one.

## Never

- Never read, print or copy `.env`, or any key, token, password or connection string. The scripts load
  `.env` themselves. Secrets live only in `.env`, in GitHub Actions secrets, in Render's settings and
  at the scheduler.
- Browser: use Chrome only for the public page (`vaibhavpanchal9.github.io/pune-aqi`) and for public
  documentation. Never open Render, Neon, cron-job.org, GitHub settings, mail, or any page that could show
  a secret.
- Tests never use the cloud database. Database tests run only against a local Postgres.
- Never overwrite a file in `models/`. A new model is a new version file. `models/v2.json` and
  `models/v3_12236457.json` are live.
- Never change or regenerate `data/features_12238693_frozen_2026-11-11.csv`
  (sha256 `4511c99e0868bc1e81e196d90ebbfc5e0035c6036fa2013d90b03002ef691f64`): every number of v1.0
  comes from it. If it is missing or its fingerprint differs, stop and say so.
- Never overwrite the files in `results/` and `figures/` that the README links to: they are v1.0's
  evidence. New work writes new files with new names. `python dataset.py` rewrites
  `data/features_12238693.csv` from the database, so check which file a script reads before running it.
- Never update or delete rows in `forecasts`. A forecast is written once, before its hour. That table
  is the live record and cannot be made again.
- Never move or delete the tag `v1.0`, never force-push, never rewrite history.
- Never edit `docs/index.html` by hand. It is built from `page/`.
- The page's words: every sentence and number on the page was approved and stays in the same words. What is
  to be removed, reworded or added comes to Vaibhav as a list, for a yes. The page shows no measured PM2.5
  value, gives no health advice of our own, and asks no address but our API (`docs/decisions.md`, 2026-12-24).
- For the frontend, never touch `.dockerignore`, `Dockerfile` or `render.yaml`: a change there deploys the API.
- No number goes into the README unless a script in this repository wrote it into `results/`.

## How results are made here

- When a test will decide something, its rule, with the numbers, is committed to `docs/decisions.md`
  before the test runs. Afterwards every number is reported, the bad ones too.
- The test is walk-forward: six 8-week windows, a 24-hour gap, MAE against persistence ("same as
  now"). See `aqi/modelling/splits.py`, `aqi/modelling/train.py` and `results/frozen_run_2026-11-11.txt`.
- Weather as an input: only weather *forecasts* that existed when the PM2.5 forecast was issued. Never
  the weather observed at the target hour: the live service cannot know it, so a test must not either.
- Decisions are appended to `docs/decisions.md` as `## YYYY-MM-DD — title`. Old entries are not
  rewritten; a correction is a new entry. The README says where the model loses, and keeps saying it.

## Easy to get wrong

- Times in the database are UTC, and the station's hours are on the half hour (…:30 UTC, which is the
  full hour in India). Reports and the page show Indian time.
- The station publishes about 4 hours late. "+0 rows" in a run is normal; `healthcheck.py` tells a
  broken job from a late source.
- `alpha` means three things in this code: the ridge penalty (1.0), `ALPHA = 0.20` in
  `aqi/modelling/intervals.py` (the 80% band), and transparency in the plots.
- The page asks `/status`, not `/health`: content blockers stop `onrender.com/health`. Keep both routes.
- Test names are sentences (`test_a_forecast_is_drawn_at_the_hour_it_is_for`), and comments and
  documents are in plain, short English. Keep to that.

## Before saying a step is done

The tests pass, the lint is clean, `npm run check` passes if `web/` was touched and
`python build_page.py --check` if the old page was, the documents that describe the change are up to date, and
the diff has been shown.
