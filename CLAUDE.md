# pune-aqi

PM2.5 forecasts for Pune, 24 hours ahead, running live: an hourly job collects readings and writes
forecasts, a public API serves them, a page shows them. `README.md` is the map ("How it works",
"What is where", "Run it"). `docs/decisions.md` is the dated record of every decision and its reason.
Read the README and the newest entries of the decisions log before changing how anything behaves.

## Where the work stands

- **v1.0** is tagged (30 Nov 2026) and live: one station (Pashan, sensor 12238693), model `models/v2.json`.
- **Now:** growing the project: weather forecasts as an input, and more stations. The plan, and the
  three rules that decide what is adopted (W, S and L), are in `docs/decisions.md`, entry
  "2026-12-13 (2)". Read that entry before touching the models, the hourly job or the API.

## Commands

- `source .venv/bin/activate` first. Python 3.14 here; the API's Docker image is Python 3.12; CI runs both.
- Tests: `python -m pytest -q`. One file: `python -m pytest tests/test_api.py -q`. The database
  tests are skipped unless `TEST_DATABASE_URL` points at a local Postgres (`docs/testing.md`). CI runs them all.
- Lint: `python -m pyflakes *.py tests/*.py`
- The live page: edit `page/template.html`, then `python build_page.py`. `--check` only compares.
- Health of the live pipeline: `python healthcheck.py` (it reads the cloud database).
- The live record: `python runsql.py sql/11_forecasts.sql` and `python runsql.py sql/12_band.sql`.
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
- GitHub Pages serves `docs/` from main: a changed `docs/index.html` is the live page minutes later.
- CI does not run for commits that only change documents or results.

## Ask first

Stop and ask before each of these, and say exactly what it will do:

- `git commit`, `git push`, `git tag`. Stage files by name, never with `git add -A` or `git add .`.
- Anything that writes to the cloud database: `ingest.py`, `backfill.py`, `forecast.py` without
  `--dry-run`, `apply_schema.py`, `make_readonly_role.py`, or SQL that is not a plain `SELECT`.
  Before a change to the schema, copy the `forecasts` table to a file outside the repository.
- A change to what the API serves or what the hourly job writes: model version, stations, tiers.
- A new dependency, a new outside service, or anything that could cost money. Free tiers only.

## Never

- Never read, print or copy `.env`, or any key, token, password or connection string. The scripts load
  `.env` themselves. Secrets live only in `.env`, in GitHub Actions secrets, in Render's settings and
  at the scheduler.
- Browser: use Chrome only for the public page (`vaibhavpanchal9.github.io/pune-aqi`) and for public
  documentation. Never open Render, Neon, cron-job.org, GitHub settings, mail, or any page that could show
  a secret.
- Tests never use the cloud database. Database tests run only against a local Postgres.
- Never overwrite a file in `models/`. A new model is a new version file. `models/v2.json` is live.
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
- No number goes into the README unless a script in this repository wrote it into `results/`.

## How results are made here

- When a test will decide something, its rule, with the numbers, is committed to `docs/decisions.md`
  before the test runs. Afterwards every number is reported, the bad ones too.
- The test is walk-forward: six 8-week windows, a 24-hour gap, MAE against persistence ("same as
  now"). See `splits.py`, `train.py` and `results/frozen_run_2026-11-11.txt`.
- Weather as an input: only weather *forecasts* that existed when the PM2.5 forecast was issued. Never
  the weather observed at the target hour: the live service cannot know it, so a test must not either.
- Decisions are appended to `docs/decisions.md` as `## YYYY-MM-DD — title`. Old entries are not
  rewritten; a correction is a new entry. The README says where the model loses, and keeps saying it.

## Easy to get wrong

- Times in the database are UTC, and the station's hours are on the half hour (…:30 UTC, which is the
  full hour in India). Reports and the page show Indian time.
- The station publishes about 4 hours late. "+0 rows" in a run is normal; `healthcheck.py` tells a
  broken job from a late source.
- `alpha` means three things in this code: the ridge penalty (1.0), `ALPHA = 0.20` in `intervals.py`
  (the 80% band), and transparency in the plots.
- The page asks `/status`, not `/health`: content blockers stop `onrender.com/health`. Keep both routes.
- Test names are sentences (`test_a_forecast_is_drawn_at_the_hour_it_is_for`), and comments and
  documents are in plain, short English. Keep to that.

## Before saying a step is done

The tests pass, the lint is clean, `python build_page.py --check` passes if the page was touched, the
documents that describe the change are up to date, and the diff has been shown.
