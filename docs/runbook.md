# Runbook — pune-aqi

## The system in one paragraph
A GitHub Actions job (`.github/workflows/ingest.yml`, cron `23 * * * *` UTC) runs `ingest.py --hours-back 72`
against OpenAQ v3 and writes to a Neon Postgres (project `pune-aqi`, Singapore). `healthcheck.py` runs
as the job's last step and exits 1 only if OUR last successful run is older than STALE_HOURS (12);
upstream lag (newest reading older than UPSTREAM_HOURS, 6) is a yellow warning, exit 0. Local work
uses the same database through `DATABASE_URL` in `.env`. Nothing depends on the laptop being awake.

## Every day
    python healthcheck.py          # 10 s. Read: runs in last 24h, last run, STATUS.

## Reading the healthcheck
- `STATUS: OK` — nothing to do.
- `OK … UPSTREAM LAG` — our job runs; CPCB/OpenAQ is behind. Nothing to fix. If it lasts > 24 h,
  add the dates to docs/data_quality.md, under "After this report: gaps at the source".
- `STATUS: BROKEN` — no successful run for 12 h. Go to github.com/vaibhavpanchal9/pune-aqi/actions:
  1. No runs at all in the last 12 h → the schedule stalled. Click `ingest` → Run workflow. If it goes
     green, GitHub skipped slots; if the schedule stays dead for a day, push any commit touching
     `.github/workflows/ingest.yml` (re-registers the cron).
  2. Red runs → open the newest, open the red step, read the last 15 lines.
     - `password authentication failed` / `could not connect` → DATABASE_URL secret is wrong or the
       Neon password was reset. Fix the secret under Settings → Secrets and variables → Actions.
     - `401` / `403` from OpenAQ → OPENAQ_KEY secret invalid or rate-limited. Check the key at
       explore.openaq.org → account; 429s clear by themselves within the hour.
     - `500` from OpenAQ three times → their outage; the next run retries. Nothing to do.
     - A Python traceback → a bug. Do not run the same command on the laptop: with the `.env` there, `ingest.py`
       and `forecast.py` write to the live database. Reproduce it without writing there:
       - the forecast step: `python forecast.py --dry-run`. It reads the live database and writes nothing.
       - the ingest step: on the local database. `docker compose up -d db`, then `python -m aqi.tools.seed_local`
         (it copies the stations and the last 30 days; the cloud database is only read). Then the command with
         the local address in front of it, as in docs/docker.md, "Pointing the pipeline at the local database":
         `DATABASE_URL=postgresql://aqi:localdev@127.0.0.1:5433/aqi python ingest.py --hours-back 72`.
         A variable given like this wins over the one in `.env`.
       Then fix, commit, push, Run workflow.

## Where the logs are
- Cloud: Actions tab → run → `ingest last 72 h` step. GitHub keeps logs 90 days.
- Local: `logs/ingest.log` (gitignored) — every local run of ingest.py/backfill.py appends to it.
- Database: `SELECT run_at, mode, status, rows_inserted, error_text FROM ingestion_runs ORDER BY run_at DESC LIMIT 20;`
  (`python -m aqi.explore.runsql -c "..."`). This table is the resume evidence; never delete from it.

## Switching the database
- Neon (default): `DATABASE_URL=postgresql://…` present in `.env`. All scripts use it.
- Local Docker Postgres: comment out the DATABASE_URL line in `.env`; scripts fall back to PGHOST/PGPORT/...
  Note: port 5432 on this Mac is held by a system Postgres (PID 535, user postgres, since Oct 2026);
  the container `aqi-pg` cannot bind it. Re-create it on 5433 when needed:
  `docker rm -f aqi-pg && docker run --name aqi-pg -e POSTGRES_PASSWORD=… -e POSTGRES_DB=aqi -p 5433:5432 -d --restart unless-stopped postgres:16`
  then set `PGPORT=5433` in `.env` and run `python -m aqi.tools.apply_schema`.

## Rebuilding from nothing
    python -m aqi.tools.apply_schema    # tables, indexes, v_features (all IF NOT EXISTS / OR REPLACE)
    python ingest.py --discover         # station registry (19 locations, 13 live PM2.5 sensors)
    python -m aqi.tools.backfill        # Feb 2025 -> today, month by month, skips full months
    python healthcheck.py

## Secrets
Live in three places only: `.env` (gitignored), GitHub Actions secrets, later Render env vars.
Never in code, never in chat, never in a commit. If one leaks: rotate first (Neon: Branches → Roles &
Databases → Reset password; OpenAQ: account page), then update the three places, then worry about how.

## Known upstream behaviour
- OpenAQ Pune feed stops occasionally for days (23–27 Oct 2026; 11–19 Jan 2026; 9–10 Apr 2025).
  The 72-hour lookback refetches the gap automatically when it comes back.
- CPCB hours are IST hours, stored as UTC :30. Convert only for display.
- Zeros and long flat runs are stuck instruments, not air (docs/data_quality.md).
## Hourly trigger (added 8 Nov 2026)

GitHub's own `schedule:` cron is best-effort: between 26 Oct and 7 Nov it delivered 47 runs
in 12 days, about 4 per day (sql/10_gate1_evidence.sql). Since 8 Nov the hourly run is
dispatched from outside GitHub:

- cron-job.org job "pune-aqi ingest": every hour at :00 UTC, POST to
  https://api.github.com/repos/vaibhavpanchal9/pune-aqi/actions/workflows/ingest.yml/dispatches
  with body {"ref":"main"}.
- Auth: fine-grained personal access token "cron-job dispatch" -- this repo only, Actions
  read/write only (GitHub confirmed `x-accepted-github-permissions: actions=write` on the test
  call). Expires 8 Nov 2027 IST. The token lives only inside cron-job.org: not in .env, not in
  Actions secrets, not in this repo.
- The GitHub cron `23 * * * *` stays in ingest.yml as a fallback. Two runs in the same hour
  are harmless: inserts are ON CONFLICT DO NOTHING.
- If runs stop: cron-job.org -> job history shows the HTTP status of each call.
  401 = token expired or revoked (regenerate on GitHub, paste into the job's Authorization
  header). 404 = token lost Actions write, or the workflow file was renamed.
- The header X-GitHub-Api-Version: 2022-11-28 is marked deprecated by GitHub with a sunset
  of 10 Mar 2028. Before then, change it to a newer version.

## The forecast step (added 9 Nov 2026)

After `ingest.py`, the workflow runs `python forecast.py`: for every model listed in `models/live.json` (see
"Which models run every hour" below) it loads the last 14 days of that station's readings, builds the same
features as training (dataset.py), and inserts a forecast for every origin hour of the last 24 h that is
complete and not yet on file. The step prints how many rows
it wrote and the newest forecast; "0 new rows" is normal when no new reading has arrived.
`python forecast.py --dry-run` shows what it would write without writing. The forecast and healthcheck
steps run even if ingest failed.

Evidence: `python -m aqi.explore.runsql sql/11_forecasts.sql` -- Q41 what is on file, Q42 lead time, Q43 live MAE,
coverage and persistence on the same hours, Q44 availability.

A new model version: the steps are under "Model versions and tiers" below. Old rows keep their
`model_version`.

## Model versions and tiers (added 13 Nov 2026)

The hourly job runs the models listed in `models/live.json` (since 18 Dec 2026: "Which models run every hour"
below). `DEFAULT_MODEL` in modelfile.py only says which station is answered when none is named: Pashan, with
models/v2.json. v2 has three tiers (full > day > short); the log line
"origin hours: N in the last 24 h -> full a, day b, short c, no tier d" says which tier served how many
hours. "no tier" hours are the first 3 after a gap, or hours with no reading.

A new version of Pashan's model (brought up to date on 26 Dec 2026 by reading the code, and not tried: no
version of Pashan's model was made after v2). Two of its commands write over files, so read all five steps
before typing one:

1. The rule first: what the new version must beat, with its numbers, goes into docs/decisions.md and is
   committed before anything runs.
2. `python dataset.py` writes `data/features_12238693.csv` again from the database. The frozen file is not
   touched.
3. `python -m aqi.modelling.tiers` tests the tiers. As it is, it writes over `results/tier_comparison.csv` and
   `results/tier_availability.csv`, which the README links as v1.0's evidence, and it has no option for another
   file. It must get one before it is run again: new work writes new files.
4. `python -m aqi.modelling.fit_model --version <a new name>` fits the model and writes `models/<name>.json`. It
   reads the test's numbers from `results/tier_comparison.csv`. It refuses to overwrite an existing model
   file: a version name means one model forever, because rows in `forecasts` refer to it.
5. The file goes live only when `models/live.json` names it for its station. That changes what the hourly job
   writes and what the API serves, and it deploys the API (`models/**` is one of Render's paths). Before that
   push, compare the dry runs as described under "Which models run every hour".

A new station's model (added 21 Dec 2026): `python -m aqi.modelling.fit_model --station <sensor>` writes
`models/v3_<sensor>.json` from the station's frozen feature file. It takes no other option. It stops unless
rule S's frozen result serves that station, and it reads the weather only if rule W's result let it in. Such a
model has the full tier alone, so it issues nothing for an hour whose last 7 days of readings are not complete
(docs/decisions.md, 2026-12-21 (5)). The file goes live only when `models/live.json` names it.

## If the laptop cannot reach the database (13 Nov 2026)

`could not translate host name ... neon.tech` is the laptop's DNS, not Neon and not the pipeline (the
cloud job kept running). Check: `nslookup <host> 8.8.8.8` answers while plain `nslookup <host>` says
REFUSED. Fix: `sudo networksetup -setdnsservers Wi-Fi 1.1.1.1 8.8.8.8` (undo with `... Wi-Fi empty`).

## The live page (added 28 Nov 2026)

**Since the switch of 25 Dec 2026** the live page is the React project in `web/`, and the last job of CI
deploys it ([deploy.md](deploy.md), last section). To change it: change `web/`, run `npm run check` there and
the Python tests, and push to main. It is live when every job of that run has passed. What follows here, and
"Changing the old page" below, were written for the old page, `docs/index.html`. It is kept as the way back
until the new page is proven.

https://vaibhavpanchal9.github.io/pune-aqi/ was `docs/index.html` until then, served by GitHub Pages. It asks
the API from the reader's browser. Since 13 Dec 2026 that file is built from `page/` by `build_page.py`: see
"Changing the old page" below.

- **"Waking the service"** for up to a minute: normal on free hosting. Nothing to do.
- **"The service did not answer"**: open https://pune-aqi-api.onrender.com/health in a new tab.
  - It answers there: the browser is refusing the page. Check that the answer still allows other sites.
    `curl -s -D - -o /dev/null -H "Origin: https://vaibhavpanchal9.github.io" https://pune-aqi-api.onrender.com/health`
    must print `access-control-allow-origin: *`.
  - It does not answer there either: the API is down. Render dashboard > pune-aqi-api > Logs.
- **A banner at the top, "This is a saved copy"**: the page is showing answers stored inside the file,
  not live ones. Press "Try the live service".
- **A change to the page does not show**: Pages needs a minute or two, then reload. The runs are under
  Actions, "pages build and deployment".
- **GitHub Pages itself is down**: open `docs/index.html` from the disk in a browser. It works the same,
  because the API lets any page read it.
- **The forecast shows, but the status line or the record is missing**: the browser stopped one of the
  page's three requests. The last line under "How it runs" names the address. Content blockers do
  this. On the page's first day Brave stopped `/health` (the rule `||onrender.com/health` in the
  EasyPrivacy list), which is why the page asks `/status`.

## Changing the old page (added 13 Dec 2026; not live since 25 Dec 2026)

`docs/index.html` is built from `page/` (`page/README.md` says what each file is). Never edit it by hand.

1. Edit `page/template.html`, then `python build_page.py`.
2. `python build_page.py --check` and `python -m pytest tests/test_page.py -q` must both pass.
3. Optional, a look in a real browser (needs Node and Playwright):
   `node page/check.js "$PWD/docs/index.html" <a folder for the screenshots>`. Its last line must say
   `errors: none`.
4. Commit `page/template.html` and `docs/index.html` together. Until the switch the push was the deploy. Since
   then Pages does not serve this file, so the push changes nothing on the live page.

Since the launch (23 Dec 2026) the page has two stations and three kinds of text:

- **Numbers that change** come from the service: `/status`, `/stats` and `/forecast`, with `?sensor_id=` for
  every station but Pashan.
- **Parts for one station** carry `data-station="<sensor>"` in the template and are shown only for it. The
  stations themselves come from `models/live.json` when the page is built, each with the number of tiers of
  its model; a model with one tier gets the sentences about hours without a forecast. A change to
  `models/live.json` therefore needs `python build_page.py` and a commit of `docs/index.html` in the same push.
- **Fixed numbers** (the weather test, the eight stations, what a forecast needs, the weeks Nigdi's range was
  cut from, the cost of the early-saved hours) are typed in the template. `tests/test_page.py` holds each to
  the result file, the model file or the code it comes from, so a wrong one fails the tests.
- **A new station needs both deploys.** GitHub Pages publishes the page a minute or two after the push; Render
  needs longer to build the API. In between, the page lists a station that the service still refuses, and
  choosing it says "The service did not answer." with a button to try again. Wait until `/status` names the
  new commit before looking at the new station on the page.

- **`--check` says "NOT what page/ builds"**: the built file was edited by hand, or the build was
  forgotten. Run `python build_page.py`, then read `git diff docs/index.html` before committing.
- **CI does not catch a hand-edited page** if the push changes only `docs/index.html`: CI skips pushes
  that touch only `docs/`. Step 2 is the guard.

## Checking an API deploy (added 18 Dec 2026)

After a push that rebuilds the API, `curl -s https://pune-aqi-api.onrender.com/status` must name the new
commit in `commit`. Until it does, Render is still building or the build failed, and the old build answers.
Then `/status`, `/stats` and `/forecast` must answer as before, and the live page must load.

## Which models run every hour (added 18 Dec 2026)

The hourly job runs every model listed in `models/live.json`, the served ones and those under "also_run", each
on its own (docs/decisions.md, 2026-12-18 (15)). The served models run first, in the order of the list, then
those under "also_run". Since the launch of 23 Dec 2026 the list serves Pashan's v2 and Transport
Nagar-Nigdi's v3, and nothing only "also runs" (2026-12-23 (2)). The API serves what the list serves;
`DEFAULT_MODEL` in modelfile.py only says which station is answered when none is named: Pashan.

- **`no weather : <file>: ...`** in the log: Open-Meteo gave nothing usable after three tries, 30 s apart. That
  model issued nothing in this run, the next run tries again, and the run stays green.
- **`FAILED : <file>`**: an error in that model. The other models still ran; the run is red. v2 is first in
  the list, so its forecast is written before a later model can fail.
- **`origin hours : N in the last 24 h -> full 0, no tier N`** and **`nothing to issue this run`** under Nigdi's
  model: its last 7 days of readings are not complete for any hour. That is normal for a model with the full
  tier alone, and the run stays green.
- **`QUIET: <model> has issued nothing ...`** from the healthcheck: a model with several tiers, like Pashan's v2,
  has written nothing for more than 6 hours, for example while Open-Meteo gives no weather. The job stays green.
  The line per model above it says when it last issued, how many hours ahead it has on file, and how many origin
  hours of the day before got no forecast from it: those are lost, their target hours have passed.
- **A model with one tier**, like Nigdi's v3 with the full tier alone, is not called quiet: it issues nothing for
  an hour whose last 7 days of readings are not complete, and that is how it works. Its line also says how many
  of the hours without a forecast had every column, and how old its station's newest reading is.
  - **`MISSED: <model> issued nothing for N hours of the day before that had every column`**: the model could
    have forecast those hours and did not. Look at the runs of that day for `FAILED`. Hours before the model's
    first forecast, and readings that were saved after their target hour began, are not counted. "Every column"
    is decided by `forecast.py`'s own code on the readings in the table now.
  - **`LATE: the newest reading of sensor <id> is N h old`**: that station's readings are more than 6 hours
    old. Theirs, not ours; the job stays green.
- **`models : no lines per model (...)`**: the lines per model could not be made. They are extra: the verdict
  below them is decided as before, by our last good run and the newest reading.
- **Before a push that changes the hourly job**, run today's job and the new one as dry runs with the same
  `--now`, in one go and not near :01, and compare them: they must give the same v2 forecasts. "Today's" is all
  of today's code, what is live on `origin/main`, not only today's `forecast.py`. Python looks for a module in
  the script's own folder first, so a folder with `origin/main`'s version of every changed file makes the old
  run import only today's code; unchanged files come from the repository through `PYTHONPATH`:

  ```bash
  H=/tmp/head; rm -rf $H; mkdir -p $H
  git show origin/main:forecast.py > $H/forecast_head.py
  for f in $(git diff --name-only origin/main -- '*.py' | grep -v / | grep -vx forecast.py); do
      git cat-file -e origin/main:$f 2>/dev/null && git show origin/main:$f > $H/$f
  done
  PYTHONPATH=$PWD python -c "import sys; sys.path[0] = '$H'; import importlib.util as u; \
      print({m: u.find_spec(m).origin for m in ('modelfile', 'dataset', 'db')})"   # where each module comes from
  NOW=$(date -u +%Y-%m-%dT%H:%M:00Z)
  PYTHONPATH=$PWD python $H/forecast_head.py --dry-run --now $NOW > /tmp/old.txt
  python forecast.py --dry-run --now $NOW > /tmp/new.txt
  cmp /tmp/old.txt /tmp/new.txt && echo identical
  ```

  Push only if they are identical. After the push, the next hourly run must be green and write its v2 forecast.
