# Decisions log

One entry per real decision. Date it. Say what you chose and why you rejected
the alternative. This file is where interview answers come from.

---



## 17 Aug 2026 — Store UTC, convert to IST only for display

`measured_at` is `TIMESTAMPTZ` holding UTC. OpenAQ returns both `utc` and
`local` for every timestamp; the parser deliberately reads only `utc`.

Why: FILL THIS IN — Day 2, task 9, in your own words. Cover what would break in
the hour-of-day feature if local time leaked in.

---



## 17 Aug 2026 — Primary key is (sensor_id, measured_at, source)

Rejected: a surrogate `id` column with a separate unique constraint.

Why: FILL THIS IN. Cover why this makes both the hourly job and the backfill
safe to re-run.



## 2026-10-26 — cloud ingest live; resume clock starts

GitHub Actions `ingest.yml` (cron 23 */2 UTC) first fired on its own on 26 Oct 2026 at __:__ UTC,
writing to Neon. "Days running" on the resume counts from this date; the proof is
`SELECT min(run_at) FROM ingestion_runs WHERE status = 'ok'` — manual runs on the same day
don't change the date.

Upstream note: OpenAQ's Pune feed (all 13 live sensors) stopped at 2026-10-23 14:30 UTC.
Our job has run every 2 h since 26 Oct and found nothing new; healthcheck reports it as
UPSTREAM LAG, not as our failure. Track the gap in docs/data_quality.md (Step 5).



## 2026-10-29 — features are computed on a regular hourly grid, never on raw rows

`LAG(value, 24)` means "24 rows back". On the raw measurements table that is 24 hours back only
when nothing is missing in between — and 9.2% of Pashan's hours are missing. Measured on 4 Feb 2026,
after a 17-hour gap: the "24-row" average reached 41 hours back and said 80.4; the true 24-hour
average was 88.5. Decision: every lag, rolling mean and target is computed on a grid with one row
per hour (`generate_series` in `v_features`; `asfreq('h')` in pandas), where a missing hour is a NULL
row. Rows == hours, so row arithmetic is time arithmetic. Verified: `lag_24` equals the reading 24 h
earlier on all 13,452 checkable rows (sql/09_v_features.sql, Q36).

## 2026-10-29 — indexes: look before adding
`idx_measurements_time (measured_at)` has existed since August; it makes `max(measured_at)` an Index
Only Scan Backward (0.03 ms) and the "last N days across stations" query 2.4 ms vs 183 ms as a Seq
Scan. A duplicate index added today was dropped; `idx_measurements_sensor` was dropped too because
it is a prefix of the primary key. Rule: read `pg_indexes` and the EXPLAIN plan before CREATE INDEX.



## 2026-10-30 — value policy (applied in dataset.py before anything else)

Numbers from `quality_report.py`, sections C and D, 30 Oct 2026. A reading becomes NULL (= missing) if:
1. `value < 0` — physically impossible. 8 rows, all Park Street Wakad; 0 at Pashan.
2. `value = 0` — PM2.5 in Pune is never exactly zero; zeros come in flat runs (Nigdi 31 runs,
   Pashan 6 runs of 0.0), i.e. a stuck instrument. 83 rows at Pashan (0.6%).
3. `value >= 985` — the instrument ceiling is 1000; 985+ is "off scale". 5 rows table-wide, 0 at Pashan.
4. The reading belongs to a run of 6 or more identical consecutive values — a frozen sensor
   (Revenue Colony: 191 h at 225.1; Hadapsar: 121 h at 10.6). The whole run becomes NULL.
   At Pashan every such run is 0.0 and already caught by rule 2.
5. The reading is more than 4× above or below BOTH neighbours (spike / dropout). 5 rows at Pashan,
   e.g. 2026-02-03 07:30 (90.3 → 13.0 → 52.1). Thresholds are deliberately loose: a real Diwali-night
   spike is 2–3×, not 4×, and a false positive here costs one hour of training data, not a forecast.
Nothing is ever edited or replaced with a guess; it is removed, and the gap policy decides the rest.



## 2026-10-30 — gap policy (hourly grid; what is filled, what is excluded)

From `quality_report.py` section A, Pashan: 1,354 missing hours — 202 in 163 gaps of 1–2 h, 87 in
25 gaps of 3–5 h, 380 in 33 gaps of 6–23 h, 685 in 8 gaps of a day or more.
1. Readings are placed on a regular hourly grid; a missing hour is a NULL row (see 2026-10-29).
2. A gap of **at most 3 consecutive missing hours is forward-filled** (the last reading carried
   forward). Justification: hour-to-hour change at Pashan is typically ±10 against levels of 20–100
   (Q21), so a 1–3 h carry is a small error; beyond 3 h the daily cycle moves (the 9–10 am peak,
   the 4 pm trough) and a flat carry becomes wrong. This touches at most ~290 of the 1,354 missing
   hours (≈ 21%).
3. **Gaps longer than 3 hours stay NULL.** Any training or evaluation row whose



## 2026-11-01 — the benchmark

Four baselines scored on the last 8 weeks of usable rows at Pashan (5 Sep → 29 Oct 2026, 900 rows,
24 h gap before the test window; `results/baselines.csv`, `python baselines.py`):
persistence MAE 7.99 · mean of last 24 h 8.10 · weekly naive 10.93 · climatology 14.13.
**The benchmark is persistence, MAE 7.99 µg/m³.** Step 8's models are judged against it on the same
rows; Step 7 replaces this single window with five walk-forward folds, and the benchmark becomes the
best baseline's mean across folds. All four biases are negative because the window is a rising season;
climatology (−13.4) is one year of history pretending to be a climate, and is kept as a warning.




## 2026-11-03 — the benchmark, properly

Six walk-forward folds (docs/validation.md), four baselines, `python evaluate.py`,
`results/baselines_folds.csv`. Persistence wins the mean — **9.36 µg/m³** — and folds 1, 2, 3, 6;
in the two monsoon folds the mean of the last 24 h (5.38) and climatology (4.10) beat it. Fold 1
(winter peak, 27 Nov → 9 Jan) is the hardest: 14.95 for persistence, 29.01 for a climatology that
had never seen a winter. Every model in Step 8 is judged on these six folds through the same harness;
it must beat 9.36 on the mean, and the fold-1 number decides whether it is worth deploying.
The 2026-11-01 entry (7.99 on one autumn window) is superseded.



## 2026-11-03 — the v1 model is ridge regression

Eight models and four baselines through the same harness on six walk-forward folds
(`docs/experiments.md`, `results/model_comparison.csv`, deterministic). Ridge on all 21 features:
mean MAE **8.66 µg/m³ vs 9.36 for persistence, −7.5%**; best or within 0.5 of the best in every fold.
Gradient boosting is best in the three mid-year folds but cannot extrapolate into the first winter
(24.8; 20.2 predicting the change) and loses on the mean. The simple model wins, and the reason is
understood. The blend (ridge + boosting-delta, wins folds 2–5) is the candidate for v2 once a second
winter is in the data. Gate 1 condition (2) is met by ridge, not by boosting; the gate asked for a
model that beats the best baseline on walk-forward MAE, and this one does.



## 2026-11-07 — Gate 1 evidence (final check on 15 Nov)
`sql/10_gate1_evidence.sql`: first unattended run 2026-10-26 09:00 UTC; 11.9 days running; 47 live
runs, 0 failed; longest gap between successful runs 11 h 00 m (limit 12 h); mean gap 6.1 h (GitHub
delivers ~4 of 24 hourly slots). Condition (2): ridge 8.66 vs persistence 9.36 on six walk-forward
folds (docs/experiments.md). Both conditions hold; the 14-day mark falls on 9 Nov.



## 2026-11-07 — the v1 band is residual-ratio quantiles, 80% nominal

Three methods on six folds (`results/intervals.csv`, `python intervals.py`). Residual quantiles average
0.806 but swing from 0.60 to 0.97 across folds: errors measured on the previous season do not fit the
next one. Quantile regression is overconfident in five of six folds (0.73). Residual-ratio quantiles —
relative errors, so the band scales with the forecast — cover 0.82 on average, never below 0.73 in any
fold, and 52% of the Poor-or-worse hours (vs 37% and 33%). Width 36 µg/m³: honest, not pretty.
In production the calibration window is always the most recent 8 weeks before retraining, which is
the best any static band can do; v2 candidates are a rolling re-calibration and quantile boosting.
## 2026-11-09 — v1 goes live: ridge + residual-ratio band as JSON, one forecast per hour, never overwritten

**Decision 1 — the product model is a JSON file, not a pickle.** `fit_model.py` refits the Step 8 ridge on
every usable row (10,186 rows, 25 Feb 2025 -> 7 Nov 2026 17:30 UTC) and calibrates the Step 9 residual-ratio
band on the last 8 weeks (789 usable rows: lo_q -0.275, hi_q +0.401), then writes `models/v1.json`: 21 feature
names, 21 means, 21 scales, 21 coefficients, one intercept, the two quantiles, and where each number came from
(rows, dates, library versions, git commit, and the walk-forward MAEs read from results/model_comparison.csv:
8.657 vs persistence 9.357). `forecast.py` applies it with numpy alone.
*Why:* readable and diffable in git; serving needs no scikit-learn; a pickle ties the service to one library
version and runs code on load. `tests/test_forecast.py` proves the JSON reproduces scikit-learn to 1e-8 and
that `forecast.predict` equals `intervals.residual_band(ratio=True)` on unseen rows: the service serves
exactly what was evaluated.

**Decision 2 — one horizon, first forecast stands.** Every hour, after ingest, `forecast.py` issues a forecast
for each origin hour of the last 24 h that has a complete feature row and whose target hour is still ahead.
A row in `forecasts` is written once (`ON CONFLICT DO NOTHING`); point and band are clipped at 0.
*Why one horizon:* 24 h ahead is what was evaluated; 24 separate models would be 23 unevaluated ones (a v2
candidate). *Why never overwrite:* a forecast that stands is what a user would have been told, so
forecast-vs-actual (sql/11_forecasts.sql, Q43) is a true live score. *Why clipping is free:* it can only move
a number towards the actual, so the walk-forward MAE and the coverage still hold.

**Known limits, measured rather than hidden.**
1. Readings arrive late (the primary station was 11.3 h behind at the first run), so the newest forecast
   reaches 24 h minus the lag: 12.7 h on 9 Nov. Q42 tracks issue delay and lead time.
2. No forecast is issued when any feature is missing: a gap longer than 3 h removes rows at every lag offset
   after it. Q44 tracks availability. A fallback model on fewer lags is a v2 candidate.
3. The spike/dropout rule needs the next reading, so it cannot be applied to the newest hour at issue time:
   a spike there is forecast from, and only later removed from training data.
4. The first 13 forecasts were issued at 10:17 IST on 9 Nov and straddle Diwali night (8 Nov): the 23:00 IST
   forecast of 138 µg/m³ carries the festival reading forward. Q43 scores it on 10 Nov.

## 2026-11-10 — the API: three read-only endpoints, served sensor and model read from the model file

`app.py` (FastAPI, Pydantic models, /docs generated) over `service.py` (one function per endpoint,
one connection per request). `/health` reuses healthcheck.py's thresholds by importing them; `/forecast`
returns 200 with an empty list when nothing is on file, 404 for a sensor without a model, 422 for a
non-integer id; `/stats` puts the live record (as issued, never revised) next to the walk-forward figure.
The served sensor, version, horizon and band come from models/v1.json so the API cannot drift from
forecast.py. Tested at the HTTP layer with fakes (tests/test_api.py); the SQL is checked by
`python service.py` against Neon.

**First live day (results/live_2026-11-10.txt).** 13 hours scored, all on 9 Nov, the day after Diwali:
MAE 33.2, bias -24.6 (under-forecast), coverage 0.615, persistence MAE 46.3. Not a verdict; a record.

**Availability failure, day one.** After the Diwali-night gap the station came back, but for 24 h no
origin row had every lag present: 21 hours in the window, 0 complete, 0 forecasts issued. Fix planned
for 11 Nov: fallback tiers of the same ridge recipe on shorter lag sets, each evaluated on the same
six folds, used when the full row is incomplete.

## 2026-11-13 — v2: fallback tiers, so a gap costs hours instead of a day

**Problem (measured).** v1 needs every lag back to 168 h. After the Diwali-night gap it issued nothing for
24 h; on 13 Nov only 40 of the last 168 hours had a forecast (sql/11_forecasts.sql Q44). Over the 48 test
weeks the full feature row is complete for 73% of hours (80% of the hours the station reported).

**Decision.** Keep the full ridge and add two smaller ones of the same recipe: `day` (no 48/144/168 h
lags; needs 24 h of history) and `short` (no lag beyond 3 h; needs 3 h). Each hour forecast.py uses the
richest tier whose features are all present and records it in `forecasts.tier`. Missing lags are never
invented. Model file models/v2.json; v1 stays in the repository and its rows keep their version.

**The rule, written before the numbers.** A fallback tier ships only if it beats persistence on the hours
it would actually serve (no richer tier complete), out of sample.

**Evidence (tiers.py, six folds of 8 weeks, pooled; results/tier_comparison.csv, data to 12 Nov).**

| tier | hours served | MAE | persistence, same hours | band coverage there |
|---|---|---|---|---|
| full | 5,532 | 8.60 | 9.31 | 0.81 |
| day | 908 | 7.89 | 9.08 | 0.87 |
| short | 382 | 10.15 | 10.67 | 0.83 |
| cascade (v2) | 6,822 | 8.59 | 9.36 | |
| full only (v1) | 5,532 | 8.60 | 9.31 | |

Both fallbacks pass. `short` passes narrowly (5% better than persistence) and is kept because the
alternative is no forecast. On the hours all three can do, dropping lags costs little: 8.60 (full),
8.70 (day), 8.77 (short). The 48/144/168 h lags buy about 1%.

**What it buys (results/tier_availability.csv).** Hours that can be forecast over the 48 test weeks:
73% -> 86% -> 91% of all hours; 80% -> 93% -> 99% of the hours with a reading. 1,290 more forecast
hours (+23%) at the same MAE (8.59 vs 8.60).

**A number that moved, and why.** The full tier's mean-of-folds MAE is 8.91 here, not the 8.66 of 3 Nov
(results/model_comparison.csv). Same model, same recipe: the folds are anchored on the newest data, nine
more days have arrived, and the last fold now contains Diwali week. Every reported number therefore
carries its evaluation date. Before the v1.0 write-up the whole comparison is rerun once on a frozen end
date (splits.walk_forward now takes `end=`).

**v1's live record at the switch (results/live_2026-11-13.txt).** 37 hours scored, MAE 18.75 against
25.48 for persistence, coverage 0.757, starting with the day after Diwali.

**Mistake of the day, and the guard.** The first attempt ran the old fit_model.py (the new files had not
been downloaded) and replaced models/v1.json with a refit still named v1. Nothing was issued from it
(0 new rows) and the file was restored from git. fit_model.py now refuses to overwrite an existing model
file, with a test. Commands in a list are now chained with && so a failed step stops the rest.

## 2026-11-15 — Gate 1: passed

**Condition 1: the cloud job has run unattended for 14+ days with no gap over 12 hours.** Met.
results/gate1_2026-11-15.txt: first run 26 Oct 09:00 UTC, 19.8 days, 246 runs, 0 failed, longest gap
11 h 00 m (30 Oct). All ten longest gaps are from before 8 Nov, when GitHub's own schedule was the only
trigger; since the external timer there are 28 runs a day.

**Condition 2: a model beats the best baseline on the walk-forward test.** Met. Ridge 8.66 vs
persistence 9.36 µg/m³, mean of six folds, data to 3 Nov (results/model_comparison.csv); v2 cascade
8.59 vs 9.36, pooled over six folds, data to 12 Nov (results/tier_comparison.csv).

**What the gate does not say (results/live_2026-11-15.txt).** The live record is running well behind
the test record:

| | scored hours | MAE | persistence, same hours | coverage of the 80% band |
|---|---|---|---|---|
| v1, 9-14 Nov | 61 | 19.2 | 22.5 | 0.69 |
| v2, 13-15 Nov | 48 | 22.4 | 23.4 | 0.50 |

Both still beat persistence, v2 only just. These are the days after Diwali with levels around 60-100,
the range where error analysis found the model weakest, and the forecasts run 8-10 µg/m³ low: the season
is rising and the band was calibrated on calmer weeks (the fold-1 / fold-6 failure, in milder form).
48 consecutive hours are about two days of independent evidence, so no change is made on this.
**Checkpoint: 29 Nov (Gate 2), with about 300 scored hours.** If live coverage is still under 0.70 the
band calibration is revisited before the write-up; the write-up reports live next to walk-forward
either way.

**The tiers, two days after shipping.** Since v2 (13 Nov) every hour has had a forecast (24/24, 24/24,
11/11 so far today; Tue 10 Nov had none). From Sunday 00:00 IST the `day` tier is serving: the 144-hour
lag has reached the Diwali-night gap, the "again six days later" hole in which v1 would have gone silent.

## 2026-11-16 — the API in a container

Dockerfile (three stages: base, test, runtime), docker-compose.yml (a local Postgres on 127.0.0.1:5433
plus the API; a `cloud` profile for the same image against Neon), seed_local.py (copies a month from Neon
into the local database and refuses any target that is not on this machine). Commands in docs/docker.md.

Choices: (1) the image holds only the API. No pandas or scikit-learn, because the model is JSON and the
forecasts are in the table: 250 MB on disk, 55 MB compressed. (2) The tests run inside the build, and the
runtime stage copies a marker from the test stage: no passing tests, no image. (3) Non-root user; `.env`
is excluded from the build context; secrets arrive as environment variables at start. (4) The container
health check asks `/`, not `/health`: a database query every 30 s would keep the free-tier database
awake. (5) Host ports are bound to 127.0.0.1; the local database password in the compose file is for the
throwaway container only and is not a secret.

First run: build 20.7 s, 8 passed in 0.36 s inside the container, `/health` "ok" from the cloud profile
and from the local stack after seeding (19 locations, 215 sensors, 7,169 readings, 298 runs, 160
forecasts). Live record on the same day, v2 after 75 scored hours: MAE 18.4 vs persistence 19.3,
coverage 0.57; first 9 hours of the `day` tier: 7.6 vs 4.8. Checkpoint stays 29 Nov.

## 2026-11-18 — the API is public: https://pune-aqi-api.onrender.com

Render free web service in Singapore (the database's region), built from the Dockerfile by `render.yaml`.
Gate 2's condition (the service live on a public address, returning forecasts with bounds) is met on
18 Nov; the formal check stays on 29 Nov together with the live-record checkpoint.

Choices: (1) **least privilege.** The API logs in as `aqi_api`, which can SELECT five tables and nothing
else (make_readonly_role.py; a DELETE is refused, checked by the script). The owner credentials stay with
the ingestion job. (2) **A short cache** in service.py (30 s health, 60 s forecast, 300 s stats): forecasts
change once an hour, and without it every public request would open a database connection. Errors are
never cached. (3) **Infrastructure in the repository:** render.yaml holds everything except the one
secret, which is typed into Render once. (4) **Build filter:** only changes to files inside the image
trigger a build. (5) Health check on `/`, not `/health`.

First latency (results/latency_2026-11-17.csv, from Pune, service awake): p50 about 180 ms and p95
between 250 and 320 ms on every endpoint. Known limit: the free host sleeps after 15 idle minutes and
takes about a minute to wake; to be measured.

## 2026-11-18 — CI, coverage, and two clocks for latency

**CI (.github/workflows/ci.yml).** Every push that changes code runs pyflakes and the whole suite on
Python 3.12 (the cloud job and the image) and 3.14 (the development machine), and builds the Docker
image, whose own build runs the API tests. Green on the first run. Pushes that touch only docs, notes,
results or figures are skipped. The hourly `ingest` workflow was left untouched: its unattended record
matters more than clearing a deprecation warning.

**Coverage: 36.4% of 1,809 statements, 81 tests.** The split is the point: the calculation and decision
code is covered (metrics and app 100%, transform 80%, tiers 76%, dataset 71%); everything that talks to
the database or the internet, and the command-line wrappers, is at or near 0%. No file is excluded to
improve the figure. CI fails below 35% so it cannot slide. Next: tests against a real Postgres in CI,
because no SQL statement has an automatic test yet.

**requirements.txt** was stale (pandas 3.0.3 pinned, 3.0.5 installed; numpy, matplotlib, pyflakes
missing). Regenerated from the environment; CI installs exactly these 13 pins.

**Latency.** A morning run showed 2 s per request against 180 ms the night before. `curl -w` showed a
1.4 s round trip on that network: three round trips, no server time. The API now sends a `Server-Timing`
header and bench.py reports both clocks: about 1 ms from memory, 44-81 ms with a database query, 617 ms
when the database is asleep too; 260 ms end to end that evening. Cold start of the free host: 14-25 s,
measured three times.

## 2026-11-19 — the SQL gets tests: a real Postgres, on the laptop and in CI

**The hole.** Until today no test touched a database. The API routes were tested with fake queries,
and the SQL itself was only ever checked by hand (`python service.py`, `runsql.py`). The coverage table
of 18 Nov showed it: `db.py` 20%, `ingest.py` 0%, `openaq_client.py` 0%, `service.py` 56%.

**What was added.** 51 tests, 81 → 132 (commit de2ec40). How to run them: `docs/testing.md`.

- `tests/test_db_integration.py` (25): applies `schema.sql` to an empty Postgres and runs the real
  queries. Readings are saved once however often they are offered; an ingest run ends with the right
  row in `ingestion_runs` (ok / partial / failed); `forecast.py` end to end; the queries behind
  `/forecast`, `/stats` and `/health`; the copy to a local database; the read-only role.
- `tests/test_openaq_client.py` (17): what the client retries (network errors, 429, 5xx), what it never
  retries (401, 410, 422), how long it waits, and paging. No internet: `requests.get` and `time.sleep`
  are replaced.
- `tests/test_local_tools.py` (9): `.env` is only ever changed one line at a time, the copy script only
  writes to this machine, and which request "p95" is.

**Decisions.**

1. A real Postgres, not a mock and not SQLite. What needs testing is Postgres behaviour itself:
   `ON CONFLICT DO NOTHING`, the foreign key, `DISTINCT ON`, `generate_series` in `v_features`, what a
   role may and may not do. A mock would test my idea of Postgres, not Postgres.
2. The tests only run against a Postgres on this machine, and never use the database named in the URL:
   they create two scratch databases beside it and drop them at the end. Before any table is emptied,
   the fixture checks that the project's own `get_conn()` really landed on the scratch one.
3. OpenAQ stays fake in the database tests (prepared answers instead of downloads), so no test needs
   the internet or the API key.
4. Without `TEST_DATABASE_URL` the 25 database tests are skipped, so plain `pytest` works with Docker
   off. CI must never skip them silently, and the coverage floor guards that: it is now 55%, between
   46.88% (without the database tests) and 60.19% (with them).
5. The same image (`postgres:16-alpine`) and the same address locally and in CI, so one command line
   works in both places. In CI it is a service container: an empty Postgres that lives for one job.

**Numbers** (laptop, Python 3.14.7). With the database: 132 passed, coverage 60.19% (1,090 of 1,811
statements), up from 36.43% (659 of 1,809). Without it: 107 passed, 25 skipped, 46.88% (849 of 1,811).
By file: `db.py` 20 → 92, `ingest.py` 0 → 99, `openaq_client.py` 0 → 100, `forecast.py` 55 → 99,
`service.py` 56 → 96, `make_readonly_role.py` 0 → 71, `seed_local.py` 0 → 69, `bench.py` 0 → 46.
CI: three green on de2ec40 (Python 3.12, Python 3.14, image).

**What the tests found.**

- A bug in `bench.py`. "p95" over the default 30 requests was the 28th value of 30, which is the 93rd
  percentile: the rank was `round(28.5)`, and Python rounds that to 28. It now rounds up (the 29th).
  Every p95 measured before today with 30 requests is therefore slightly too low. The latency numbers
  get measured again before they are used anywhere.
- Nothing wrong in the SQL. The `/stats` query was checked against a case worked out by hand (three
  scored forecasts: MAE 10.0, bias -6.67, coverage 0.667, persistence MAE 8.33; readings of 0 and 990
  left out by the value policy) and it matched.
- `forecast.py` end to end, on made-up readings. Ten days of hourly readings with the newest 3 h old
  give 21 forecasts, all `full`; a second run adds 0; one more reading adds 1. With two 5-hour holes:
  12 `full`, 4 `day`, 5 `short`, and no origin hour without a forecast.

**Known gaps, written down and not fixed today.**

- `healthcheck.py` is at 12%. Its rule is the one `service.health()` uses, and that is tested; the
  script itself is not.
- `run_ingest` only catches `OpenAQError`. Any other exception ends the run with its row still saying
  `running`. To fix, with a test first.
- The ingest tests replace `flatten_hours` with a fake. It has its own tests, but no test yet takes a
  real API answer all the way into the table.
- One-off scripts stay untested on purpose: `explore_api.py`, `audit_sensors.py`, `backfill.py`,
  `quality_report.py`, `apply_schema.py`, `runsql.py`.

## 2026-11-19 — the band stays: sizing it from recent errors does not earn a switch

**The worry.** Live, the full tier of v2 has 125 scored hours and 65.6% of the actuals fell inside a
band meant to hold 80% (`results/live_2026-11-19.txt`). The band is sized once, from the relative
errors of the last 8 weeks before the model was fitted, and never changes. Two suspects: eight weeks
reaches too far back, or "once" is the problem and the band should learn from its own recent misses.

**The experiment** (`band_calibration.py`, results in `results/band_calibration.csv`). The same ridge,
the same six folds and the same rows as Step 9, with the band sized eight ways: once, from the last
8, 4 or 2 weeks; or re-sized for every forecast from the errors of the last 56, 28, 14, 7 or 3 days.
An error is used only once it is known, 24 hours after its forecast; the tests pin that to the hour.
The script's 8-week band equals the live recipe exactly (largest difference 0.00e+00). The rule for
switching was written at the top of the script before it was run on the real data.

| Scheme | Mean coverage | Worst fold | fold_miss | Width | Interval score |
|---|---|---|---|---|---|
| static_8w (live) | 0.814 | 0.721 | 0.049 | 31.4 | 45.01 |
| static_4w | 0.759 | 0.670 | 0.058 | 26.0 | 43.80 |
| static_2w | 0.722 | 0.531 | 0.101 | 24.6 | 46.64 |
| rolling_56d | 0.798 | 0.743 | 0.040 | 29.1 | 43.88 |
| rolling_28d | 0.777 | 0.720 | 0.040 | 28.2 | 43.97 |
| rolling_14d | 0.765 | 0.718 | 0.035 | 28.4 | 44.60 |
| rolling_7d | 0.751 | 0.727 | 0.049 | 28.9 | 47.13 |
| rolling_3d | 0.721 | 0.637 | 0.079 | 28.2 | 49.90 |

Data: 10,225 usable rows through 11 Nov 2026 (the feature file written on 13 Nov, when v2 was fitted).
Test windows: 11 Dec 2025 to 11 Nov 2026.

**What it says.**

1. A shorter look-back is worse, not better. Sized once from 2 weeks, one fold drops to 0.531.
2. The shorter the memory of a rolling band, the lower its coverage: 0.798, 0.777, 0.765, 0.751, 0.721.
   With 7 days it is under 0.80 in all six folds. Errors come in runs of days; a short window has
   seen only the current kind of day, and the next kind falls outside.
3. Re-sizing with the same 8-week memory (rolling_56d) helps a little: fold_miss 0.040 against 0.049,
   a band 7% narrower, interval score 43.88 against 45.01. That is real but small.
4. Shifting the point forecast to the middle of its band does not help. Mean MAE over the folds: plain
   ridge 8.91, shifted 8.93 at best (rolling_56d) and 9.99 at worst (rolling_3d). Persistence: 9.61.

**Decision: the band stays as it is.** The rule asked for a fold_miss at least 0.02 lower than the
live band's. The largest gain is 0.014 (rolling_14d), and that scheme holds only 0.765 on average.
The expectation was that a rolling band would win. It does not, and a band that re-sizes itself is
one more moving part that has not earned its place.

**Where the live band misses** (`sql/12_band.sql`, Q46 to Q48).

- On both sides: of 125 actuals, 19 fell below the band and 24 above. The band's edges are -0.253 and
  +0.416 of the forecast; the live errors' 10th and 90th percentile are -0.290 and +0.557, with the
  middle at +0.116. So this week's errors are wider than the band and lean high.
- On a few days: 13, 14 and 15 Nov hold 31 of v2's 44 misses. The daily mean went 71.6, 78.1, 54.0:
  two days the level ran 15 to 20 above the forecast, then one day 20 below it. Persistence was about
  as far off on those days (MAE 17.4, 19.9, 26.3 against the model's 20.2, 20.7, 20.7): no forecast
  built on the day before saw these swings coming. On 16, 17 and 19 Nov coverage was 0.83, 0.92 and
  0.89. On 18 Nov the level jumped again (89.7 against a forecast of 66.2) and coverage was 0.74.

**Also seen, and to be said plainly in the write-up.**

- In the winter fold (11 Dec to 3 Feb) the ridge does not beat persistence: MAE 16.27 against 15.98.
  In the other five folds it does (9.76 / 10.70, 8.57 / 9.84, 4.73 / 5.21, 4.47 / 5.29, 9.66 / 10.66).
  The live tie (18.60 against 18.54) is at winter-like levels, so it matches the record rather than
  contradicting it. The yearly average hides this.
- Six 8-week test windows cover 48 weeks. 12 Nov to 10 Dec has never been a test window, and that is
  where the live record is now.

**Still open.** The band holds 0.81 over 48 weeks, but nothing yet says how far a single week can
stray from that. Next: week-by-week coverage inside the walk-forward folds, so that the live number
on the 29 Nov checkpoint is judged against that spread and not against 0.80 alone.

## 2026-11-20 — one week at a time: a yardstick for the live number

**The question.** Step 15 kept the band: over the 48 test weeks it holds 0.81 of the actuals. Live it
held 0.656 after its first week (19 Nov). A figure for a whole year cannot say whether one week at
0.66 is a band gone wrong or an ordinary bad week. So: how far did single weeks stray in the record?

**What was done** (`band_weekly.py`, `results/band_weekly.csv`, `figures/band_weekly.png`). Every
walk-forward test row is scored with the band exactly as it is live, then each 8-week test window is
cut into single weeks and into fortnights, and each block is scored alone. A block counts only if at
least half of its hours have a scored forecast. Self-check: the six fold coverages come out as in
Step 15 (0.823, 0.775, 0.721, 0.847, 0.871, 0.847), and all 5,532 test rows sit in exactly one block.

| Block | Counted | Left out | Lowest | 10th pct | Median | 90th pct | Highest | Under 0.70 | Under 0.65 |
|---|---|---|---|---|---|---|---|---|---|
| One week | 36 | 12 | 0.60 | 0.67 | 0.83 | 0.94 | 0.97 | 5 | 3 |
| Two weeks | 19 | 5 | 0.64 | 0.73 | 0.80 | 0.92 | 0.94 | 1 | 1 |

**How to read the live number with it.**

- One week swings a lot. 5 of 36 test weeks were under 0.70, about one in seven. Three were lower than
  the live band's first week (0.656). A bad week, and not an unheard-of one.
- Two weeks swing much less. Only 1 of 19 fortnights was under 0.70, and the median is 0.80.
- So the checkpoint line was put in a sensible place. On 29 Nov the full tier will have about 16 days
  of record. Under 0.70 then would be worse than 18 of 19 fortnights in the record: unusual, and to be
  reported as such. At or above 0.70 is inside what the record shows.
- The number judged on 29 Nov is the coverage of v2's full tier, the one that was flagged. Today it is
  0.677 on 158 scored hours (all of v2 together: 124 of 176, 0.705).

**The same yardstick for accuracy.** The ridge had the lower MAE in 33 of 36 test weeks and 16 of 19
fortnights. All three losing weeks are in the winter fold (11 Dec to 3 Feb; ridge MAE / persistence
MAE of 1.12, 1.17 and 1.06), which fits what Step 15 showed for that fold. Of the three losing
fortnights two are in the winter fold (1.03, 1.02) and one is in the monsoon fold (1.21; it contains
a thin week).

**Live today** (`results/live_2026-11-20.txt`). Full tier of v2, 158 scored hours: MAE 17.58 against
18.34 for persistence (4% lower; it was a tie until now); bias -2.18; coverage 0.677. Day by day since
16 Nov the band held 0.83, 0.92, 0.74, 0.75 and 0.83. Availability: 168 of 168 hours again.

**What the yardstick does not cover.**

- 12 of the 48 test weeks are left out because fewer than half of their hours have a full-tier
  forecast. Six of them are in January and February 2026 (8 to 28 Jan, 5 to 25 Feb) and three are the
  last three weeks before v2 was fitted (22 Oct to 11 Nov). So the yardstick has less winter in it
  than the calendar has.
- 12 Nov to 10 Dec has never been a test window, and that is where the live record is.

**Decision.** Nothing changes in what is served. The 29 Nov checkpoint stands as written, now with
something to judge the number against.

## 2026-11-21 — one data file, every number

**Why.** The walk-forward folds are counted back from the newest row, so every time the feature file
grew, every number moved a little (ridge against persistence was 8.66 vs 9.36 on 3 Nov and is 8.91 vs
9.61 now). The result files had been written on different days: five of them on 3 to 7 Nov from older
data, the rest since 13 Nov. A write-up that quotes them side by side would be mixing data sets.

**What was done.** The feature file of 13 Nov, the one v2 was fitted on, is frozen, and all eight
evaluation scripts were run on it in one go.

- The file: 10,225 usable rows through 11 Nov 2026 23:30 UTC. Its SHA-256 fingerprint is
  `4511c99e0868bc1e81e196d90ebbfc5e0035c6036fa2013d90b03002ef691f64`. A copy is kept as
  `data/features_12238693_frozen_2026-11-11.csv`. The `data/` folder is not in git; the fingerprint is.
- The run: `results/frozen_run_2026-11-11.txt` holds the whole output, with the fingerprint on top.
- The proof that it is one file: after the run git showed the five old result files and their figures
  as changed, and the `tier_` and `band_` files as unchanged. Those were regenerated byte for byte.

**The numbers for the write-up.** Test design: six 8-week windows, 11 Dec 2025 to 11 Nov 2026,
5,532 scored hours for the full model.

| What | Number | File in `results/` |
|---|---|---|
| Ridge against persistence, mean of the six folds | MAE 8.91 against 9.61, 7.3% lower | `model_comparison.csv` |
| The same, all scored hours together | 8.60 against 9.31, 7.6% lower | `error_analysis.csv` |
| Folds the ridge wins | 5 of 6; not the winter fold (16.27 against 15.98) | `model_comparison.csv` |
| Gradient boosting, five variants | 9.73 to 10.72, all worse than persistence; up to 21.85 in the winter fold | `model_comparison.csv` |
| Slices where persistence wins | 3 of 26: the winter fold, January 2026, hours above 90 | `error_analysis.csv` |
| Hours above 90 µg/m³ (253 of 5,532) | ridge 27.47 against 22.99 | `error_analysis.csv` |
| 80% band that scales with the forecast | coverage 0.814, worst fold 0.721, width 31.4 | `intervals.csv` |
| Fixed-width band | 0.791 on average, but 0.522 to 0.964 across folds | `intervals.csv` |
| Quantile regression band | 0.701 | `intervals.csv` |
| The chosen band in hours above 90 | 0.463 | `intervals.csv` |
| Hours with a forecast: full, +day, +short tier | 73.3%, 85.5%, 90.6% of all hours | `tier_availability.csv` |
| All tiers together against the full tier alone | MAE 8.592 on 6,822 hours against 8.601 on 5,532 | `tier_comparison.csv` |
| Band sized eight ways | the live one stays; the best other gains 0.014, the rule asks 0.02 | `band_calibration.csv` |
| One week at a time | under 0.70 in 5 of 36 weeks and in 1 of 19 fortnights | `band_weekly.csv` |

**Limits the write-up has to state, each with its number above.**

- Winter. The ridge does not beat persistence in the winter fold, and loses in January.
- Bad-air hours. Above 90 µg/m³ the ridge is worse than persistence, and the 80% band holds only 46%
  of the actuals. Those are 253 hours, 4.6% of the record, and they are the hours people care about most.
- 12 Nov to 10 Dec has never been a test window.

**Rules from here.**

- `python dataset.py` is not run again until the write-up is finished. If it is, the frozen file comes
  back with `cp data/features_12238693_frozen_2026-11-11.csv data/features_12238693.csv`, and
  `shasum -a 256` must print the fingerprint above.
- README and resume take their numbers from this run. Dated notes and earlier entries keep theirs:
  they were true for the data of their day.
- 151 automated tests as of today (126 without a database, 25 against Postgres).

## 2026-11-22 — a new README, and a forecast picture that does not flatter

**The README** was still the "in progress" page of 30 Oct. It is rewritten: what the project is, how
it works, the results of the frozen run (each number linked to its result file), where the model
loses, the live record with its date, how to run it. Every link in it is checked against git.

**The old forecast picture was wrong in three ways** (`figures/intervals.png`, from `intervals.py`,
7 Nov). Seen only when the README showed it on GitHub:

- Its title said "last 14 days", but it drew the last 336 scored hours, and with the holes in the
  data those run from early October to mid-November: five weeks.
- It joined the points on both sides of a hole with a straight line, so a week without data looked
  like a week with a flat forecast.
- It drew each forecast at the hour it was made, not the hour it was for. Everything was a day off.

**What replaces it in the README** (`readme_figures.py`, tested in `tests/test_readme_figures.py`):

- `figures/forecast_example.png`: an ordinary fortnight chosen by a rule, the most recent 14 days of
  the test windows with at least 80% of the hours present. That is 22 Sep to 6 Oct 2026: 272 of 336
  hours, MAE 7.51 against 8.21 for persistence, 77% of the actuals inside the band.
- `figures/forecast_diwali.png`: 5 to 11 Nov 2026. Highest reading 285 µg/m³ on Mon 9 Nov at 09:00 IST;
  the forecast for that hour was 77, band up to 113. Only 62 of the 168 hours have a forecast and a
  reading. It is in the README under "Where it loses".

Both draw a forecast at the hour it is for, and break the line at every missing hour.

**Left as it is for now.** `figures/intervals.png` and the function that draws it. The README no longer
shows it. To fix when `intervals.py` is next run.

157 automated tests as of today (132 without a database, 25 against Postgres).

## 2026-11-23 — a crashed run can no longer stay "running"; latency measured again

**The gap** (written down on 19 Nov). `run_ingest` only caught OpenAQ's refusals. Anything else, a bug,
an answer in a new shape or a database error, killed the job after `start_run` had written the row.
The row then said `running` for ever, and `finish_run`'s own rule ("always call this, including on
failure") was not kept.

**The fix** (`record_crash` in `ingest.py`). On any other error the job now rolls back, closes the row
as `failed` with `crashed: <the error>`, and raises the same error again, so the job still turns red.
The rollback has to come first: after a failed statement Postgres refuses everything else in that
transaction. If the row cannot be closed either, because the database itself is gone, that is logged
and the first error is still the one raised.

- **Stop loudly, do not skip.** An OpenAQ refusal is the source's problem, so that sensor is skipped
  and the run goes on. Anything else is our problem, and a job that carried on would turn a bug into
  quietly missing data.
- **Still not covered.** A job killed from outside (cancelled, out of time) cannot write anything, so
  its row stays `running`. `healthcheck.py` shows such rows under "runs in last 24h".

**Tests first.** Four tests in `tests/test_db_integration.py`. Three of them failed on the old code in
exactly this way: the row said `running`, and after a database error the connection refused every
further statement. They also fail if the rollback is removed, if the error is swallowed, or if a
failing recorder hides the first error. Before pushing, one real run by hand: 13 sensors, 52 rows
seen, 0 new, status ok.

**`healthcheck.py` is tested too** (six tests, coverage 12% → 98%): green; their data late is green
with a warning; red after 12 hours without a successful run; a failed run does not count as alive and
its error is shown; a partial run counts; an empty database is red and not a crash.

**Numbers.** 167 tests: 132 without a database, 35 against Postgres. Coverage with the database
61.4% (1,346 of 2,191 statements).

**Latency, measured again** with the p95 corrected on 19 Nov (`results/latency_2026-11-23.csv`; from
Pune, 30 requests per endpoint, 23 Nov 17:27 IST):

| Endpoint | End to end, p50 | End to end, p95 | Server, answer in cache (p50) | Server, first request |
|---|---|---|---|---|
| `/` | 128 ms | 285 ms | 0.6 ms | 0.8 ms |
| `/health` | 124 ms | 187 ms | 0.8 ms | 45.1 ms |
| `/forecast` | 122 ms | 244 ms | 1.1 ms | 38.0 ms |
| `/stats` | 125 ms | 211 ms | 0.8 ms | 61.7 ms |

For the three data endpoints the first request is the one that asks the database; after it the answer
is in the cache. Waking the free server from sleep took 17.5 s. These numbers replace the ones of 17
and 18 Nov, whose p95 was the 28th of 30 values.

## 2026-11-24 — why the ridge loses in bad air and in winter

**The question.** Step 8 found where the ridge loses to "same as now": in the hours above 90 µg/m³
(27.47 against 22.99 in the frozen run) and in the winter window (16.27 against 15.98). It did not say
why. My guess in the week-4 notes: the ridge pulls high values back towards the usual level, and in a
long bad spell "same as now" is closer.

**What was done.** `error_direction.py` takes the same 5,532 test forecasts (its first line repeats
Step 8's 8.60 against 9.31) and looks at which way the errors go. Bias is forecast minus actual, so a
negative bias means the forecasts ran low. Four tables in `results/error_direction.csv`; the sorting
is tested in `tests/test_error_direction.py`.

**1. How the hours are sorted decides the answer.** The band of 90 µg/m³ and more, sorted two ways:

| Sorted by | Hours | Reading at the time | Ridge forecast | Actual a day later | Ridge MAE | Persistence MAE |
|---|---|---|---|---|---|---|
| what came (Step 8's way) | 253 | 92.4 | 82.3 | 108.4 | 27.5 | **23.0** |
| what was known when the forecast was made | 250 | 106.3 | 91.2 | 95.5 | **18.5** | 21.6 |

Picking hours by how they turned out makes every forecaster look too low on the high ones, because
nobody knows in advance which hours will be the extreme ones. Persistence is too low there as well
(bias -16.0; the ridge -26.2). Sorted by what was known at the time, the ridge wins in all four bands,
bad air included.

**2. The ridge pulls every forecast back towards the usual level, and that is a bet.** In bad air the
reading is 106 on average and the forecast 91: the ridge expects bad air to ease. On average it does
(95.5), so over the 250 forecasts made in bad air the bet pays. The 253 hours that turned out bad are
the ones where it did not:

| A day earlier the air was | Hours | Reading then | Ridge forecast | Actual | Ridge MAE | Persistence MAE |
|---|---|---|---|---|---|---|
| already at 90 or more: a bad spell going on | 148 | 107.4 | 92.9 | 110.6 | 19.9 | **15.1** |
| still under 90: a bad spell arriving | 105 | 71.3 | 67.3 | 105.4 | 38.1 | **34.1** |

- A spell going on: the bet is lost and "same as now" is right. These hours make up about 63% of
  Step 8's gap in bad air.
- A spell arriving: neither sees it. All 105 forecasts of both were too low, by 34 to 38 on average.
  The ridge is 4 worse because it had also expected a small fall.
- The other side of the bet, worked out from the two tables above and not printed by the script: of
  the 250 forecasts made in bad air, 148 were followed by bad air and 102 were not. In those 102 hours
  the ridge's MAE is about 16.5 and persistence's about 31. So the bet is lost by about 5 six times in
  ten, and won by about 15 four times in ten.

**3. Winter is a second, separate thing.** In the winter window the ridge ran about 5 µg/m³ low at
every starting level: bias -5.4, -6.0, -5.0 and -4.5 in the four bands (843 hours). Worked out from
the tables, outside that window its bias is within about 1 µg/m³ of zero in the three lower bands
(the fourth has only 32 hours there). An error of the same size at every level is what a wrong idea of
the usual level looks like. The model of that window had been trained on late February to early
December 2025, so this is the only test window whose time of year was entirely new to the model.
That is the likely reason. It is not proven.

**What my guess got right, and what it missed.** Right: the ridge pulls high values back, and in a
spell that goes on "same as now" is closer. Missed: the pull-back is not a fault, it is why the ridge
wins on average. 105 of the 253 bad hours were not a long spell at all but one arriving. And "mostly
on the low side" proves little for hours picked by how they turned out: persistence is low there too.

**Decided.**

- The live model does not change.
- Not done, on purpose: switching to "same as now" whenever the air is bad. It sounds like the fix, and
  it would make the forecasts worse: in those 250 hours persistence scores 21.6 against the ridge's 18.5.
- The README section "Where it loses" now says why. Its bad-air line now says "the hours that turned
  out at 90 or more", which is what Step 8 measured.

**Still open.**

- What would help with a spell arriving is information from outside the station's own past: weather,
  the stations upwind, the dates of festivals. None of that is in this model.
- Winter. v2, the live model, has last winter in its training data. If the live forecasts of December
  and January still run low by about as much, "first winter" was not the reason. So far the live bias
  is -3.9 (13 to 24 Nov, 251 hours), with single days between -23.5 and +19.8: too few days to say.
- Not measured yet: how much of the 0.3 winter gap the offset of 5 explains, and how the 80% band does
  when the hours are sorted by what was known. The 46% in the README is sorted by what came.

**The same day, live.** Tue 24 Nov, the first 16 scored hours: actual 94.5 on average, forecast 71.3,
MAE 33.4 against 33.7 for persistence, 5 of 16 inside the band. A bad day arriving, and neither saw
it. Coverage of v2's full tier went from 0.743 to 0.725 (251 hours).

171 automated tests as of today (136 without a database, 35 against Postgres).

## 2026-11-25 — a wrong number in the README, and three checks on why the ridge loses

**What was done.** `error_direction.py` now prints seven tables instead of four, and one more column:
the share of actuals inside the 80% band. Yesterday's entry left two things "not measured yet" and
worked two numbers out by hand. The script now measures all of it (8 tests). Its output agrees with
the earlier steps where it must: 8.60 against 9.31 (Step 8), and the band's share in each of the six
test windows is Step 9's to three decimals (0.823, 0.775, 0.721, 0.847, 0.871, 0.847).

**1. A number in the README was wrong.** It said the 80% band "holds only 46%" of the actuals in the
253 bad-air hours. It holds 74% of them (0.743, which is 188 of 253).

- Where the 46% came from. `intervals.py` (7 Nov) scores the bad-air hours of each test window on
  their own, and its summary line takes the plain average of those shares: 0.463. A window with a few
  bad hours counts as much as the winter window, which has most of the bad air (218 of the 250
  forecasts made in bad air). The line prints that average next to the total of 253 hours, and I read
  it as "46% of 253".
- It made the band look worse than it is. No decision was based on it, and nothing live changes.
- The headline 0.814 is the same kind of average. There it hardly matters, because the six windows
  are of similar size: over all 5,532 hours the share is 0.812.
- Corrected in the README today. The entries of 21 and 24 Nov quote the 46% and stay as written.
- Still to do: `intervals.py` should print the share over all bad-air hours, so that the line cannot
  be misread again.

**2. The band is too wide in bad air. It fails when bad air arrives.** Sorted by the level when the
forecast was made, the share of actuals inside the band is 0.789 (under 30), 0.817, 0.879 and 0.940
(90 or more), against a target of 0.80. The band is a share of the forecast, so it grows with the
forecast, and the errors do not grow as fast: the ridge's MAE is 30% of its forecast under 30 and 20%
at 90 or more. Sorted by what came, the 253 bad hours are 148 where the air was already bad (0.926
inside) and 105 where it was not yet (0.486 inside). So the band does not fail "in bad air". It fails
when bad air arrives, like the forecast itself.

**3. The other side of the bet, now printed** (table 5). Of the 250 forecasts made in bad air:

| A day later the air | Hours | Ridge forecast | Actual | Ridge MAE | Persistence MAE |
|---|---|---|---|---|---|
| was still at 90 or more | 148 | 92.9 | 110.6 | 19.9 | **15.1** |
| was back under 90 | 102 | 88.7 | 73.7 | **16.4** | 31.1 |

Yesterday's arithmetic said about 16.5 and about 31.

**4. Winter: the offset accounts for the loss. Why it is there is not settled.** Bias is forecast
minus actual. The last two columns are the MAE with each window's own average error taken out:

| Test window | Ridge bias | Persistence bias | Ridge MAE | Persistence MAE | Ridge, offset out | Persistence, offset out |
|---|---|---|---|---|---|---|
| 1 (winter) | -5.2 | -0.8 | 16.3 | **16.0** | 15.9 | 16.0 |
| 2 | +2.6 | +1.2 | **9.8** | 10.7 | 9.6 | 10.7 |
| 3 | +0.5 | +0.7 | **8.6** | 9.8 | 8.5 | 9.8 |
| 4 | -1.6 | 0.0 | **4.7** | 5.2 | 4.6 | 5.2 |
| 5 | -0.3 | -0.3 | **4.5** | 5.3 | 4.5 | 5.3 |
| 6 | -4.4 | -2.8 | **9.7** | 10.7 | 9.5 | 10.6 |

- With its average error taken out, the ridge is level with persistence in winter (15.9 against
  16.0). The offset accounts for the whole loss. It does not give the ridge the lead it has in the
  other five windows.
- Taking an average error out uses the outcomes, so nobody could have made those forecasts. It is a
  measurement, not a fix.
- Yesterday I called "its first winter" the likely reason. This table does not support "likely".
  Window 6 is a time of year the model had seen, and it ran 4.4 low as well. Part of that is the level
  rising through the window, which makes "same as now" run low too (-2.8, against -0.8 in winter). So
  "first winter" is one possible reason, and the README now says it is not settled.

**Decided.**

- README: 46% becomes 74%. "Why it loses there" has the three cases in one table, with the band. The
  band section says the band is too wide in bad air. The winter lines say what is measured and what is
  not settled.
- The live model does not change.

**Still open.**

- `intervals.py`: the summary line for bad-air hours (above), and its picture (22 Nov).
- Winter: the live record of December and January. v2 has last winter in its training data.
- The band could be narrower in bad air. Not touched now: a change to the band goes through the same
  kind of test as on 19 Nov, with the rule written down before the numbers.

**The same days, live.** Yesterday's bad day ended at MAE 25.2 against 27.0 for persistence, with 11
of 23 actuals inside the band. Today the bad air was in the model's inputs: 16 hours so far, forecast
87.4 on average, actual 85.6, MAE 7.4 against 14.9, 15 of 16 inside. Coverage of v2's full tier: 0.741
(274 hours).

175 automated tests as of today (140 without a database, 35 against Postgres).

## 2026-11-25 — the band script: the summary line fixed at the source, the old picture removed

**The summary line.** For the bad-air hours, `intervals.py` printed the plain average of the folds'
shares next to the total number of hours: "0.463 ... 253". The entry above shows how that was misread.
The folds are far from equal (`results/intervals.csv`, the band that is used):

| Test window | Bad-air hours | Inside the band |
|---|---|---|
| 1 (winter) | 226 | 0.788 |
| 2 | 8 | 0.875 |
| 3 | 3 | 0.000 |
| 4 | 0 | |
| 5 | 0 | |
| 6 | 16 | 0.188 |
| All | 253 | 0.743 |

Three hours in window 3 weighed as much as 226 in winter. The summary row now holds the share over
all bad-air hours: 0.743 for the band that is used, and 0.557 and 0.553 for the two that were not
chosen (they read 0.367 and 0.395). The script now prints the hours of each fold next to its share.

- Nothing else in `results/intervals.csv` changed. Before the commit a check compared the new file
  with the one in git cell by cell, on the frozen data file.
- `coverage` and `width` in the summary row are still the mean of the six folds, as everywhere in
  this project. For coverage that is 0.814, and 0.812 over all hours.
- The log of the frozen run (`results/frozen_run_2026-11-11.txt`) still shows the old line. It is the
  record of what was printed on 21 Nov and stays as it is.

**The picture.** `figures/intervals.png` and the function that drew it are removed. The picture was
wrong in three ways (22 Nov), nothing showed it any more, and `readme_figures.py` draws the same band
correctly.

**Tests.** Three new ones in `tests/test_coverage.py`, written first. The first failed on the old
code: two folds with shares of 0.8 (10 hours) and 0.0 (2 hours) gave 0.4, and now give 8 of 12.
178 automated tests as of today (143 without a database, 35 against Postgres).

## 2026-11-28 — a live page, and the API lets a web page read it

**What was done.** The project now has a page a person can open:
https://vaibhavpanchal9.github.io/pune-aqi/. It is one file, `docs/index.html`, served by GitHub
Pages. The reader's browser asks the API its three questions (`/forecast`, `/stats`, `/health`) and
the page draws the answers: the next day hour by hour with its range, the live record next to the
test, where the model loses, and how it all runs. Every number on it comes from those answers.

**Why.** Until today the only ways to look at the service were `curl` and the API's own documentation
page. Someone who is not a programmer could not see what it does.

**1. The API now lets other sites read it (CORS).** A browser lets a page read an answer from another
address only if the answer says so. The page is on github.io and the API is on onrender.com, so
without this the browser blocks every answer. `app.py` now adds `Access-Control-Allow-Origin: *`.

- `*` means any site. That gives nothing away here: every answer was public already, and the API
  takes no cookies and no logins, so there is no private session that another site could misuse.
- Other sites may only read (GET). `Server-Timing` is exposed, so the page can show the server's time.
- The other choice was to name only the page's own address. Not taken: on a public, read-only API it
  protects nothing, and it would stop the page from working when it is opened as a file from a
  laptop. That is the fallback if GitHub Pages is down.
- Three new tests in `tests/test_api.py`. Two of them fail on yesterday's `app.py`, as they should.

**2. The page is static, and apart from the API.** The API sleeps when nobody uses it and can take up
to a minute to wake. If the API served the page itself, a visitor would look at an empty tab for
that minute. GitHub Pages answers at once, so the page can say "waking the service" while it waits.
It costs nothing and nothing has to be built.

**3. One file, no libraries.** HTML, CSS and JavaScript in one file of about 115 kB. About 64 kB of
that are two typefaces, Khand and Hind (SIL Open Font License; the licence text is inside the file).
The page loads nothing from anywhere else, and its own script draws the chart.

**4. A saved copy, never shown as live.** The file holds three real answers of the service (28 Nov,
12:56 IST). They are shown only when the reader asks for them, and always under a banner that gives
their date and says they are not live.

**5. The page shows the weak sides too.** The live record as it is: today 72 of 100 readings inside a
range built for 80, and a miss of 15.8 against 16.8 for "same as now". A section "Where it loses".
And the fact that it covers one station.

**The order.** On 26 Nov I planned the page for after the v1.0 tag. It goes in a day before the
checkpoint instead, so that the building is finished this week: my end-semester exam is on
15 December. The checkpoint stays on 29 Nov, as written on 20 Nov. Today's commit changes `app.py`,
`tests/test_api.py`, `README.md` and files in `docs/`. It does not touch the job that writes the
forecasts (`ingest.py`, `forecast.py`, `models/v2.json`), so it cannot change the record that is
judged tomorrow.

**Decided.**

- The page is part of the project: linked from the README and described in `docs/api.md`,
  `docs/deploy.md` and the runbook.
- One tag, v1.0, tomorrow after the checkpoint.

**Still open.**

- Other stations. The page shows Pashan because only Pashan has a model. Every other station needs
  its own model and the same test.
- The page has no automated test in the repo. Before it went in it was run in a browser in each state:
  live, waking, no answer, saved copy, no forecast on file, dark, phone width.
- GitHub Pages serves the whole `docs/` folder, so every document there has a web address now. They
  were public on GitHub already.

181 automated tests as of today (146 without a database, 35 against Postgres).

## 2026-11-28 (2) — the page did not work in Brave: a content blocker stopped /health

**What happened.** A few minutes after the page went live I opened it in my own browser, Brave. It
said "The service did not answer". At the same time `curl` showed the service answering, with the
new header that lets a page read it.

**The cause.** Brave has a content blocker built in, and it uses a public list called EasyPrivacy.
That list has the rule `||onrender.com/health`: stop every request to an address that starts with
`onrender.com/health`. The page asked three addresses at once (`/health`, `/stats`, `/forecast`) and
waited for all three. One never left the browser, so the page gave up, and its message blamed the
service.

**How it was found.** Brave's icon showed one blocked request. The lists that Brave and uBlock Origin
use (EasyList, EasyPrivacy, uBlock's own lists, Brave's own lists) were downloaded, and the three
addresses were run through them with a filter library. `/health` is stopped by that one rule; `/stats`
and `/forecast` pass. The same rule also stops `/healthz` and `/health-check`.

**Decided.**

1. **A second address, `/status`.** It gives the same answer as `/health`, and the page asks it
   instead. The name was run through the same lists first, and it passes. `/health` stays: `curl` and
   monitors have no content blocker, and `/health` is the name people expect.
2. **The page no longer needs all three answers.** The forecast is the one it cannot do without. If
   the status or the record does not arrive, the page draws the rest and says which address gave no
   answer, and that a content blocker can cause that. Before, one missing answer emptied the page.
3. Checked with the same lists: none of their "hide this element" rules hides a part of the page.

**What was missed.** Before the page went in, it was run in a browser in each state. That browser had
no content blocker. Many real browsers have one, and the first real one did.

**Still open.**

- Lists change. One day another list may stop another address. The page now survives that for the
  status and the record, not for the forecast.
- Other blockers' own lists (AdGuard, for example) were not checked.

182 automated tests as of today (147 without a database, 35 against Postgres).

## 2026-11-29 — Gate 2 and the live checkpoint: 0.727 inside the band, inside what the test showed

**Gate 2.** The condition, written on 18 Nov: the service live on a public address, returning
forecasts with bounds. It was met that day; today is the formal check. At 12:34 IST
`https://pune-aqi-api.onrender.com/forecast` answered for Pashan from model v2, and every forecast on
file had lower ≤ point ≤ upper. The printout is `results/live_2026-11-29.txt`. Met.

Only 8 forecasts were on file (Mon 30 Nov, 01:00 to 08:00), 7 of them from the short tier. The
station's readings stopped after 07:00 on Saturday 28 Nov. At 17:30 that day there was still nothing
newer, though the job ran every hour. By today 12:34 the newest reading was 08:00 this morning, and
12 of Saturday's 24 hours had a reading. A forecast for an hour is made from the readings a day before
it, so Sunday 13:00 to midnight has no forecast. Where enough recent readings were back, the short
tier, which needs only 3 hours of history, wrote the forecast. The tiers did what they were built for.

**The checkpoint.** The rule, written on 20 Nov before the number: "On 29 Nov the full tier will have
about 16 days of record. Under 0.70 then would be worse than 18 of 19 fortnights in the record:
unusual, and to be reported as such. At or above 0.70 is inside what the record shows." The number
judged is the coverage of v2's full tier.

The number: **0.727**, 253 of 348 scored hours inside the band, 57 below it and 38 above. At or above
0.70: inside what the test showed. Still short of the 80% target.

- 61 of the 95 misses fell on six days whose average was 14 to 24 µg/m³ away from the forecast
  (13, 14, 15, 18, 24 and 26 Nov). On the two days the air cleared (15 and 26 Nov) the forecast
  stayed high, and 27 actuals fell under the band.
- Accuracy over the same hours: MAE 15.77 against 16.91 for persistence, 6.7% lower. In the test, on
  the same tier with all hours pooled, it was 8.60 against 9.31, 7.6% lower. Both errors are almost
  twice the test's, and most of the gain over persistence held. Persistence's error is a day-to-day
  change, so these weeks change more from one day to the next than the test's average week. 12 Nov to
  10 Dec has never been a test window (20 Nov).
- Availability over the last 7 days: 163 of 168 hours. The 5 without a forecast were this morning,
  for the reason above.

**Decided.**

- Gate 2 is met. This commit is tagged v1.0: the pipeline, model v2 with its band, the API and the
  live page, as they run today. Its code is the code of `5354fad`, which passed CI on 28 Nov; this
  commit changes only the README, `docs/` and `results/`.
- The band does not change. 0.727 after 16 days is inside what the test showed, and a change to the
  band needs a rule written before the data that will judge it, as on 19 Nov.
- From 30 Nov to my last exam (15 Dec) nothing in the project changes. The service runs by itself,
  and the record keeps growing on the live page and at `/stats`.

**Still open.**

- The band is too wide in steady bad air and fails when bad air arrives (25 Nov).
- Winter: the live record of December and January will show whether the ridge still runs low in
  winter with last winter in its training data (24 and 25 Nov).
- A job killed from outside still leaves its run at `running` (23 Nov).
- The page has no automated test in the repo. Other stations need their own model and the same test.

182 automated tests as of today (147 without a database, 35 against Postgres).

## 2026-12-13 — the page's sources come into the repo; the work moves into Claude Code

**What changed.** Until today the live page was here only as the finished file, `docs/index.html`:
116 kB, with the fonts packed inside. The template it is made from, the fonts and the script that
packs them were kept outside the repository. They are now in `page/`, with `build_page.py` to build
the page and `tests/test_page.py` to hold the two together. The page itself did not change: the build
from `page/` gives the file that has been live since 28 November, byte for byte
(sha256 `6cca7202c992816d2a0d53b15b8afd968789689234733f51cc8a6bd404777e03`).

**Why now.** The next piece of work changes the page (more than one station to choose from), and a
page that exists only as one built file cannot be changed safely. The work also moves into Claude
Code, an AI coding tool that works inside the repository: it reads the files, proposes changes and
runs the tests. Until now, changes were prepared outside the repository and moved in by hand. A tool
that works from the repository can only know what is in it, so the sources and the rules had to be
here.

**The rules it works under.** `CLAUDE.md` holds them in words. The ones with no exceptions are also
set in `.claude/settings.json`, where they hold whatever the tool decides: its file tools are refused
`.env`, and refused edits to `models/v1.json`, `models/v2.json` and the frozen data file; a forced
push is refused; and it has to ask before a commit, a push, a tag, or a script that writes to the
database. Nothing is committed or pushed without my approval. These settings guard the usual ways,
not every way: a script can still open a file. The words in `CLAUDE.md` and my own reading of each
change cover the rest.

**Before the move.** The two tables that cannot be made again, `forecasts` and `ingestion_runs`, were
copied to CSV files outside the repository.

**What the new tests pin down.** The built page is exactly what its sources give. The saved copy
inside it is the three real answers kept in `page/saved_answers.json`. The page asks `/status`,
`/stats` and `/forecast`, and never `/health` (28 Nov). How the page behaves in a browser is still
looked at by hand, with `page/check.js`: that part of the open point of 29 November stays open.

**What does not change.** The v1.0 tag, the model files, the frozen data file, the hourly job, the API.

189 automated tests as of today (154 without a database, 35 against Postgres).

## 2026-12-13 (2) — growing Pune-AQI: weather and more stations, with the rules written before the tests

**The plan.** The work starts on 16 December and this project grows until 24 December. Two other
projects follow it, and all three end before 17 January 2027. Here the service learns two things it
did not have:

- **Weather.** Every forecast gets the weather forecast for its hour as it was predicted 24 hours
  earlier, from Open-Meteo's Previous Runs API (`*_previous_day1`: "the value predicted 24 hours
  before valid time"; archived from January 2024; free for non-commercial use, no key, under 10,000
  calls a day; CC BY 4.0). Wind speed and direction at 10 m, temperature, relative humidity,
  precipitation, cloud cover and surface pressure. Never the weather that actually happened: a
  forecast made a day ahead cannot know it, and a test that used it would promise more than the live
  service can give.
- **More stations.** The eight stations with less than 25% of their hours missing in the audit of
  28 October: Mhada Colony, Thergaon, Park Street Wakad, Revenue Colony-Shivajinagar, Transport
  Nagar-Nigdi, Katraj Dairy, Gavalinagar and Bhumkar Nagar. With Pashan, up to nine.

**What does not change.** The v1.0 tag. `models/v2.json` and every model file are never overwritten.
`data/features_12238693_frozen_2026-11-11.csv` (fingerprint `4511c99e…`) stays, so every number of
v1.0 can still be produced again. v2's live record keeps running.

**Rule W, weather, decided before the test.** Pashan, the same rows as the frozen file with the
weather joined by target hour, the same six windows, the same 24-hour gap, the same ridge
(standardised, alpha 1.0), the full tier. Weather goes in only if all three hold:

1. the mean of the folds' MAE is at most 8.733, 2% below v2's 8.911;
2. it is better than v2 in at least 4 of the 6 windows;
3. it is not worse in the winter window (v2: 16.27).

The band is fitted again by the same method. If its mean coverage leaves 0.77 to 0.85, that is
reported as a problem of its own; it does not decide rule W.

**Rule S, stations, decided before the test.** Each of the eight: rows up to 11 Nov 2026 23:30 UTC,
the same quality rules, the same windows, the same recipe (with weather only if rule W adopts it). A
station is served only if all three hold:

1. its test has at least 2,000 scored hours;
2. the mean of the folds' MAE is at least 3% below "same as now";
3. its band holds at least 0.75 of the readings on average, and at least 0.60 in its worst window.

Every station's numbers go into the README, served or not, with the reason.

**Rule L, live, decided before launch.** At launch, Pashan's hourly job writes forecasts from v2 and
from the new model, and the API serves the new one if rule W adopted weather. After at least 14 days,
on the hours both forecast: the new model keeps Pashan only if its live MAE is at or below v2's;
otherwise Pashan goes back to v2 and the README says so. For the new stations there is no earlier
model; their live numbers are reported, whatever they are.

**Cut, to end by 24 December.**

- One shared model for all stations: each station gets its own, as the code already allows. A shared
  model is left for later.
- The four stations with more than 25% of their hours missing (Bhosari, Dhankawadi, Hadapsar, the
  University).
- Boundary-layer height: not in the archive of past forecasts.

**Done when.** Live with every station that passes rule S, the page has a station chooser, the tests
are green, and the README says what weather bought, even if nothing. Two weeks after launch: the live
check of rule L, then the tag v2.0.

## 2026-12-16 — rule W: the details left open, fixed before the test; two changes to its recipe

Rule W (2026-12-13 (2)) said which weather and which thresholds. It did not say which weather model,
which minute of the hour, or how the live job gets the same numbers. This entry does. No weather has
been joined to PM2.5 yet and no test has been run. The facts below come from small requests to
Open-Meteo and OpenAQ made by hand today.

**What changes in rule W.** The recipe changes in two ways: one named weather model instead of
Open-Meteo's default, and 16 weather columns instead of 8. The three conditions and their numbers do not
change (mean MAE at most 8.733, better in at least 4 of 6 windows, not worse than 16.27 in winter), nor
do the rows, the windows, the gap, the ridge and alpha 1.0.

**What a timestamp means.** A reading stamped 02:30 UTC covers 02:30 to 03:30. How I know:

- OpenAQ gives every hour a start and an end, and `transform.py` stores the start (`datetimeFrom`).
  Today's 02:30 reading of Pashan came as 02:30 to 03:30.
- The station's raw values are quarter-hours. That hour is 61.7, the mean of the quarters starting 02:30,
  02:45, 03:00 and 03:15 (62.7, 62.2, 61.0, 61.0). Over the last 24 hours with all quarters on file, 23
  are the mean of the four quarters after the stamp, and none is the mean of the four before it. The
  24th, the newest, had been published from its first two quarters only.
- This rests on OpenAQ's own labels for the quarters. I have no second source for those.

**Which weather value belongs to a row.** The one in the middle of the hour: 03:00 for the reading
stamped 02:30. For a row stamped t, the target's weather is valid at t + 24 h 30 min and the row's own at
t + 30 min. Open-Meteo is asked in UTC. Asked in Indian time, it puts the 00:00 UTC value at 05:00
instead of 05:30. Rain is the sum of the hour before its stamp, so it covers half of ours.

**The 16 columns.** Eight for the target hour and the same eight for the row's own hour, so the model can
see how the weather is forecast to change in between: temperature, relative humidity, precipitation,
cloud cover, surface pressure, wind speed, and the wind split into an east-west and a north-south part
(359° and 1° are almost the same wind, but far apart as numbers). Both sets come from the same archive
field. With the 21 columns of v2 that makes 37. One recipe, run once.

**The weather model: GFS (`gfs_global`), not the default.** The default is not one model. For Pashan, in
three-day samples, it was equal in every value to ICON (Germany) in February and July 2025, and to
ECMWF's 9 km model in November 2025 and in all four samples since. The ECMWF 9 km archive is empty in the
two samples before that. So the default changed inside the training data.

| Model | Values in all 7 samples since Feb 2025 | Known change | One run today: start to published |
|---|---|---|---|
| ICON | yes | moved to a new grid on 30 Nov 2026, between our test data and the launch | 3.3 h |
| **GFS** | yes | none found on Open-Meteo's pages | 5.5 to 5.9 h |
| ECMWF 0.25° | yes | none found | 8.3 h |
| ECMWF 9 km | no | - | 6.5 h |

GFS is chosen because it covers the whole period with no change that I could find. ICON is published
sooner, but a model trained on its old grid would run on its new one, and nothing here would repair that.
A late run has a remedy, below. ECMWF 0.25° is published too late: at the usual moment of issue the run
the archive holds is never out yet. No model was compared on PM2.5. NOAA may have changed GFS inside the
period without Open-Meteo saying so.

**Why the test could promise too much.** For a given hour, `previous_day1` in the archive is the newest
run that started at least 24 hours earlier (checked against the separate runs for 14 December: all 24
hours for GFS). The live job can only read a run that is already published. Half of v2's live forecasts
were issued 2.5 hours after their origin stamp. With today's GFS timing, the run in the archive would be
out by then for about two hours in six. In the others the live job reads a run six hours older.

**What the live job reads.** For the target hour: the latest forecast, the normal field. For the row's own
hour, which is past by then: `previous_day1`, as in the archive. A correction to my first reason: I
thought that for a future hour `previous_day1` is an older forecast than the normal field. In today's
snapshot the two are equal 20 to 26 hours ahead. It is the archive's final value that can be newer than
both.

**The live check, started today.** `weather_live_check.py` saves, every hour for two days, what can be
read at that moment for the hours ahead: the normal field, `previous_day1` and `previous_day2`. The first
snapshot is from 16 Dec, 10:54 UTC. On 18 December the normal field is compared with the archive's final
`previous_day1` for the same hours. The hours 20 to 22 ahead decide, because the live job issues at most
about 22 hours before the weather hour; 23 to 26 are reported. For each of the eight columns: the mean
absolute difference, divided by that column's standard deviation in the archive over the training data.

**"Too much" means** any one of these:

1. the average of the eight numbers is above 0.10;
2. any single one is above 0.25;
3. by the evening of 19 December there are fewer than 36 snapshots, or an hour of the day is missing.

**If it is too much,** rule W is decided on `previous_day2`, in all 16 columns, with the same conditions.
The live job then reads `previous_day2` too. That run started at least 48 hours before the hour, so it is
always out in time. Rule W is run once, after this check, on the field the check chose. The other field is
not tried afterwards to rescue a result.

**What the check cannot show.** Two dry days in December say little about rain or the monsoon.

**If weather is missing** for any of the 10,225 rows, the work stops there and nothing is filled in.

## 2026-12-16 (2) — half of the hours the live job stores were saved too early (measured, nothing changed)

**What happens.** A station sends four quarter-hour values per hour. OpenAQ publishes the hour from the
quarters it has, and corrects it when the rest arrive. The hourly job saves the first value it sees, and
`ON CONFLICT DO NOTHING` keeps that value for ever. The job does ask for the last 72 hours every time, so
it sees the corrected value again and again, and throws it away. Found while checking what a timestamp
covers: an hour had come from two of its four quarters. That "inserts skip what exists" also freezes
unfinished hours was not thought of when the rule was made.

**How it was measured.** `early_hours.py` asked OpenAQ again for every hour of three stations since
February 2025 and compared. It only reads. A difference up to 0.05 µg/m³ counts as rounding. Everything
below is in `results/early_hours.txt` and `results/early_hours.csv`.

| Station | Hours saved within 72 h | Differ from OpenAQ now | Average difference | Largest | Over 5 µg/m³ |
|---|---|---|---|---|---|
| Pashan | 1,104 | 573 (52%) | 2.29 | 14.9 | 52 |
| Mhada Colony | 1,090 | 519 (48%) | 1.44 | 34.0 | 17 |
| Thergaon | 1,052 | 503 (48%) | 1.28 | 28.0 | 17 |

- **Since when.** The first such hour is 27 October 2026, the day after the job started. All 38,848
  backfilled hours of the three stations are equal to OpenAQ today.
- **Why.** It depends on how old the hour was when it was saved. For Pashan: saved in its third hour
  (2 to 3 h after the stamp) 89% differ, one hour later 28%, then 2%, and from 5 hours on none of 178.
- **It is not one-sided.** The average difference with its sign is +0.01 for Pashan: noise, not a shift.
- **December is worse at Pashan:** 3.73 on average, against 1.55 in November.

**The frozen file.** 99 of its 10,225 usable rows use at least one such hour: 51 as the target, 39 as the
current value, 82 in a lag, the rest only in a rolling mean. All 99 are in the test part of window 6 (of
its 730 rows). No training row of any window and no row of windows 1 to 5 is touched. `models/v2.json`
was fitted on the whole file, so these rows are in its fit.

**The live record.** 407 of the 650 scored v2 forecasts for Pashan were scored against such an hour.
Against OpenAQ's values of today the MAE would be 14.58 instead of 14.71, and the share inside the band
0.778 instead of 0.766. The published numbers are slightly worse than the corrected ones, not better.

**What it does not change.** Rule W runs on the frozen file exactly as written, so that 8.911 can be
reproduced, and these 99 rows are reported next to its result. Nothing was changed today: not the stored
readings, not `ingest.py`, not the frozen file, not `forecasts`.

**Not decided yet: the repair.** For every option, the newest hours a forecast is made from are still the
early ones, because the corrected value does not exist yet at that moment.

- **A. Keep both values.** A new column keeps the first value; the job updates `value` when OpenAQ
  corrects it. Actuals become right, and "same as now" can still be scored on the value that was really
  known. Needs a change to the schema, to `ingest.py` and to the scoring, and one repair back to 27 October.
- **B. Overwrite.** The job replaces the value, nothing else. The smallest change, but the first values
  are lost, and "same as now" would be scored with a reading nobody had at the time. That flatters it.
- **C. Wait.** The job saves an hour only when all four quarters are in. No change to the schema, but
  forecasts come one to two hours later, and an hour that never gets its fourth quarter needs its own rule.
- **D. Leave it** and say so in the README.

**A clarification of today's live check, before any comparison.** Its limit 3 asks for 36 snapshots and
every hour of the day. Counted are clock hours (UTC) in which a snapshot was asked for: two snapshots in
one clock hour count once, and each of the 24 hours of the day must be there at least once.

## 2026-12-18 — early hours: both values will be kept, but only after the live check

**The choice: option A of 2026-12-16 (2).** Every hour gets two values: the first one, which is what the
forecast saw, and the final one, which is the truth. Overwriting (B) would lose the first. Waiting for
all four quarters (C) would make every forecast later. Only saying so (D) would leave it wrong.

**When.** After the 14-day live check of rule L, and before the tag v2.0. Until then hours are saved the
way they are now, so all 14 live days run the same way. Waiting loses nothing: the first values are in our
table, and OpenAQ still gives the final ones. On 16 December it had every one of the 42,094 stored hours
of the three stations that were asked again.

**Rule S: final values for all eight stations.** Their hours up to 11 Nov 2026 23:30 UTC are asked again
from OpenAQ and saved in new files. The test reads those files, not our table, so all eight are on the
same footing. All eight need it: the hourly job has collected every one of them since October, so early
hours are to be expected at all eight, not only at the two that were measured (Mhada Colony and
Thergaon). Up to 11 November, each has between 125 and 146 hours that were saved less than 4 hours after
their stamp (a query of today). If OpenAQ cannot give these hours for a station, the work stops there and
that is written down before the run.

**What such a test cannot show.** It starts every forecast from a final value. The live job starts from
the first value, which is often not complete yet. So the test can be a little kinder than real life. This
was already so for v1.0, where almost all hours were backfilled. The live record shows the real case.

**Rule L: final values for both models.** On the day of the check, v2 and the new model are scored on the
same hours against the same final values, asked from OpenAQ that day, not against our table. The last
scored hour is at least 24 hours old by then: on 16 December, of the 178 Pashan hours that had been saved
5 hours after their stamp or later, none differed. Readings of 0 or less and of 985 or more are left out,
as in the live record. The page and `/stats` keep scoring against our table until the repair, so their
numbers will differ a little from the check.

**The README of 24 December** says what is still wrong, with the numbers of `results/early_hours.txt`.

**Copies.** `forecasts` is copied to a file outside the repository before the first database change for
the new stations, and again before the schema change of the repair.

**If time gets short,** the order is: first a plain drop-down as the station chooser, then fewer stations
live. The chooser, the tests and the README stay.

## 2026-12-18 (2) — the weather live check: how a late snapshot counts

Written before any comparison. The limits of 2026-12-16 do not change. The laptop slept in between, so
some snapshots were taken late in their hour, some hours have two, and some have none.

- A snapshot counts for the clock hour (UTC) in which it was asked for, however late: 16:48 counts for 16.
- Hours ahead are counted from the real time of asking, to the nearest whole hour. Asked at 16:02, the
  weather of 12:00 the next day is 20 hours ahead. Asked at 16:48 it is 19 and does not decide; 13:00 is
  then the first hour that does.
- If a clock hour has several snapshots, only the first is used, in the count and in the comparison.
- An hour without a snapshot is missing. Nothing is filled in later.

## 2026-12-18 (3) — the weather live check: when the set closes, and three details the code needed

Written before any comparison. The comparison is made once, by `weather_live_compare.py`, on Saturday 19
December, on the full set. Until then the script only counts the snapshots and checks that each file can be
read. The limits do not change. Writing the code showed three things that the rule had left open:

- **The set closes at 18:30 Indian time on 19 December** (13:00 UTC). Snapshots asked for later are not used.
- **"Final" means:** the newest run that started at least 24 hours before the weather hour had started at
  least 8 hours before the archive was asked. GFS was seen to be published 5.5 to 5.9 hours after its
  start. So the archive is asked at 19:30 Indian time or later, when every hour that decides is final.
  Of the hours that are only reported (23 to 26 ahead), a few of the last snapshots are not final by then.
  They are left out and counted. If an hour that decides were not final, the script stops.
- **The standard deviation** of each column is taken from `previous_day1`, over the hours that the frozen
  file's 10,225 usable rows are forecast for.

The result goes into `results/weather_live_check.txt`, whatever it is. The script never overwrites it.

## 2026-12-18 (4) — the eight stations' final values are saved; their last hour is 12 November

`station_hours.py` asked OpenAQ today for every hour of the eight stations and saved one file per station
in `data/stations/`. No database was read or written by it, and nothing has been scored.

**A correction to the first entry of today.** It said the hours "up to 11 Nov 2026 23:30 UTC" are asked
for. That is rule S's last row. What that row forecasts is 24 hours later, so the readings have to run to
12 November 23:30 UTC, as they do in Pashan's frozen file. With a day less, all six windows would move.

| Station | Hours | Missing | Made of fewer than 4 quarters | sha256 of `data/stations/openaq_<sensor>.csv` |
|---|---|---|---|---|
| Mhada Colony (12236443) | 13,234 | 12.8% | 2,738 | `3d058d2a3d0727e1ab48c413b06da98e1bc9d574ebe9bd674ae5dee751c11264` |
| Thergaon (12243017) | 12,945 | 14.6% | 2,824 | `56547df05cb318901bf0f6c84eae1241a806269abc783cfa996456d067efe9bc` |
| Park Street Wakad (12237996) | 12,610 | 16.9% | 4,208 | `ed068d2c62a2b99c2ad78d261c22c78b90b10f3c9a1179a41e0936d680bdcd5e` |
| Revenue Colony-Shivajinagar (12236463) | 12,560 | 17.2% | 4,695 | `0820bd74ed3fc0ca79c06e5c46e7c8fb309a9f2ae38068a7baf6aa0985427f6b` |
| Transport Nagar-Nigdi (12236457) | 12,500 | 17.6% | 3,231 | `5a960659ea287de54c1238b2fbb631a90579d19f3a0e884ab208c730d8c3f8e2` |
| Katraj Dairy (12248370) | 11,880 | 21.6% | 3,565 | `826cda27411bb37cad205835823ed3e36a5710513bddbb33f57a63100893b3ef` |
| Gavalinagar (12237987) | 11,654 | 23.2% | 3,701 | `21dbeabac72de8da48acd20fe8612e8ef3f48584fe69133e91f60899c16973c0` |
| Bhumkar Nagar (12238676) | 11,590 | 23.6% | 3,300 | `d9051ef173014468e53e3ad7ee48b841f55c8b7cbf32c966e2a8c073811347fb` |

- OpenAQ has exactly as many hours as our own table, for every station. Nothing is missing on its side.
- Mhada Colony and Thergaon had been asked for on 16 December too. Every hour and every value is the same
  today, so "final" holds for these two over those two days.
- "Final" does not mean complete: between 21% and 37% of the hours are made of fewer than four quarters,
  because the station never sent the rest. The quality rules do not look at this, for Pashan neither.
- One request for all 21 months timed out, so the script asks month by month.

## 2026-12-18 (5) — what is frozen in git and what is not: the weather yes, the PM2.5 files no

**The rule from now on.** Every file that a rule reads is frozen before the rule runs. Its full sha256 goes
into this log first, then commit and push, then the run. A script stops if a fingerprint differs.

**In git from today:** `data/weather_gfs_pashan.csv`, the weather table of rule W, 15,048 hours, sha256
`8753502dbca4faeb26e5698dbe7983c2f0c69dca9ce2c5b5a16383c8836e0815`. Open-Meteo gives its data under CC BY 4.0.
The credit, the link and what was changed are in `data/README.md`.

**Not in git: the PM2.5 files.** The plan was to add them too. Before that, OpenAQ's API was asked which
licence it names for each of our 13 stations. It names none: the field is empty for all of them.

- The provider is CPCB for all 13. The owner is the Indian Institute of Tropical Meteorology (IITM) for
  seven and the Maharashtra Pollution Control Board (MPCB) for five. For Dhankawadi the API says "OpenAQ
  admin".
- OpenAQ's terms say that users must check the provider's own terms. The terms pages of CPCB and of
  data.gov.in could not be opened by a script today, so they have not been read.
- The README and the live page said "OpenAQ (CC BY 4.0)" for the readings. Nothing that was found supports
  that. The line is corrected today, in a commit of its own.

**What this means, plainly.** The frozen feature file of v1.0 was never in git. The entry of 21 November says
so, but it was easy to miss. That file and the eight station files of rule S exist only on my Mac. Their
sha256 is public, the files are not, so nobody can make the numbers of v1.0 again from this repository alone.
The same will be true for the PM2.5 side of v2.0. The station files can be asked for again from OpenAQ. The
v1.0 file cannot be rebuilt exactly, because 99 of its rows use early-saved hours.

**Later,** after the launch: ask OpenAQ what a missing licence means. If the files may be published, they are
added then, unchanged.

## 2026-12-18 (6) — the PM2.5 files have a second home

I uploaded a private copy of the v1.0 feature file and the eight station files, with their list of sha256, so they no longer exist only on my Mac.

## 2026-12-18 (7) — rule W's script, before it has seen any weather

`rule_w.py` is written. With v2's 21 columns it gives v1.0's numbers again from the frozen file: mean MAE
8.911, in each window the same rows, the same MAE and the same band coverage as recorded, to six decimals.
The 16 weather columns have been tested with made-up numbers only. Nothing has been worked out from the real
weather table and PM2.5 together.

**The run** happens once, after the live check. The script takes the weather field from the result file of the
live check, so nobody chooses it by hand. It first makes v2 again and stops if v2 does not come out as
recorded. It stops too if a file differs from its fingerprint, or if a result is there already.

**Two details of the rule, fixed here.** "Better in a window" means a lower MAE, without rounding; equal is not
better. "Not worse in winter" is measured against v2's own MAE in window 1, 16.2689, and not against the
rounded 16.27. The limit for the mean stays 8.733 as written.

**Reported next to the result, deciding nothing:** the band with its coverage in every window, and the last
window once more for the 99 rows that use an early-saved hour and for the other rows. The list of these rows
holds hours only, no measured value. It is made and frozen like every other file before the run.

**The fingerprint check** is `frozen.py`. `data/SHA256SUMS` lists every frozen file. A script that decides a
rule stops unless the file is in that list, has that sha256, and the sha256 is written in this log. The
snapshots of the live check get a list of their own on Saturday, and the sha256 of that list goes into this
log before the comparison.

## 2026-12-18 (8) — the list of the 99 early rows is frozen

`python rule_w.py --early-rows` wrote `results/rule_w_early_rows.csv`. 99 usable rows of the frozen file use an
hour that was saved before it was complete: 51 in the target, 39 in the current value, 82 in a lag, 99 in any
column. These are the numbers of `results/early_hours.txt`. All 99 are in the test weeks of window 6, from
29 October to 11 November (UTC). The file holds the hour of each row and four columns of True or False, no
measured value, so it is in git.

It was made from two files that stay out of git: the frozen feature file (its sha256 is in this log since
v1.0) and OpenAQ's values for Pashan as saved on 16 December, `data/early_hours/openaq_12238693.csv`, sha256
`dd0e5657cb57aa820df35f1facfd2a00f4eaa6a5b96bf97d142225e2de4efe7a`. An hour counts as early-saved when the
frozen file's value and OpenAQ's value differ by more than 0.05 µg/m³, the limit of `early_hours.py`.

The list: sha256 `fc91df703c1cd98f7c1c531f507db0671231306d993d526cbdca33bb06e5465b`, also in
`data/SHA256SUMS`. Rule W's run stops if the list differs from it.

## 2026-12-18 (9) — weather for the stations: each at its own place, with the field of Saturday's check

Written before the live check has a result and before any station's weather is downloaded.

**If rule W adopts weather, each station gets the weather of its own place.** Open-Meteo is asked at the
station's coordinates as OpenAQ's API gives them, with the same model (GFS) and the same 16 columns as
Pashan. The live service will ask for exactly that, so the test does the same. Pashan's weather is not lent
to the other stations, even where they are close.

**The field picked on Saturday holds for all stations.** The live check is made at Pashan only. Its result,
`previous_day1` or `previous_day2`, is the field for every station. No station's field is chosen by its own
results, and the other field is not tried afterwards.

**If rule W does not adopt weather,** rule S is tested without weather, and the station weather is not used.

**The places,** from OpenAQ's API on 18 December 2026. For Pashan the API gives 18.536457, 73.805454, the
place its weather table was asked at.

| Station | Sensor | OpenAQ location | Latitude | Longitude |
|---|---|---|---|---|
| Mhada Colony | 12236443 | 11609 | 18.57304 | 73.927715 |
| Thergaon | 12243017 | 3409437 | 18.616318 | 73.765797 |
| Park Street Wakad | 12237996 | 3409436 | 18.59051 | 73.77946 |
| Revenue Colony-Shivajinagar | 12236463 | 11613 | 18.530085 | 73.849598 |
| Transport Nagar-Nigdi | 12236457 | 11610 | 18.664282 | 73.763966 |
| Katraj Dairy | 12248370 | 3409438 | 18.45445 | 73.854155 |
| Gavalinagar | 12237987 | 3409435 | 18.63673 | 73.82487 |
| Bhumkar Nagar | 12238676 | 3409523 | 18.60577 | 73.749976 |

Both fields are downloaded now for the eight places, month by month from 25 February 2025 to 13 November
2026, as for Pashan. Each table is frozen like Pashan's before rule S runs: in git, with its sha256 in this
log and in `data/SHA256SUMS`. Pashan's table does not change.

## 2026-12-18 (10) — rule S's feature files: the check on Pashan passed, the eight files are frozen

`station_features.py` builds a feature file from a file of OpenAQ's values. After the file is read, everything
is `dataset.from_readings()`, the code that made the frozen file: the value policy, the grid, the gap policy,
v2's 21 columns and the target. `dataset.build()` now uses the same function, so there is one code path and only
the source of the readings differs. Nothing was fitted or scored.

**The check on Pashan came first.** Built from OpenAQ's values of 16 December and cut to the frozen file's
15,173 hours, 14,777 rows are the frozen file's rows again, the same to the last character. The other 396 all
use an hour that was saved early; 99 of them are usable rows, and they are the frozen list of 2026-12-18 (8). No
other row differs. Had one differed, the script would have stopped before building any station.

**The eight files** were built from the station files of 2026-12-18 (4) by the same code. Their readings end at
12 Nov 23:30 UTC, the last hour of Pashan's file. For every station the six windows end at Pashan's last usable
row, 11 Nov 23:30 UTC, so they are Pashan's weeks. All eight have at least 2,000 scored hours, condition 1 of
rule S; Gavalinagar (2,136) and Katraj Dairy (2,198) only just. Every count is in `results/station_features.txt`.
The files hold measured values, so they stay out of git, and a copy goes into my private folder.

| Station | Usable rows | Scored hours | sha256 of `data/stations/features_<sensor>_frozen_2026-12-18.csv` |
|---|---|---|---|
| Mhada Colony (12236443) | 8,388 | 4,520 | `209fac759eec06ff2816797ca90490d611c64ff643521349ee90cb70a2ce2420` |
| Thergaon (12243017) | 8,269 | 4,193 | `0af3561a00de63adbedd824111e4b6d32982544897ae2d2185679a07b5bedb2f` |
| Park Street Wakad (12237996) | 6,475 | 2,438 | `af466706f0b32ff8202d3cc51f887108d37e2d13ff138491ac30f9341c86cb39` |
| Revenue Colony-Shivajinagar (12236463) | 7,662 | 4,566 | `0a6bd432bbc3a6adb94249cc8db500e27f9df1bc954e93e698cb751e71b9d28b` |
| Transport Nagar-Nigdi (12236457) | 5,462 | 2,863 | `b1508ccd844537128f30d0a42805e347e63aadfd6e476433316998c86f41eecf` |
| Katraj Dairy (12248370) | 4,500 | 2,198 | `7d2b7b5c4f58ae5b9daefed368f492536660d917d35e43cec6f0f4b7cb279bc8` |
| Gavalinagar (12237987) | 6,196 | 2,136 | `ab20e9eb7c2865ee518fd4c6b66d91288f961e1dca656e94117c83a93003bd18` |
| Bhumkar Nagar (12238676) | 7,837 | 3,123 | `dfee73b5bc535c69e1f0946878718db0292e104ff3fad5a05637813b6c257d00` |

**Some windows are thin.** Gavalinagar has 135, 175 and 221 scored hours in windows 1 to 3, and Bhumkar Nagar
151 in window 5. Rule S takes the mean of the six windows' MAE, each window with the same weight, so a thin
window counts as much as a full one. The rule stays as it is; this is written down so that it is known before
the test.

**Frozen as well, so that `data/README.md` lists every measurement file:** the other two OpenAQ files of
16 December, from which `results/early_hours.txt` was made. Mhada Colony, `data/early_hours/openaq_12236443.csv`,
sha256 `a84d97dcb5f64b5b46636bd5c781ea698c82894b126a9885bbcbb1010c7d89a5`; Thergaon,
`data/early_hours/openaq_12243017.csv`, sha256 `a80856e893a84f9c4d9ef7117aba1bc58969779c1bb6e89adee482dca70ba46b`.
Pashan's file of that day is read by the check and is frozen too; its sha256 is in entry (8).

## 2026-12-18 (11) — the stations' weather is downloaded and frozen; nine places, six grid points

`station_weather.py` asked Open-Meteo for both fields at the eight places of entry (9), with `weather.py`'s own
functions: the same model, variables and months as for Pashan. Every table has 15,048 hours, 25 Feb 2025 00:00
to 13 Nov 2026 23:00 UTC, and every usable row of every station has complete weather in both fields. Nothing has
been joined to PM2.5 and nothing has been scored. Pashan's table did not change: built again from its 22 months
with the new code, it has the same sha256, `8753502d…`.

**Nine places, six grid points.** Open-Meteo answers from the GFS grid point next to the place; here the points
are 12 to 13 km apart. Pashan, Park Street Wakad and Revenue Colony-Shivajinagar share one, and Thergaon and
Bhumkar Nagar share another. Where two places share a grid point, 10 of the 14 columns are the same. Only the
temperature (0.1 to 0.2 °C apart on average) and the surface pressure (0.8 to 3.1 hPa) differ, because
Open-Meteo corrects them for the height of each place (measured today). So for these stations "the weather of
its own place" is mostly the same weather. That does not change the choice of entry (9): the live service would
get exactly these answers.

| Station | Grid point | Height used | sha256 of `data/weather_gfs_<sensor>.csv` |
|---|---|---|---|
| Mhada Colony (12236443) | 18.568176, 73.94531 | 581 m | `192c16e480b266d365b69fb54c62ca8e993f54b22ca6229a159c63e289074f6e` |
| Thergaon (12243017) | 18.568176, 73.71094 | 577 m | `d8a426e78398b425ae7b1b6423d20d03f0a250dafd4dc1e4cb75a6ff754b463c` |
| Park Street Wakad (12237996) | 18.568176, 73.828125 | 565 m | `3835f445c7df08bed9dce894ed3bfaa340058e673d5facd10578b1df86f94bcc` |
| Revenue Colony-Shivajinagar (12236463) | 18.568176, 73.828125 | 560 m | `30eb86dd3c1deac9b1379db20be1c964167e3d1c89f5d8c628ef809d7bcd5997` |
| Transport Nagar-Nigdi (12236457) | 18.685326, 73.71094 | 623 m | `3001e75ca5c585bda25aa708d5128f986c030c14379519214c1ccce7204acd58` |
| Katraj Dairy (12248370) | 18.451027, 73.828125 | 673 m | `2e5a6c11463191c6c9cf6cab26b1142599a756c737c4c0fe6a30682847637a99` |
| Gavalinagar (12237987) | 18.685326, 73.828125 | 585 m | `d2962b84d4bb738ff52560dc1c10c0786a83114f3c1efbaabd6edcc198a8ea6f` |
| Bhumkar Nagar (12238676) | 18.568176, 73.71094 | 584 m | `a56fbd6124c9b92319412365820360172ea44e4f834d1decdb8c821d3ee28c25` |

The tables are in git, like Pashan's (Open-Meteo, CC BY 4.0), with their sha256 in `data/SHA256SUMS` and in
`data/README.md`. The 176 monthly answers stay out of git; a copy is in my private folder.

## 2026-12-18 (12) — the second private copy is uploaded

I uploaded the second private copy: the three OpenAQ files of 16 December, the eight feature files of rule S, and
the monthly weather answers of Pashan and of the eight stations, with their list of sha256, so they no longer exist
only on my Mac.

## 2026-12-18 (13) — rule S: the details left open, fixed before the test

Rule S (2026-12-13 (2)) says which stations, which rows and the three conditions. This entry fixes what it
leaves open, as 2026-12-16 did for rule W. Nothing has been fitted or scored on a station. What is known about
the stations so far is counts (entry (10)) and the weather's completeness (entry (11)).

**Weather or not, and which field, come from rule W's result.** `rule_s.py --run` reads `results/rule_w.txt`:
the line "RULE W: the weather GOES IN" or "RULE W: the weather DOES NOT GO IN", and the line that names the field,
`previous_day1` or `previous_day2`. Nobody chooses by hand. If the file is not there, or the script cannot read
it, rule S stops. That file is frozen before rule S runs, like every other file it reads: its sha256 goes into
`data/SHA256SUMS` and into this log.

**The recipe for each station is rule W's.** v2's 21 columns from the station's frozen feature file. If weather
goes in: the same 16 weather columns as rule W, from the station's own table (entries (9) and (11)), in the field
rule W used. For a row stamped t, the target's weather is the one valid at t + 24 h 30 min, the row's own at
t + 30 min. If one scored row has no weather, it stops; on 18 December there was none. Ridge, standardised,
alpha 1.0, one model per station. In each window the model learns from all the station's usable rows up to
24 hours before the window starts, as in v1.0. The windows are Pashan's (entry (10)).

**Condition 1, at least 2,000 scored hours.** A scored hour is a row inside the six windows that has every column
and the target. The six windows are counted together, and exactly 2,000 is enough. This is known before the
test: the eight have between 2,136 and 4,566 (entry (10)), and the weather removes no row.

**Condition 2, at least 3% below "same as now".** The mean of the six windows' MAE of the model must be at most
0.97 times the same mean for "same as now", both measured on the same rows. "Same as now" forecasts the value of
the row's own hour, as in v1.0 (9.61 for Pashan). Nothing is rounded, and every window has the same weight,
however thin it is (entry (10)).

**Condition 3, the band.** The 80% band of v1.0 (`residual_ratio` in `intervals.py`), fitted again for each
station and window. The model's errors on the last 8 weeks of the window's training rows, divided by its forecast,
give a 10% and a 90% point; these are put around the forecast of the model trained on all the training rows.
With weather, the band uses the same 37 columns. The coverage of a window is the share of its scored readings
inside the band, the edges counted as inside. The mean of the six coverages must be at least 0.75 and the lowest
at least 0.60, nothing rounded. Every window has rows to fit the band on: the fewest are 130 (Bhumkar Nagar,
window 6). The width is reported and decides nothing.

**Served means all three.** A station that fails one condition is not served. Its numbers still go into the
results and the README, with every condition it failed. For every station and window the result holds the rows,
the MAE of the model and of "same as now", the band's coverage and width, and the bias. No measured value.

**Before any station: v1.0 again.** The same code first scores Pashan's frozen file with v2's columns. It must give
v1.0's numbers in every window, to the sixth decimal: the ridge (mean MAE 8.911), "same as now" (9.61) and the
band (mean coverage 0.814), with the same rows and widths. If not, it stops before any station. `python rule_s.py`
does only this.

**Once.** `python rule_s.py --run` runs once, after rule W's result is frozen, for all eight stations together. It
writes `results/rule_s.txt` and `results/rule_s_folds.csv`, and refuses if either is there. The other recipe,
with or without weather, is never tried afterwards. It stops unless every file it reads is frozen: Pashan's frozen
file, the eight feature files, rule W's result, and the eight weather tables if they are used.

**The station weather is used as it came,** like Pashan's. `results/station_weather_quality.txt` reports what
looks odd in it and decides nothing.

**Not part of rule S:** Pashan, whose model rules W and L decide, and how a served station's live model is
trained, which belongs to the launch.

## 2026-12-18 (14) — rule W stops unless the live check's result is frozen

Rule W takes its weather field from `results/weather_live_check.txt`. By the rule of entry (5), every file a
rule reads is frozen before the rule runs, but `rule_w.py` did not check this one: it checked the frozen file,
the weather table and the list of early rows. Now it checks the live check's result too, and rule W's result
names its sha256 with the others. So on Saturday that result is frozen (sha256 in this log and in
`data/SHA256SUMS`, commit, push) before rule W runs. Rule S checks rule W's result the same way (entry (13)).

## 2026-12-18 (15) — the launch plan: how several stations and two Pashan models go live

Planned and agreed on 18 December. Saturday's results decide what goes live; this says how, for either result
of rule W and for any number of stations that pass rule S. None of it is live yet.

**No change to the tables.** `forecasts` is keyed on (sensor_id, target_time, model_version), so a new station
or a second Pashan model only adds rows. The insert stays as it is: the first forecast for an hour stands.
Before the first new row, the `forecasts` table is copied to a file outside the repository. Before and after
every deploy, the rows issued before it must give the same count and the same sum of forecasts.

**The model files.** One per served model, `models/v3_<sensor>.json`, version "v3", in v2's format. With
weather, Pashan gets v3 next to v2, and each served station gets v3 with its own weather. Without weather,
Pashan keeps v2 alone, and each served station gets v2's recipe as its v3. They learn from the frozen files,
rows up to 11 Nov 23:30 UTC: that is what rules W and S tested, v2 did the same, rule L then compares two models
that saw the same rows, and our table's rows after 11 November hold early-saved values. Learning up to the
launch would add six weeks of winter, but no test has seen such a model. `models/live.json` says which model
serves each station.

**The hourly job.** It runs every model in `models/live.json`, and Pashan's v2 while rule L runs, each station
on its own so that one failure does not stop the others. The weather comes from Open-Meteo's GFS at the
station's OpenAQ place, with the request that built the archive. Both the target hour and the row's own hour
are read from the field rule W used, `previous_day1` or `previous_day2`, never from the latest forecast; this
replaces what 2026-12-16 said for the target hour. In a late run, after an outage or when a reading arrives
hours late, the latest forecast can come from a weather run that started less than 24 hours before the target
hour. The model never saw weather that fresh, and only v3 would gain from it, so rule L would favour v3. At the
normal hour the two are the same (16 December); after Saturday's comparison this is confirmed on the
snapshots, 20 to 22 hours ahead. If
Open-Meteo has not answered after two more tries, that station issues nothing in that run. Nothing is filled
in, and no forecast without weather is written under v3's name. The next run tries again, so only an outage of
about 20 hours loses forecasts; the healthcheck counts them.

**The API and the page.** Only additions: `?sensor_id=` for every served station and a new `/stations`; asked
without `sensor_id`, every route answers for Pashan as today. Pashan is served with v3 if weather is in. The page
gets a plain drop-down whose list is written in when the page is built.

**Rule L,** only if weather is in: both Pashan models write from the first hour v3 runs. Its open details go
into this log before the launch.

**The order of deploys,** each asked for first and each undone by a revert: the model files and the list, with
nothing served changing; the job writing the new rows; the API; the page; the README. Rows already written stay
when a deploy is undone; they are only not served. Before any push that changes the hourly job, its dry run
must give exactly the v2 forecasts it gives today; after the push, the next hourly run must be green and write
its v2 forecast as before. Until the launch, `models/live.json` lists only v2.

## 2026-12-18 (16) — rule L: the details left open, fixed before any result

Written before Saturday's result, so no result can shape it: nobody knows yet whether there will be a v3 for
Pashan, and no forecast of it exists. Rule L (2026-12-13 (2)) says what decides, and the first entry of
18 December says against what. This entry fixes the rest, as 2026-12-16 did for rule W and entry (13) for rule S.

**Only if weather is in.** Without weather Pashan keeps v2 alone and there is nothing to compare: rule L then
only reports the new stations' live numbers, whatever they are.

**The hours compared.** Pashan's target hours in the 14 days below for which both v2 and v3 wrote a forecast,
and for which OpenAQ gives a final value above 0 and below 985, as in the live record. Both forecasts of an hour
come from the same origin hour, 24 hours before it. Each model counts with the forecast it wrote, as written:
nothing is rewritten or filled in.

**The truth.** OpenAQ's final values, asked once on the day of the check for every hour of the 14 days, not our
table (first entry of 18 December). Before any error is worked out they are saved to a file and frozen: sha256
in this log and in `data/SHA256SUMS`, commit, push. That file stays out of git like the other PM2.5 files. Both
models' forecasts for those days are exported from our table to a file and frozen the same way; it holds only
our own forecasts, so it goes into git.

**The 14 days.** The target hours from 00:00 IST on the day after the launch (planned 25 December) to 23:00 IST
on the fourteenth day (planned 7 January): 336 hours. If the launch moves, they move with it. The check runs
once, on the first day on which every one of these hours is at least 24 hours old (planned 9 January).

**The fewest hours.** At least 168 compared hours, half of the 336. They are counted after the final values are
frozen and before any error is worked out. With fewer, the period grows by whole days, at most by seven, until
there are 168, and the check waits until the added days are 24 hours old. With still fewer, v3 has not shown
that it is at least as good, and Pashan goes back to v2.

**The rule.** v3 keeps Pashan if its MAE over the compared hours is at most v2's, nothing rounded. A tie keeps
v3, because the rule says "at or below". The MAE is the plain mean of the absolute errors, every hour with the
same weight.

**Tiers.** Every compared hour counts with the tier its model used, for each model on its own. The hours and the
MAE of each tier are reported; they decide nothing.

**Reported, deciding nothing.** For each model: the bias, the 80% band's coverage and width, and the MAE of "same
as now" on the same hours. Also: how many hours only one of the two forecast, how many compared hours had their
two forecasts written more than an hour apart (for example when v3 caught up after an outage), and the MAE of
both models on the other hours alone.

**If v3 loses,** or the hours are too few: from the next deploy after the check, `models/live.json` serves Pashan
with v2 again, and v3 stops writing for Pashan. Its rows stay in the table, never changed, and the README says so
with the numbers. If v3 keeps Pashan, v2 stops writing; its rows stay too. The new stations keep their models:
rule L judges Pashan only.

**Once.** `rule_l.py`, written and tested on made-up numbers before the check, runs once and writes
`results/rule_l.txt`. It stops if a file it reads is not frozen, or if its result is there already. The
early-saved hours do not touch it, because it scores against OpenAQ's final values; their repair comes after it,
before the tag v2.0.

## 2026-12-19 (1) — the live check's snapshots are closed and frozen

The set closed at 18:30 IST (13:00 UTC). The loop was stopped after 22:32 IST; its last answer is from 17:02 UTC.
The five answers asked after 13:00 UTC (`2026-12-19T130209Z` to `2026-12-19T170202Z`) were moved, not deleted,
to `data/weather_live_check_after_close/`, which stays out of git: no rule reads them, and the comparison would
skip them anyway. Then `python weather_live_compare.py` counted the set once more:

- 63 files, all can be read and are complete, 1 place;
- 59 clock hours with a snapshot (36 needed); no hour of the day missing (UTC);
- first and last asked: 16 Dec 10:54 and 19 Dec 12:02 UTC.

`python frozen.py --add-folder data/weather_live_check` wrote the folder's list, one sha256 per snapshot. The
list's own sha256, also in `data/SHA256SUMS` and in `data/README.md`:

`700d47095b68d2fb9e893dbf3a0cd5aeabba90bb6ea873940d57948970612c1d  data/weather_live_check/SHA256SUMS`

The snapshots are Open-Meteo data (CC BY 4.0) and go into git with their list. No snapshot has been compared yet.

Before this, the check asked for on 18 Dec (the guard on the hourly job): all 37 hourly runs since the push of 06d42a8 were green, and the
job wrote exactly one v2 forecast for each of the 30 target hours from 19 Dec 08:30 to 20 Dec 13:30 UTC. Some
runs wrote none and the next wrote two or three: the station's late readings, as on the days before the push
(5 such hours a day from 15 to 17 Dec).

## 2026-12-19 (2) — the archive's values for the live check are saved and frozen

After CI on e2f28e8 was green, `python weather_live_compare.py --archive` asked Open-Meteo once, at 17:57 UTC
(23:27 IST), which is after 14:00 UTC, the earliest moment the rule allows. The answer is saved as it came in
`data/weather_live_check_archive.json`: 96 hours, 17 Dec 00:00 to 20 Dec 23:00 UTC, both fields
(`previous_day1` and `previous_day2`), seven variables each, no value missing, Pashan's grid point
(18.568176, 73.828125). Only its shape was looked at. Nothing has been compared with the snapshots.

`7a91bad5f12b11c0c33a0fa3430bde0a5cf6462c986a480013a6c3e01dcbe000  data/weather_live_check_archive.json`

The same sha256 is in `data/SHA256SUMS` and in `data/README.md`. The file is Open-Meteo data (CC BY 4.0) and
goes into git.

## 2026-12-19 (3) — the live check's result: not too much, rule W uses previous_day1; one confirmation of the launch plan does not hold

**Before the comparison, from the times of asking only.** The archive was asked at 17:57 UTC, so a value is
final if its run started by 09:57 UTC on 19 Dec (entry 2026-12-18 (3)). All 177 hours that decide (59 snapshots,
20 to 22 hours ahead) need a run that started on 19 Dec at 06:00 UTC or earlier. Of the 236 hours that are only
reported, 6 need the run of 19 Dec 12:00 UTC; the script leaves those out and counts them.

**The comparison.** After CI on 9aacaeb was green, `python weather_live_compare.py --compare` ran once and wrote
`results/weather_live_check.txt`: 59 snapshots, no hour of the day missing, 177 hours that decide, 230 reported,
6 left out. Each number is the mean absolute difference between the latest forecast in the snapshot and the
archive's final `previous_day1`, divided by the column's standard deviation in training.

| Column | 20 to 22 h ahead (decides) | 23 to 26 h ahead (reported) |
|---|---|---|
| temperature_2m | 0.033 | 0.057 |
| relative_humidity_2m | 0.017 | 0.033 |
| precipitation | 0.000 | 0.000 |
| cloud_cover | 0.152 | 0.299 |
| surface_pressure | 0.030 | 0.047 |
| wind_speed_10m | 0.051 | 0.106 |
| wind_east | 0.034 | 0.061 |
| wind_north | 0.095 | 0.206 |
| average of the eight | 0.051 | 0.101 |

The limits are an average above 0.10 or any one above 0.25, on the hours that decide. The average is 0.051 and
the largest is cloud cover, 0.152: **not too much, rule W uses `previous_day1`.** The reported hours decide
nothing; there cloud cover is 0.299 and the average 0.101.

`7a669fa2de19c22d33d41862bdb6cf53692166992d84a0b0579ffa409b583a40  results/weather_live_check.txt`

The same sha256 is in `data/SHA256SUMS` and in `data/README.md`.

**The confirmation that entry 2026-12-18 (15) asked for does not hold everywhere.** The hourly job will read
`previous_day1`, and the comparison tested the latest forecast, so (15) wanted the two to be the same in the
snapshots, 20 to 22 hours ahead. In 54 of the 59 snapshots they are, value for value. In 5 they are not: 15 of
the 177 hours, 39 of 1,239 values. Those five were asked at 06:02, 12:02, 12:03, 12:13 and 17:41 UTC, the
times of day at which a new GFS run comes out. In none of these 15 hours was the snapshot's `previous_day1` the
archive's final value; the latest forecast was in 7 of them. These counts come from reading the frozen
snapshots once in Python; no script in the repository writes them yet.

Because of this, rule W was not run today. What happens next is decided in a new entry.

## 2026-12-21 (1) — the live job keeps reading previous_day1; the confirmation of 18 Dec (15) is replaced by a measurement

Written before anything is run today.

**What was found on 19 December** (entry 2026-12-19 (3)). The launch plan, 2026-12-18 (15), has the hourly job
read `previous_day1` and never the latest forecast. The live check compared the latest forecast with the
archive. So (15) wanted the two to be equal in the snapshots, 20 to 22 hours ahead. They are equal in 54 of the
59 snapshots and not in 5.

**The live job keeps reading `previous_day1`,** for the target hour and for the row's own hour, as (15) says.
Nothing in the plan changes.

**Why this is no look-ahead.** For a given hour, `previous_day1` is the newest run that started at least 24
hours earlier (2026-12-16). Read live, it is that run or an older one. It cannot be a run that started less
than 24 hours before the hour, so the job never reads weather fresher than the model was fitted on. The five
snapshots were asked at 06:02, 12:02, 12:03, 12:13 and 17:41 UTC, the times of day at which a new GFS run comes
out. In none of their 15 deciding hours was `previous_day1` the archive's final value; the latest forecast was
in 7. I read this as: when a new run comes out, the latest forecast has it a short time before `previous_day1`
does, so for that time `previous_day1` is one run older than the latest forecast, never newer. The snapshots
are an hour apart and cannot say how long that time is. An older run is, on average, a worse forecast, so this
can cost v3 a little accuracy live and cannot flatter it.

**The confirmation is replaced by a measurement.** "Equal" was a shortcut: if the two were equal everywhere, the
live check's result would hold for `previous_day1` as well. They are not equal everywhere, so the live check's
own measurement is made for the field the job reads:

- `previous_day1` as it was in each snapshot, against the archive's final `previous_day1` for the same hours;
- the same 59 snapshots, the same hours (20 to 22 ahead decide, 23 to 26 are reported), the same eight columns
  and the same division by the column's standard deviation in training, all with the live check's own code;
- the live check's own limits: it is inside the limits if the average of the eight is at most 0.10 and every
  single one is at most 0.25;
- from frozen files only: the snapshots, the archive's values, the weather table, the feature file (its hours
  only) and the live check's result. If one of them is not the frozen file, the script stops;
- first the same code, given the latest forecast, must give the live check's eight numbers again. If it does
  not, the script stops.

The script is `weather_live_field.py`, tested on made-up numbers. It runs once, writes
`results/weather_live_field.txt` and never overwrites it. That file is frozen before rule W runs.

**What follows.** Inside the limits: the plan of (15) stands, and rule W runs on `previous_day1`, the field the
live check chose. Outside the limits: nothing more is run, and what to do is decided in a new entry.

**Reported, deciding nothing.** In how many snapshots, hours and values `previous_day1` is not the latest
forecast, and in the hours where they differ, which of the two is the archive's final value.

**I have seen this number already.** On 19 December a one-off script that is not in the repository gave it:
average 0.056, largest 0.162 (cloud cover). So this is not a blind test, and I say so. The limits were not
chosen after seeing it: they are the live check's, written down on 16 December before any snapshot was
compared. The script makes the number again inside the repository, so that anyone can check it.

**Before this, the check of the hourly job.** Main was clean and the same as GitHub (9b84036), and `python
frozen.py` found all 33 frozen files unchanged. All 33 hourly runs since the evening of 19 December were green,
and v2 has exactly one forecast for each of the 58 target hours from 19 Dec 08:30 to 21 Dec 17:30 UTC. Twice
OpenAQ delivered nothing for any sensor, for 8 and for 6 hours (19 Dec 18:00 to 20 Dec 01:00, and 20 Dec 14:00
to 19:00 UTC). The job ran every hour and added no rows, then wrote 10 and 7 forecasts at once when the
readings came, 12.5 to 21.5 hours ahead instead of the usual 21.5.

## 2026-12-21 (2) — the measurement for the field the job reads: inside the limits

The script and its tests were pushed first (9a47acc), so the code was public before it read the real
snapshots. After CI on it was green, `python weather_live_field.py --run` ran once and wrote
`results/weather_live_field.txt`. Given the latest forecast, the same code gave the live check's eight numbers
again. Then, for `previous_day1` as it was in each of the 59 snapshots, against the archive's final
`previous_day1` (177 hours that decide, 230 reported, 6 left out because the archive was not final):

| Column | latest forecast, 20 to 22 h (the live check) | `previous_day1`, 20 to 22 h (decides) | `previous_day1`, 23 to 26 h (reported) |
|---|---|---|---|
| temperature_2m | 0.033 | 0.034 | 0.059 |
| relative_humidity_2m | 0.017 | 0.018 | 0.035 |
| precipitation | 0.000 | 0.000 | 0.000 |
| cloud_cover | 0.152 | 0.162 | 0.306 |
| surface_pressure | 0.030 | 0.031 | 0.046 |
| wind_speed_10m | 0.051 | 0.058 | 0.109 |
| wind_east | 0.034 | 0.038 | 0.063 |
| wind_north | 0.095 | 0.103 | 0.210 |
| average of the eight | 0.051 | 0.056 | 0.103 |

The average is 0.056 (limit 0.10) and the largest is cloud cover, 0.162 (limit 0.25): **inside the limits. The
hourly job reads `previous_day1`, as planned in 2026-12-18 (15), and rule W runs on `previous_day1`.** These are
the numbers the one-off script gave on 19 December, as entry (1) said they would be if nothing was wrong.

**Reported, deciding nothing.** `previous_day1` is the latest forecast in every value in 54 of the 59 snapshots.
In the other 5 (asked 16 Dec 12:02 and 17:41, 17 Dec 12:13, 18 Dec 06:02 and 12:03 UTC) it is not: 15 of the
177 hours, 39 of 1,239 values. In those 15 hours the archive's final value is the latest forecast alone in 7,
`previous_day1` alone in 0, and neither in 8. So the snapshots never show `previous_day1` ahead of the latest
forecast. In the 162 hours where the two are the same, both are the archive's final value in 66 and neither is
in 96: that distance to the archive is what the live check measures.

`404be19fd266c06b28af59d920074123a99f80adef74b037a9868dd1ce2f0e61  results/weather_live_field.txt`

The same sha256 is in `data/SHA256SUMS` and in `data/README.md`.

## 2026-12-21 (3) — rule W's result: the weather does not go in

After CI on cb88933 was green, `python rule_w.py --run` ran once and wrote `results/rule_w.txt` and
`results/rule_w_folds.csv`. Field `previous_day1`, model GFS, v2's 21 columns plus 16 weather columns, the same
10,225 rows, six windows, 24-hour gap and ridge. v2 came out first exactly as v1.0 recorded it.

| Window | Rows | Same as now | v2 | With weather | Change |
|---|---|---|---|---|---|
| 1: 11 Dec 2025 to 3 Feb 2026 (winter) | 843 | 15.981 | 16.269 | 16.122 | -0.9% |
| 2: 5 Feb to 1 Apr | 845 | 10.699 | 9.762 | 9.611 | -1.5% |
| 3: 2 Apr to 27 May | 1,063 | 9.837 | 8.575 | 8.451 | -1.4% |
| 4: 28 May to 22 Jul | 1,075 | 5.213 | 4.728 | 4.848 | +2.5% |
| 5: 23 Jul to 16 Sep | 976 | 5.286 | 4.469 | 4.598 | +2.9% |
| 6: 17 Sep to 11 Nov | 730 | 10.660 | 9.665 | 9.805 | +1.5% |
| mean of the windows | | 9.613 | 8.911 | 8.906 | -0.1% |

The three conditions of 2026-12-13 (2):

1. **Fail.** The mean must be at most 8.733. It is 8.906, against v2's 8.911: 0.1% better, not 2%.
2. **Fail.** It must be better than v2 in at least 4 of the 6 windows. It is better in 3, the first three.
3. **Pass.** In the winter window it is not worse: 16.122 against 16.269.

**Rule W: the weather does not go in.** With these 16 columns the weather forecast changes the mean by 0.1%: it
is a little better from December to May and a little worse from June to November.

**What follows, as written before the test.** Pashan keeps v2 alone, and no v3 is fitted. Rule S is tested
without weather, and the station weather is not used (2026-12-18 (9)). Rule L has nothing to compare for
Pashan and only reports the new stations' live numbers (2026-12-18 (16)). The hourly job needs no weather.
The other field, `previous_day2`, and other columns are not tried afterwards to rescue the result
(2026-12-16). The README will say what the weather bought, with these numbers.

**Reported, deciding nothing.**

- The 80% band: v2 holds 0.814 on average (worst window 0.721, mean width 31.4); with weather 0.808 (worst
  0.723, mean width 30.7). Both are inside 0.77 to 0.85. In window 6 the band with weather holds 0.767, v2's
  0.847.
- Mean bias: v2 -1.408, with weather -1.437.
- The early-saved hours, last window: on its 99 rows that use such an hour, same as now 20.511, v2 19.735, with
  weather 19.672; on the other 631 rows, 9.114, 8.085 and 8.257. Weather loses to v2 in window 6 on the rows
  without an early-saved hour too, so those hours do not explain the result.

`182d1f6c7e5921a400c752ffe82e08c13d18e095057314d13680a3ee37cae6ef  results/rule_w.txt`

The same sha256 is in `data/SHA256SUMS` and in `data/README.md`. `results/rule_w_folds.csv` holds the same
windows with every digit; no rule reads it, so it is not in the list of frozen files.

## 2026-12-21 (4) — rule S's result: one of the eight stations is served, Transport Nagar-Nigdi

After CI on 2fee603 was green, `python rule_s.py --run` ran once and wrote `results/rule_s.txt` and
`results/rule_s_folds.csv`. Without weather, as rule W's frozen result says: each station's own frozen feature
file, v2's 21 columns, Pashan's six windows with the 24-hour gap, the same ridge, a model of its own. v1.0's
numbers for Pashan came out again first. MAE is the mean of the six windows.

| Station | Scored hours | Same as now | Model | Change | Band, average | Band, worst window | Result |
|---|---|---|---|---|---|---|---|
| Mhada Colony (12236443) | 4,520 | 15.252 | 13.818 | -9.4% | 0.760 | 0.518 (window 2) | not served: the band's worst window |
| Thergaon (12243017) | 4,193 | 16.602 | 16.206 | -2.4% | 0.704 | 0.535 (window 3) | not served: the MAE, and the band twice |
| Park Street Wakad (12237996) | 2,438 | 11.582 | 11.160 | -3.6% | 0.764 | 0.469 (window 3) | not served: the band's worst window |
| Revenue Colony-Shivajinagar (12236463) | 4,566 | 11.256 | 11.434 | +1.6% | 0.762 | 0.645 (window 3) | not served: the MAE |
| Transport Nagar-Nigdi (12236457) | 2,863 | 17.382 | 15.092 | -13.2% | 0.764 | 0.708 (window 4) | **served** |
| Katraj Dairy (12248370) | 2,198 | 8.141 | 8.022 | -1.5% | 0.740 | 0.481 (window 5) | not served: the MAE, and the band twice |
| Gavalinagar (12237987) | 2,136 | 13.827 | 12.490 | -9.7% | 0.736 | 0.688 (window 3) | not served: the band's average |
| Bhumkar Nagar (12238676) | 3,123 | 18.459 | 16.749 | -9.3% | 0.744 | 0.691 (window 6) | not served: the band's average |

The three conditions of 2026-12-13 (2): at least 2,000 scored hours; the mean MAE at least 3% below "same as
now"; the 80% band holds at least 0.75 on average and at least 0.60 in its worst window.

- **Hours:** all eight pass.
- **MAE:** five pass (Mhada Colony, Park Street Wakad, Transport Nagar-Nigdi, Gavalinagar, Bhumkar Nagar). Three
  fail: Thergaon (-2.4%), Katraj Dairy (-1.5%) and Revenue Colony-Shivajinagar, where the model is 1.6% worse
  than "same as now".
- **Band:** two pass (Transport Nagar-Nigdi, Revenue Colony-Shivajinagar). Six fail: two on the average alone
  (Gavalinagar 0.736, Bhumkar Nagar 0.744), two on the worst window alone (Mhada Colony 0.518, Park Street
  Wakad 0.469), two on both (Thergaon, Katraj Dairy).

**Rule S: one station is served, Transport Nagar-Nigdi.** The other seven are not, each for the reason in the
table. Four of them lose only on the band: their forecast beats "same as now" by more than 3%, but the band
does not hold what it promises, so a reader could not trust the range shown. Some miss by little (Bhumkar
Nagar's band 0.744 against 0.75, Thergaon's MAE -2.4% against -3%). The limits were fixed before the test and
are not moved, and nothing is tried again with other columns or with weather (2026-12-18 (13)).

**What follows, as written before the test.** At the launch the service has two stations: Pashan with v2, and
Transport Nagar-Nigdi with a model of its own without weather. Every station's numbers go into the README,
served or not, with the reason (2026-12-13 (2)).

**One number that looks odd, and why.** In Transport Nagar-Nigdi's window 6 the MAE is 45.250, and 55.497 for
"same as now": far above every other window. I looked at its frozen file once, by hand: 9 of the window's 243
scored hours are on 7 and 8 November, the Diwali weekend, with readings above 300, and they make 34% of the
absolute error of "same as now" in that window. Mhada Colony and Bhumkar Nagar have such hours in their window
6 too. They are real readings below the limit of 985, so they stay in. The size of this station's mean MAE
comes mostly from that one window, but not its lead: over the other five windows the model's mean is 9.061
against 9.759 for "same as now", 7.2% better (worked out from `results/rule_s_folds.csv`). The rule judges the
six windows as they are and is not run again without those hours. No script in the repository writes the counts
of the Diwali hours.

**Thin windows,** with fewer than 300 scored hours: Gavalinagar's windows 1, 2 and 3 (135, 175, 221), Bhumkar
Nagar's window 5 (151), Katraj Dairy's windows 3 and 4 (240, 254), Park Street Wakad's window 6 (255), and
Transport Nagar-Nigdi's windows 1 and 6 (285, 243). A window's MAE counts the same in the mean whether it has
135 hours or 1,001.

`59732d71b4ce116a4a5947144a7648290ef7f475185a059f5cca749ba4b476ec  results/rule_s.txt`

The same sha256 is in `data/SHA256SUMS` and in `data/README.md`. `results/rule_s_folds.csv` holds every window
of every station with every digit, errors and coverage only; no rule reads it, so it is not in the list of
frozen files.

## 2026-12-21 (5) — the launch plan after rules W and S: Pashan with v2, Transport Nagar-Nigdi with the full tier alone

Agreed on 21 December, before any model is fitted. The weather stays out (entry (3)), Pashan keeps v2, and one
new station is served: Transport Nagar-Nigdi, sensor 12236457 (entry (4)). This entry says what of the launch
plan of 2026-12-18 (15) stands, what falls away, and what is new.

**The Nigdi model.** `models/v3_12236457.json`, version "v3", as (15) says for the case without weather: v2's
recipe for another station. It is fitted once on every usable row of
`data/stations/features_12236457_frozen_2026-12-18.csv`, up to 11 Nov 2026 23:30 UTC: the 21 columns, the
standardised ridge with alpha 1.0, and the 80% band from the last 8 weeks, then a refit on all rows. That is
what rule S tested.

**The full tier alone.** v2 has three tiers: full (it needs 7 days of readings), day and short. Rule S tested
the full tier only, so Nigdi's model has the full tier only. Three tiers at Nigdi would need a test of their
own with its rule written first; that is not for now.

**What rule S did not test: how often Nigdi can be forecast.** Rule S scored the hours that had every column.
It did not ask how many hours those are. A one-off look at the frozen file, made today by hand and not by a
script of the repository: since December 2025 the full tier could forecast 51% of the hours that have a
reading, and 30% in the file's last 8 weeks. At Pashan it is 81% since December 2025. So about half of Nigdi's
hours, or fewer, will have no forecast. The page shows clearly when Nigdi has no forecast and why (its last 7
days of readings are not complete), with the time of its last forecast.

**`fit_model.py`.** Today it fits from our own table and writes Pashan's test numbers into the file. For a
station it fits from the station's frozen file, after checking its fingerprint. It refuses a station that
`results/rule_s.txt` does not serve, and it reads that result only if it is the frozen one. It writes the
station's own test numbers from `results/rule_s_folds.csv` into the file, and no weather section. The check
against scikit-learn stays, a file is never overwritten, and `python fit_model.py --again` must still give v2
exactly. Tests on made-up numbers come first.

**What falls away from (15).** The weather in the hourly job, the second Pashan model, rule L's comparison,
and the eight station weather tables. `live_weather.py` and the weather path in `forecast.py` stay in the
code, tested and unused: no model asks for weather. The README says so.

**What stays from (15).** No change to the tables. A copy of `forecasts` outside the repository before the
first new row. The same count and sum of the old rows before and after every deploy. `models/live.json` says
what runs and what is served, and each model runs on its own. The guard on the hourly job: before a push that
changes it, its dry run gives exactly today's v2 forecasts; after the push, the next run is green and writes
its v2 forecast.

**Rule L becomes a report.** There is nothing to compare for Pashan. After 14 days Nigdi's live numbers are
reported, whatever they are, against OpenAQ's final values asked on that day, as 2026-12-18 (16) describes.

**The launch branch** (984d0b5, local). All of it is still needed: `/stations`, `?sensor_id=`, the commit in
`/status`, the drop-down, a healthcheck line per model. Three things change:

- The warning "quiet for more than 6 hours" changes only for a model that has the full tier alone (today:
  Nigdi). Such a model is often quiet because its 7 days of readings are not complete, so it is warned about
  only when it could have forecast and did not. Pashan's line behaves exactly as today, and a test proves it.
  The healthcheck still says when Nigdi's readings themselves are old.
- The page's text is written again with the results.
- Its two database tests have never run. They must run and pass before that code reaches main, not for the
  first time on main: locally against a Postgres in Docker, and then again in CI at the push.

**The page and the API.** Nigdi is the second entry of the drop-down; Pashan stays the default. `/stations`
lists both, and `/forecast` and `/stats` answer for Nigdi with `?sensor_id=12236457`. The page shows Nigdi's own
test numbers from its model file. The seven stations that are not served are in a table of the README with
their numbers and reasons, and the page has one sentence with a link to it. They are not in the drop-down and
not in the API. The README explains in one line what v3 is.

**The early-saved hours: the repair stays after the launch and before the tag v2.0** (2026-12-18, first
entry), now for another reason. The repair changes the measurements table and what the hourly job reads, so
v2's dry run could no longer be exactly as today and the guard could not hold. It needs its own plan, backup
and tests, and two working days are left. Waiting loses nothing: our table keeps the first values and OpenAQ
still gives the final ones. The cost: until the repair, Nigdi's live forecasts start from first-saved values,
as Pashan's do. The test did not see that, so the live numbers can be a little worse than the test's. The
README and the page say so.

**The Diwali hours.** A small script writes for each served station, per window: how many scored hours are
above a fixed level, their share of the error, and the mean of the other windows. Counts and shares only, no
measured value. The level of 300 was picked after looking at Nigdi's window 6. It comes last, with the README,
and is cut first if time is short; then the README says it in words, without the numbers.

**The order of deploys,** each asked for first and each undone by a revert:

1. the model file, with `models/live.json` unchanged: nothing runs or is served differently;
2. the job writes Nigdi's rows: Nigdi goes into `also_run`, after the copy of `forecasts`. Before it, the dry
   run shows what Nigdi's first run would write, how many rows and for which hours;
3. the API and the healthcheck from the launch branch, with only Pashan served;
4. the launch: `models/live.json` serves Nigdi, and the page is built again with the drop-down and the new text;
5. the README.

The aim is Wednesday 23 December; Thursday 24 is the reserve.

**No forecast for an hour that has already started.** Looked up today, reading only: of the 931 forecasts in
the table (61 of v1, 870 of v2), none was issued after its target hour had started. The nearest was 0.71
hours ahead, once for each model: the first run of a model writes a forecast for every hour of the last 24
whose target is still ahead, and both first runs came 43 minutes before the next target. `forecast.py` keeps an
hour only if its target is later than the moment the run started; the database stamps `issued_at` a moment
later. Targets are on the half hour and the job usually runs at one minute past, so the two have not met so
far. A run that starts late, in the last seconds before a half hour, could still write such a row, because the
hour is checked against the start of the run and not against the insert. That small gap is open. It is closed
together with the repair of the early-saved hours, before the tag v2.0. Nigdi's first run will write such near
forecasts too.

## 2026-12-21 (6) — `results/rule_s_folds.csv` is frozen, because `fit_model.py` reads it

Entry (4) left this file out of the frozen list because no rule reads it. `fit_model.py --station` now does:
it writes a served station's test numbers into the model file from this file's six rows for that station
(the mean of the windows, and the figures over all scored hours: each window weighted by its hours). So the
file is frozen like every file a result is made from, before any station model is fitted. It is the file rule S
wrote; it has not changed since commit 765f968.

`336d0bc0debf9c74cce921a02e8f4d7a667bcad6d8b0bbac3f1b2f4cb0ab8642  results/rule_s_folds.csv`

The same sha256 is in `data/SHA256SUMS` and in `data/README.md`.

`fit_model.py --station` takes no choice from outside. It stops unless rule S's result, the frozen one, says
the station is served; it reads rule W's frozen result to know whether the weather goes in; it checks the
fingerprint of the station's feature file; and it never writes over a model file. Its tests run on made-up
numbers. No model has been fitted yet.

## 2026-12-21 (7) — the Nigdi model is fitted: `models/v3_12236457.json`

After CI on 4dd836e was green, `python fit_model.py --station 12236457` ran once. It read rule S's and rule
W's frozen results, the station's frozen feature file (sha256 `b1508ccd…1eecf`) and `results/rule_s_folds.csv`,
and wrote the file. Its numbers:

- version "v3", Transport Nagar-Nigdi (12236457), 24 hours ahead, no weather section;
- one tier, "full": v2's 21 columns, and it needs 168 hours of readings;
- learned from 5,462 rows, from 1 Mar 2025 06:30 to 11 Nov 2026 23:30 UTC;
- the band's two numbers: -0.357 below and +0.941 above (`lo_q` -0.35658048221997407, `hi_q`
  0.941043864835324), from 243 calibration rows, the last 8 weeks;
- the file's numbers predict what scikit-learn predicts: largest difference 0.0;
- the test numbers of rule S, of two kinds. The mean of the six windows, which is what the rule judged: MAE
  15.092 against 17.382 for "same as now", band 0.764 with 0.708 in the worst window. Over all 2,863 scored
  hours together, each window weighted by its hours: MAE 11.333 against 13.098, band 0.757.

`b9ea4f438b873c7cf666ee935ce4f43e372aab80471654147c0439b3a114f72f  models/v3_12236457.json`

**The band is wide and lopsided.** Its upper number is +0.941; v2's is +0.416 (and -0.253 below, from 730
calibration rows). For a forecast of 60 the band is 39 to 116; with v2's numbers it would be 45 to 85. The
band comes from the model's errors in the file's last 8 weeks, 17 Sep to 11 Nov 2026. Those 243 hours hold the
Diwali weekend and the start of the smoky season, when the readings were often far above the forecast. It is
the recipe that rule S tested and that made v2's band, and nothing about it is changed.

**This final band has never been scored.** Rule S tested the recipe in six windows, each with a band from the
8 weeks before it. The band in the file comes from the last 8 weeks and has no later hours to be tried on. v2's
band was in the same place at its launch. The live record will show what it holds.

**Deploy 1.** The file is committed with this entry. `models/live.json` is unchanged and names only v2, so
nothing runs the new file and nothing serves it. Before the push, the dry run of the hourly job named v2 and
Pashan alone.

## 2026-12-22 (1) — deploy 2: the hourly job writes Nigdi's rows, and nobody is served them yet

**The check before it.** Main was clean and the same as GitHub (8d7b69d), and all 37 frozen files matched. All
23 hourly runs since deploy 1 were green, and v2 has exactly one forecast for each of the 21 target hours from
22 Dec 09:30 to 23 Dec 05:30 UTC.

**The copy of `forecasts`.** All 952 rows (61 of v1, 891 of v2), read with one SELECT on 22 Dec at 08:48 UTC
and saved as a CSV with the table's ten columns: `forecasts_2026-12-22_0848.csv` in the folder
`pune-aqi-backups`, which lies next to the repository on my Mac. It is not in git and not uploaded anywhere;
the table itself is in Neon. To four decimals the sums are 64419.8400 (point), 47754.1598 (lower) and
91545.9107 (upper). Read back from the file, every value is the table's.

`9d86cdf8c62ea12c9ef5bf29b1a06dc9ba1e71dd0ed64ed71703203b7d9c8cd6  forecasts_2026-12-22_0848.csv`

**What changes.** `models/live.json` alone: Nigdi's file, `models/v3_12236457.json`, goes into "also_run".
The job runs the served models first and then those that also run, so v2 runs first, as before. No code of
the job, of the API or of the page changes. With it come one test that follows the new list, two new tests
(below), and the documents.

**A rule of 18 December is replaced.** On 18 December the rule was: until the launch, `models/live.json` lists
only v2. As agreed on 21 December (entry (5), deploy 2), it now reads: until the launch only v2 is served, and
Nigdi's v3 runs unserved from deploy 2 on. The test that held the old rule,
`test_until_the_launch_only_v2_is_live`, is changed to hold the new one. The rest of that day's rule stands:
before a push that changes the hourly job, its dry run gives exactly today's v2 forecasts, and after it the
next run is green and writes its v2 forecast.

**The guard.** Today's list and the new list, as dry runs on the same clock (22 Dec 08:52 UTC), with no ingest
between them: the first 27 lines of the new run, everything about v2, are the old run byte for byte. The new
run then adds Nigdi's lines.

**What Nigdi's first run would write,** on that clock: 4 rows, for the target hours 23 Dec 02:30, 03:30, 04:30
and 05:30 UTC, the nearest 17.6 hours ahead. Of Nigdi's 21 hours of the last 24 with a reading, the full tier
fits 4; the other 17 have no complete week and get nothing. No row is for an hour that has started: the job
keeps an hour only if its target is later than the start of the run (2026-12-21 (5), last paragraph). The real
first run is the next hourly run after the push and writes what is complete then.

**When Nigdi cannot be forecast,** the job prints "full 0, no tier N" and "nothing to issue this run" for it,
and the run is green. **When Nigdi's model fails,** the error is printed, the run is red, and the healthcheck
step still runs. In both cases v2's forecast is written first: v2 is first in the list, and each model opens
its own connection and commits its own rows. Two new tests show it on made-up data
(`tests/test_forecast_live.py`).

**Why nothing that is served changes.** The API on main asks the `forecasts` table seven questions, and each
one names Pashan's sensor (`sensor_id = %s`, given 12238693); five of them name v2 as well. `/forecast` answers
404 for any other sensor, and `/stats` and `/status` take no sensor. The healthcheck on main does not read
`forecasts` at all. The page asks the three routes without a sensor. This is read from the SQL; a test on a
real database, with rows of another station and model in the table, comes with deploy 3, which needs Docker
anyway. After the push the three answers are compared with the answers saved before it.

**One line that is now out of date.** The top of `forecast.py` still says "until the launch that is v2 alone".
It is corrected with deploy 3: changing a file of the hourly job for one sentence is not worth a deploy of its
own.

## 2026-12-22 (2) — deploy 3: the API for several stations and a healthcheck line per model, with Pashan alone served

**The check before it.** All 9 hourly runs since deploy 2 were green. v2 wrote in every run that brought a new
reading, and in the one run in which both wrote, v2 wrote first (10:01:56 UTC) and Nigdi's v3 three seconds
later. Nigdi has 6 rows, all from that first run. It has written nothing since, and that is the model, not a
fault: Nigdi sent no readings from 15 Dec 08:30 to 16 Dec 01:30 UTC, so for every hour from 22 Dec 08:30 UTC on
the reading of 168 hours before is missing, and the full tier has no hour with every column. It starts again
with the reading of 23 Dec 02:30 UTC. The 952 rows of the copy are unchanged, with the same sums.

**How the branch came in.** `launch` (984d0b5, local) was brought up to date by merging main into it, locally;
two documents were merged by hand. Of its 13 files, 9 went into this deploy. The 4 files of the page stay on the
branch for deploy 4: `build_page.py`, `docs/index.html`, `page/template.html`, `tests/test_page.py`. Against
main they show no change, and `python build_page.py --check` says the page is up to date.

**The API.** `/stations` lists every served station, the default one first. `/forecast` and `/stats` take
`?sensor_id=` for a served station; without it they answer for Pashan, as before. `/status` and `/health` name
the commit the API runs (`commit`: Render's `RENDER_GIT_COMMIT`, or "unknown"). Which stations are served comes
from `models/live.json`. Until the launch that is Pashan alone, so `/stations` lists Pashan alone and Nigdi's
sensor is refused with 404, although its model writes forecasts.

**What is new in the old answers, and nothing else is:**

- `/status` and `/health` have one more field, `commit`;
- `/` names `/stations` among its endpoints, and the description in `/docs` names it too;
- `/stats?sensor_id=...` used to ignore the sensor and answer for Pashan. Now it answers 404 for a station that
  is not served and 422 for a sensor that is not a number, as `/forecast` always did. `docs/api.md` says so;
- the 404 keeps its words: "no model for sensor N; served: 12238693".

Checked before the push: the new code, run on my Mac and reading the cloud database with SELECT only, against
the live API with the old code, on the same data. `/stats` is the same in every field. `/status` differs in
`commit` and in the moment of asking, `/forecast` in the moment it was made.

**The healthcheck** has a line for every model in `models/live.json`: when it last issued, how many hours
ahead it has on file, how many hours of the day before had a reading and no forecast.

- A model with several tiers, Pashan's v2, is named in a warning when it has issued nothing for more than 6
  hours (`QUIET`). This is the rule of 2026-12-18 (15), unchanged; its tests from the branch pass unchanged.
- A model with one tier, Nigdi's v3, is never called quiet (2026-12-21 (5)). Its line also says how many of the
  hours without a forecast had every column, and how old its station's newest reading is. It is warned about
  when an hour of the day before had every column and got no forecast (`MISSED`), and when its station's
  readings are more than 6 hours old (`LATE`). Neither turns the job red.
- "Every column" is decided by the hourly job's own code, `forecast.py`, on the readings in the table now, so
  the rule is written once. Two kinds of hour are not held against the model: hours whose target had passed
  before the model wrote its first forecast, and readings that were saved after their target hour had begun.
  One limit is known: a reading that the value policy judges differently later, when its neighbours have
  arrived, can be counted differently than the job saw it.
- The lines per model are extra and sit in a block of their own. If they cannot be made, one line says so
  ("no lines per model"), and the verdict, the exit code and every other line are what they are today. A test
  shows it for green, for upstream lag and for red.

**`forecast.py`:** only the sentence at its top that was out of date since deploy 2.

**The tests.** With a local Postgres in Docker, started only for this: 484 passed, none skipped, 47 of them
database tests. Among the new ones is the test agreed with deploy 2: with the readings and forecasts of another
station and model in the tables, past and ahead, every answer for Pashan is what it was before. The two database
tests of the branch ran here for the first time, before their code reached main. Two of my new tests failed
first, because the hole I had made up in the readings was too short in one and began an hour late in the other;
the code was right both times, and only the tests' made-up data was corrected.

**The guard,** today's code from GitHub against the new code, on the live data:

- `forecast.py`, two dry runs on the same clock (22 Dec 17:18 UTC): the same 40 lines byte for byte, v2's rows
  and Nigdi's.
- `healthcheck.py`, back to back: every line of today's output is in the new output unchanged and in the same
  order; three lines are added, a rule and one line per model. Nigdi's model had issued nothing for 7.3 hours
  and got no warning.

**For deploy 4.** On 23 December Nigdi's forecasts on file end at 23 Dec 07:30 UTC (13:00 Indian time). The
next ones can only be made from the reading of 23 Dec 02:30 UTC on, for 24 Dec 02:30 UTC and later. So for most
of the day of the launch the page will have no hour ahead for Nigdi. The page must say that plainly, as agreed.

## 2026-12-23 (1) — the README gets the results of December before the launch; its tables are written by a script

**Before the launch, not with it.** The live page will link to the README's table of the eight stations. So
the README gets its section on December 2026 first, in a push of its own that deploys nothing: the link's
target can be looked at on GitHub before the page that links to it is live. The section reports the weather
test and the test of the eight stations and says which station passed. It is worded to be true before and
after the launch: it does not say that Nigdi is shown anywhere. The lines of the README that the launch makes
untrue ("for one of them", "No weather", "One station") change with the launch; the rest of the README
follows after it.

**No number typed by hand.** `readme_tables.py` writes the section's three tables into
`results/readme_tables.md` from rule W's and rule S's frozen results: the weather test window by window, the
eight stations as rule S judged them (the mean of the six windows, with each result and its reason), and the
station that passes over all its scored hours together. It stops if a result file is not the frozen one, or
if the windows do not give the verdict and the numbers that rule S's result prints. The README holds the
tables exactly as written, and `tests/test_readme_tables.py` compares the three. The same tests check that
every number with a decimal point in the section is in a result file, and that the sentences which count
(better in 3 of 6 windows; five stations beat "same as now", two pass the band, four lose on the band alone)
are what the tables hold. `results/readme_tables.md` is made again whenever the script runs, like the built
page; its inputs are frozen, so it can only change if the script does.

**Two kinds of number, each named.** Rule S judged the mean of the six windows (Nigdi: 15.092 against 17.382).
Over all of Nigdi's 2,863 scored hours together, each window weighted by its hours, the numbers are 11.333
against 13.098. The README gives the rule's numbers where it says why Nigdi passes, and the others in a table
of their own with its kind in the heading. The page will do the same.

**The check before it** (23 December, 01:30 Indian time): main was clean and the same as GitHub (793f3c7), all
37 frozen files matched, both hourly runs since deploy 3 were green, and Nigdi had its 6 rows, for 23 December
08:00 to 13:00 Indian time.

## 2026-12-23 (2) — deploy 4, the launch: Nigdi is served, and the page shows both stations

**What changes.** `models/live.json` serves Transport Nagar-Nigdi (12236457) with its v3 next to Pashan with
v2. The hourly job runs the same two models in the same order as since deploy 2, so nothing changes for it.
The API answers for Nigdi, and the page gets a drop-down with the two stations. Pashan stays the station that
is answered when none is named.

**The API: `/status` and `/health` take a station.** With `?sensor_id=` they answer for a served station: its
own newest reading, and what its own model has on file. The page needs that for Nigdi, to say when its
readings are late and when its last forecast was written. Without a station they answer for Pashan, and
Pashan's three answers do not change in any field. A station that is not served gets 404, as on `/forecast`.

**The page's text** was agreed before anything was built. Four changes came from reading the first draft: "in
the Pune area" (Nigdi is in Pimpri-Chinchwad; the titles keep the stations' official names); the note on the
early-saved hours says whose doing they are (the hourly job saves an hour before all four quarter-hour
readings have arrived); the weather paragraph says the test was made at Pashan only and that by the rule its
answer holds for the other stations; and the paragraph on the stations says why four were never tested.
Reading the built page once more changed that note in two places, so that it says what was measured: the job
"often" saves an hour early, not "sometimes", and "about half" is "of the hours the job has saved" (573 of
1,104 at Pashan), not of all hours in the database.

**What the page shows for an hour without a forecast,** for both stations: the chart keeps the hour on its
line of hours and draws nothing there; the title counts ("5 of the next 21 hours have a forecast"); a sentence
names the hours and says why; the table has a row "no forecast"; and when no hour ahead has one, the card says
so, with the reason and the time of the last forecast. For Pashan this changes nothing unless Pashan has
missing hours. A station whose model has one tier, Nigdi, also gets a part of its own, "This station's
forecast": what it learned from, its test numbers of both kinds, the ten readings a forecast needs, why its
range is wide and wider above, that this range has never been checked, and that its live record starts on
23 December 2026.

**A record with nothing in it.** Nigdi starts with no checked forecast. The page then says so and shows the
test's rows alone. With fewer than 168 checked hours, one week, it says that the record is short.

**Numbers: which kind, and where from.** Every test number on the page says whether it is over all scored
hours or the mean of the six windows. Numbers that can change come from the service. A few are fixed text, and
`tests/test_page.py` holds each one to its source: the weather test to rule W's result, the count of stations
to rule S's result and the audit, Nigdi's two windows to rule S's windows, what a forecast needs to
`dataset.py` and Nigdi's model file, the weeks its range was cut from to the model file, the cost of the
early-saved hours to `results/early_hours.txt`. One of them was wrong in the draft: Nigdi's Diwali window is
45.2 to one decimal, not 45.3. The result file prints 45.250, which is itself rounded from 45.24998, and a
rounded number must not be rounded again. The test now computes it from the file.

**Five tests held a rule that the launch changes, and change with it:** the real list of live models, "until
the launch the API serves Pashan alone", "Nigdi's sensor is refused until the launch", the words of the 404
(the same sentence, which now names both sensors), and "until the launch the page lists Pashan alone".

**Checked before the push.**

- All tests with the database tests against a local Postgres in Docker: 517 passed, none skipped, 48 of them
  database tests, one of them new (`/status` for another served station).
- The hourly job: `models/live.json` is the only file of the job that differs from GitHub. With today's list
  and with the new list, on one clock (22 Dec 20:43 UTC), the dry run of `forecast.py` is the same 38 lines
  byte for byte, and so is the output of `healthcheck.py`.
- The API: the new code with the new list, run on my Mac and reading the cloud database with SELECT only,
  against the live API. `/stats` is the same in every field; `/status` and `/forecast` differ only in the
  moment of asking and in the commit's name.
- Pashan's view of the page: today's page and the new page, fed the same saved answers in a real browser. The
  addresses asked, the title, the status line, the card, the chart's title and its drawing, the table, the
  record's first sentence, the availability, the record per tier, the steps, the facts and the footer are the
  same. What differs is what was agreed: the drop-down, the opening sentence, the name of the test rows, the
  note on the early-saved hours, and "Where it loses". With hours missing, also the title, the sentence that
  names them, the table's rows and the chart's line of hours.
- Nigdi's page in its states, in the same browser: every hour ahead, most hours without a forecast, nothing
  ahead, nothing checked yet, a short record, late readings, an older service that answers `/status` for
  Pashan, no answer, a service that refuses the station, the wait after a change of station, and back to
  Pashan. `page/check.js` holds these states now and ends with "errors: none".

**A fault found by these checks, and fixed before the push.** After a change of station the status line of
the station before stayed on the page: during the wait for the new station's answers, and for as long as they
failed. So Nigdi's title could stand over "Newest reading: 23:00", which was Pashan's. A change of station now
takes the status line off the page, and the new station's answers draw it again. `page/check.js` had missed it
because its "no answer" state did not print the status line. It prints it now, and it has two more states: a
service that refuses the second station, and the wait after a change of station, in both directions. Those new
lines showed a fault in the check itself: after a visit to the second station its made-up service kept
answering with that station's numbers, for Pashan too. That is corrected. The page was right there.

**The minutes after the push.** GitHub Pages publishes the page a minute or two after the push. Render needs
longer to build the API. In between, the page lists Nigdi and the old API still refuses it with 404. Choosing
Nigdi then says "The service did not answer. It may be starting, or this device may be offline. You can try
again. The saved copy is of Pashan.", with no status line and no forecast. Pashan's view is not touched. The
two cannot go out in two pushes: the page's list of stations is built from `models/live.json`, and a test
holds the built page to it.

**Playwright** was downloaded for that look, with my yes: the package into `node_modules/`, which git ignores,
and one browser without a window, 108 MB, into the Mac's cache. Both are removed when the launch is done.

**The first day.** Nigdi's six forecasts on file are for 23 December, 08:00 to 13:00 Indian time. The next
ones can be made from the reading of 08:00 on, for 24 December 08:00 and later (2026-12-22 (2), last
paragraph). So on its first afternoon the page shows a hole of about 16 hours for Nigdi, and says why.

## 2026-12-23 (3) — deploy 5: the rest of the README and the documents; Nigdi's first live day was not as expected

**What it is.** The last of the five deploys of 2026-12-21 (5). It changes documents and adds tests that hold
the README's new numbers. It deploys nothing: no file of the hourly job, of the API's image or of the page
changes.

**The check before it** (23 December, 21:36 Indian time). Main was clean and the same as GitHub (2f5f93f), and
all 37 frozen files matched. All 20 hourly runs since the launch were green. v2 wrote in each of the 15 runs
that brought a new reading for Pashan, a few seconds after the reading was saved: one forecast for each of the
17 hours from 24 December 00:00 to 16:00 Indian time, all from the full tier. The other 5 runs brought no new
reading for Pashan and wrote nothing, which is normal. The 952 rows of the copy of 22 December are unchanged,
with the same sums. Of the 987 forecasts in the table, none was written after its hour had begun. One thing
that is not ours: the runs of 20:31 and 21:31 brought no new reading for any of the 13 stations, and the newest
reading is of 16:00.

**Nigdi's first live day was not as expected.** Entry 2026-12-22 (2) said Nigdi's forecasts would start again
with the reading of 23 December 08:00 Indian time. They did not, because that reading never came. The station
sent nothing for the ten hours from 05:00 to 14:00. It also sent nothing for 02:00 and 03:00, a gap short
enough to be bridged.

- Nigdi still has its 6 forecasts, all from its first run on 22 December, for 23 December 08:00 to 13:00.
  Nothing has been written since.
- None of the six is checked, and none can be while those hours have no reading: all six lie in the gap.
- It is the station and not the job. The healthcheck counts 18 hours of the day before without a forecast, and
  0 of them with every column. The readings of 00:00, 01:00 and 04:00 lack the reading of 168 hours before
  (the gap of 15 and 16 December). Those of 15:00 and 16:00 lack readings of 1, 2, 3 and 6 hours before.
- What the gap costs from here, worked out with the hourly job's own code on the table's readings and made-up
  readings for every hour to come (a one-off look, not a script of the repository). The first readings a
  forecast can start from are those of 03:00 and 04:00 on 24 December. Then every reading from 15:00 on that
  day, except those of 05:00 to 14:00 on 25, 29 and 30 December. Each forecast is for the same hour a day
  later. If OpenAQ still sends the missing hours, the job saves them and this changes.

The README says this in words, under "Where Nigdi's model loses, and what is not known yet", and points here.

**The README.** What is new or changed:

- the top: both models with their own test numbers, and the count of tests. Nigdi's band stands there as
  76.4%, which is the 0.764 that rule S printed, so that the cell reads the same way for both stations;
- "How it works" and "Try it": a model file for each station, named by `models/live.json`; `/stations`;
- a new part, "Where Nigdi's model loses, and what is not known yet": the winter window, the band under 0.80
  in five of its six windows, the wide range that has never been scored, the hours without a forecast and why,
  the first live day, the short live record, and a list of what is not known;
- "The live record": Nigdi's record, rule L as a report with its day, and the early-saved hours with the
  numbers of `results/early_hours.txt`;
- a new part, "What is not built or not finished": the repair, the gap in which a forecast could be stored just
  after its hour began, words of its own for a refused station, smaller models for Nigdi, the weather code
  that is tested and unused; and what waits, with the page as a React project named as planned and not started;
- "How it is built" and "What is where": the two model files and the list, the frozen files, every script.

The parts about how the page is built are as they were.

**Every new number is held.** `tests/test_readme.py`, 14 tests. Each number in the new text comes from a result
file, a model file, `models/live.json`, `data/SHA256SUMS` or the code, and a test compares the two. The count
of tests is asked from pytest itself. On a copy of the README, 43 wrong numbers, words and links were tried, and
each one made its test fail.

**The days of the early-saved hours, checked before the commit.** `results/early_hours.txt` names no day. They
were found and measured on 16 December: that is the day of entry 2026-12-16 (2), `data/README.md` says OpenAQ
gave the values on 16 December, and the three saved files and the result were written that day. The 18th
is the day the repair was decided (the first entry of 18 December) and the day the script was committed. The
README names both days, and a test holds them to the log and to `data/README.md`.

**The tests.** 531 are collected. Without a database 483 passed and 48 were skipped: the database tests did not
run on my Mac, because Docker was off, and no file that they test has changed. The lint is clean, the page is
what `page/` builds, the README's three tables are as the script writes them, and all 37 frozen files match.
The push runs CI, because a test file is new, and CI runs every test on both Pythons.

**The day of the report: 8 January 2027.** Entry 2026-12-18 (16) fixed the 14 days as the days after the
launch, and said they move with it. The launch came on 23 December, a day earlier than planned. So the hours
are those of 24 December to 6 January, and the check is on 8 January, the first whole day on which every one
of them is at least 24 hours old. The plan had 25 December to 7 January, and 9 January. Vaibhav agreed to
8 January on 23 December.

**The Diwali numbers are not made.** The small script of 2026-12-21 (5) was to come last and to be cut first.
It is cut, and Vaibhav agreed on 23 December. The README says it in words, as before: one window weighs heavily
in Nigdi's mean, and that window holds the Diwali weekend.

**A note for a later change, in Vaibhav's words (23 December):** "in the minutes when the page is newer than
the API, a refused station is told 'The service did not answer', which is not exactly true. Words of its own
for a refused station are a later change." The README names it under what is not built.

**The local branch `launch`** (ef3baf8, never pushed) is no longer needed. Its page files went to main with
deploy 4, taken with `git restore --source launch`, so git does not see the branch as merged. It is not
deleted yet.

**The other documents.** `CLAUDE.md`: where the work stands after the launch, what waits, and that two model
files are live. `docs/testing.md`: the count of tests, a row for the new test file, and one line taken out. It
said a test for `healthcheck.py` was still owed. The script itself runs in the database tests, and its lines
per model are tested in `tests/test_healthcheck.py`. `docs/api.md`: its first lines named three endpoints and
8 tests. There are five routes now, and the count is gone.

**One line that stays out of date.** A comment in `service.py` still says "until the launch, Pashan with v2
alone". The file is in the API's image, so changing it would build and deploy the API again. It is corrected
with the next deploy that touches the API, as the sentence in `forecast.py` was on 22 December.

**What waits,** in this order: the report of 8 January 2027, with `rule_l.py` written and tested on made-up
numbers first; the repair of the early-saved hours; the tag v2.0.

**The page as a React project is not in that order** (Vaibhav, 23 December). It is the next piece of work and
starts now. It does not depend on the report, the repair or the tag. It is planned and not started: until it
is built, the page is `page/` as it is.

## 2026-12-24 — the page moves from one file to a React project: why, what is given up, and the rules it is built by

**The decision** (Vaibhav, 24 December). The live page is built again as a frontend project of its own: React
and TypeScript, built with Vite, in the folder `web/`, with components, styles and tests in separate files. The
backend stays as it is: FastAPI, Postgres, the hourly job. Entry 2026-12-23 (3) named this as the next piece of
work. This entry says why, what is given up, and the rules it is built by. Nothing is built yet.

**Why.**

- A first-time visitor who knows nothing about air quality or machine learning must understand the page. In ten
  seconds they should know what this is, what the air will be like tomorrow at this station, and whether the
  forecast can be trusted. Today's page has all of that, but the answer does not come first.
- The page should be a real frontend project. Today it is one file of 1,052 lines, with its markup, its styles
  and its script together. Its parts cannot be tested one by one: `tests/test_page.py` checks its text, and how
  it behaves in a browser is looked at by hand, with `page/check.js`.
- It should look designed: simple, with a few elements that explain something, and none for decoration.

**What is given up.**

- One file that anyone can read with "view source". The browser will get built files, made small and hard to
  read. The readable sources are in `web/`.
- "No libraries" and no build step. The page will run on React, 2 packages. 12 more build and test it, and 2
  more are on my Mac for the look in a real browser. With what these need, that is 105 packages and about
  208 MB on my Mac, none of it in git. Building needs Node.
- A small page. Today it is 130,841 bytes, 71,353 gzipped, with its fonts, in one file. The new page is expected
  at about 180 KB with its fonts. That is an estimate from before anything is built. The real size is measured
  in step 2 and then held by a limit in CI.
- The check that the page in the repository is byte for byte what its sources build (`build_page.py --check`).
  The new page is built by a workflow and is not kept in git.
- Serving the page straight from `docs/`. A workflow deploys it, and that needs one change in the repository's
  Pages setting, made by me.
- A build without the npm registry. Every version is pinned, and a lockfile is kept.

**What does not change.**

- Every rule in `CLAUDE.md`. A yes before every commit, every push and every download.
- The hourly job, the model files and the tables are not touched. The API's answers stay as they are, and
  nothing new is needed from it. If an element ever needs something new from the API, it is proposed first.
- Every sentence and number on today's page was approved (2026-12-23 (2)) and stays in the same words. A
  sentence may move, fold away, or stand next to a picture. What is to be removed or reworded comes as a list,
  for a yes. New sentences come on a list too.
- Every fixed number on the page stays held to its source file by a test.
- The page publishes no measured PM2.5 value: it shows forecasts, and the record as averages. OpenAQ names no
  licence for these stations (2026-12-18 (5)). An element that would need past readings hour by hour is not
  built without asking.
- No health advice of our own. Words on what a level means for health only as a quote of CPCB's own description
  of the scale, with a link, and with the note that the scale is made for 24-hour averages.
- The page asks nothing from the internet but our API. Fonts and icons are packed in, with their licences. No
  analytics, no cookies. Everything stays free.
- The page still does all that it does today (2026-12-23 (2)): both stations; the status line; the forecast for
  an hour with its range; the hours ahead, with the hours that have no forecast and why; the record, also when
  nothing is checked yet or it is short; the state when no hour ahead has a forecast; where it loses, the
  weather test, the eight stations, this station's forecast, the early-saved hours, how it runs, the credits;
  the wait, the retry and the saved copy. New: the stations come from `/stations`, Pashan first, and the station
  is in the address (`?sensor_id=`), so that a link can open Nigdi.
- From phone to desktop, by keyboard, with a screen reader, and with reduced motion.

**How it is built.**

- To run: `react` and `react-dom` 19.3.1, and nothing else. No router, because it is one page. No chart library:
  the charts are small SVG drawings written by hand, as today. No date library: the browser's own `Intl` with
  `Asia/Kolkata`, as today. No CSS framework.
- To build and test: `vite` 8.4.5, `@vitejs/plugin-react` 6.4.0, `typescript` 7.1.2 in strict mode, `vitest`
  5.1.2, `jsdom` 31.3.0, `@testing-library/react` 16.3.3 with `@testing-library/dom` 10.4.2,
  `@testing-library/user-event` 14.6.15, `@testing-library/jest-dom` 8.0.0, `@types/react` 19.3.4 and
  `@types/react-dom` 19.3.0.
- To lint and format: `@biomejs/biome` 2.6.12, and not ESLint. On 24 December ESLint's TypeScript plugin asks
  for TypeScript below 6.1, and its accessibility plugin does not accept ESLint 10.
- Only on my Mac, for the look in a real browser: `@playwright/test` 1.66.1 and `@axe-core/playwright` 4.14.1.
- These are the newest stable versions in the npm registry on 24 December. All are pinned. Node 26.
- The types of the API's four answers are written by hand and checked in three ways. TypeScript compiles every
  real saved answer against them. A database test compares each saved answer's keys and kinds of values with
  what `service.py` builds. And the page checks an answer's shape before it draws, and treats a wrong shape as
  no answer.
- All fixed text is in one file, `web/src/text/fixed.json`, word for word. `tests/test_web_text.py` holds each
  number in it to its source, as `tests/test_page.py` does today. A frontend test shows that every sentence of
  that file is on the page.
- The same words: a script lists every sentence and sentence piece of today's page. A test says each one is in
  the new project unchanged, or on the approved list.
- Saved answers: real ones with their date, and made-up ones marked as made-up. Among the real ones are those of
  24 December: Nigdi with no hour ahead and nothing checked, late readings at both stations, and a station that
  the service refuses.
- CI gets a frontend job: lint, type check, tests, build, and a size limit. JavaScript at most 100 KB gzipped,
  styles 12 KB, fonts 90 KB. The final limits are the real build plus 10%, and never above these.
- Local work uses the saved answers, or passes the requests on to the live API through Vite's own proxy. The
  API's CORS setting is not touched.

**The design.**

- The answer comes first. One idea per screen. Long notes fold away under titles that already say the point.
- The order: the top (title, stations, status line); the answer; the hours ahead; how it has done so far; where
  it loses; how it runs; the credits.
- Six elements that explain. Each works without motion and has its words as text. India's scale as a meter, with
  a marker at the forecast. Ten dots for "eight times in ten". A picture of the air that gets hazier as the
  forecast rises. "Written, then checked", as a small timeline with real times. Plain words on tap for PM2.5,
  µg/m³, the range, "same as now" and the average miss. The model against "same as now" as two bars.
- A map of the two stations is left out. It needs map data from outside, with a licence of its own, and it
  explains little.
- Colours, each with its contrast on cream and on paper. Cream `#F5F0E1` is the page and paper `#FCFAF2` the
  answer, the charts and the tables. Ink `#26331C`: 11.72 and 12.78. A second ink `#515B45`: 6.29 and 6.85.
  Olive `#5C6B2E`: 5.12 and 5.59. Green `#30682B`: 5.87 and 6.40. Stone `#8A8C74`, the bars of "same as now":
  3.03 and 3.30. Edge `#7B8160`, the borders: 3.58 and 3.90. For the status line's words `#7A5A10` (5.59 and
  6.09) and `#983727` (6.33 and 6.90). Sage `#B7C4A0` and line `#DDD5BD` are for fills and hairlines only.
- Text has at least 4.5 to 1, marks and borders at least 3 to 1. A test will compute this from the colour file.
- The brief's green `#3E6B3A` became `#30682B`. As text it passed (5.47). As a chart line it was a little too
  grey: 0.091, where the chart check asks for 0.10.
- The colours of India's scale are used only in the meter, each with its name.
- Typefaces: Newsreader for the headings and the one-sentence answers, and Hind for all other text and every
  number. Both are under the SIL Open Font License and are packed in. Khand is dropped.

**Deploying.** A GitHub Actions workflow builds and deploys the page, and the build is not committed. So no
tool writes into `docs/`, where this log and the other documents are, and `docs/index.html`, the old page,
stays as the way back. It needs one change by me, in the repository's Settings, under Pages, under "Build and
deployment": the Source becomes "GitHub Actions". The way back is the same place: "Deploy from a branch",
`main`, `/docs`, Save. GitHub's documentation does not say whether the old page stays up between that change
and the first deploy, so a gap of a few minutes is possible. After the switch, GitHub Pages serves the built
page only. The documents in `docs/` stay in the repository.

**The steps.** Step 2: the page is built on a local branch, in five stages, each a commit of its own after a
yes: the skeleton; the data and the words; the page and its states; the six elements; the look in a real
browser, the size and the documents. It ends with pictures of both stations on desktop and phone and of every
special state, the test counts, the lists of sentences removed, reworded or new, and the size of the build.
Step 3: the switch, as a deploy of its own, checked like the launch: CI green, both stations in Chrome, the
links, no console messages, the API unchanged, the next hourly run green. The old page stays live and in the
repository until the new one is proven. Its files (`page/`, `build_page.py`, `tests/test_page.py`) are removed
afterwards, in a commit of their own.

**Still open, and what is built until it is answered.**

- Proposed in the plan and built unless I say otherwise: the two typefaces above; two buttons side by side for
  the two stations, not a drop-down; `?sensor_id=` in the address, the API's own name; no map.
- Not decided: whether CPCB's own words on each level are quoted under the meter. They stay out until I have
  seen the exact quotes and said yes.
- Two sentences will no longer be true and need new wording: "One file, no libraries." and "answers three
  questions", because the page will also ask `/stations`. Two new sentences are needed: one line with numbers
  on how it has done, on the first screen, and words of its own for a station that the service refuses. All
  four come on the list.

## 2026-12-24 (2) — the page: four additions to the plan, the downloads, and the skeleton

**Four additions** (Vaibhav, 24 December, with the yes to the plan). They change the steps of today's first
entry.

- **The look comes early.** As soon as the first screen exists, the top and the answer, with the real colours
  and typefaces, a picture of it is opened on my screen, desktop and phone, and the work stops for my yes before
  the rest is built. The look is the reason for this work.
- **So the stages change their order:** 1 the skeleton and CI; 2 the first screen, and the stop for the look;
  3 the data and the words; 4 the rest of the page, its states and the other three elements; 5 the look in a
  real browser, the size and the documents.
- **The switch comes in two parts, as with the launch.** First `web/` and its CI job reach main, while the old
  page stays live and nothing is deployed, so that CI proves that the project builds there. Only after that
  come the deploy workflow and my change in the Pages setting. This replaces "the switch, as a deploy of its
  own" in the first entry.
- **CI fails when a Python test is skipped.** Found on 23 December, after the push of deploy 5: without the
  database tests the coverage was 66.29% (Python 3.14, on my Mac). That is above CI's floor of 55%, so a green
  coverage step no longer shows that the database tests ran. `docs/testing.md` still said it did, from the
  numbers of 19 November (46.88% without them).

**No path in `web/` makes Render build the API again.** Render builds for the eleven paths under `buildFilter`
in `render.yaml`. None of them is in `web/`, and nothing in `web/` is named like one of them. `.dockerignore`,
`Dockerfile` and `render.yaml` are not touched for the frontend, because a change to any of them is a deploy of
the API. One cost of that: `web/` is not in `.dockerignore`, so a `docker build` on my Mac now sends
`web/node_modules` along. CI's build has no such folder. `web/` goes into `.dockerignore` with the next deploy
of the API.

**The downloads,** with my yes. 105 packages, 209 MB on disk in `web/node_modules` after a clean install; git
ignores the folder. No install script was run and none is approved: `web/.npmrc` forbids them for every
install, in CI too. One package has such a script, `fsevents`. The Newsreader font package, 1.8 MB in a
temporary folder: two font files (22,480 and 23,624 bytes) and the licence are kept. Hind's two files were in
the repository already. Playwright's browser comes when stage 5 starts.

**Stage 1, the skeleton.** On the local branch `react-page`.

- `web/`: `package.json` with every version exact and its lockfile; Vite, TypeScript in strict mode, Biome; the
  colours, typefaces and sizes in one file, `src/styles/tokens.css`; the four font files, with their licences
  in `public/licences/`; a first component with the title and the opening sentence, both in today's words.
- 25 frontend tests. Every colour of text has at least 4.5 to 1 on cream and on paper, every mark and border at
  least 3 to 1, and sage and line are never the colour of text. The contrast numbers of the first entry are
  the ones the colour file gives: a changed colour fails the test.
- Motion is asked for, never assumed: a style file may move something only inside
  `@media (prefers-reduced-motion: no-preference)`, and a test holds every style file to that. So with reduced
  motion nothing moves. The usual way, switching motion off again with `!important`, was dropped for it.
- The size of the build is measured by `web/scripts/size.mjs` against the ceilings of the first entry. The
  skeleton: JavaScript 67,662 bytes gzipped, styles 930, fonts 78,932, the page 826; in all 148,350 bytes for a
  first visit. The JavaScript is React itself. So about 32 KB of the 100 KB are left for the page's own code.
- The source maps go out with the build. The built files are small and hard to read; with the maps, a
  browser's developer tools show the readable sources. That gives back a part of "view source".
- CI: a third job, `web`, in `.github/workflows/ci.yml`: lint and format, type check, tests, build, size
  limit. It deploys nothing. It runs for the first time when the branch reaches main.
- The rule against skipped tests is in `conftest.py`: where `PYTEST_NO_SKIPS` is set, a run in which any test
  was skipped fails and says why. CI sets it for the Python tests. `tests/test_no_skips.py`, 8 tests, holds
  the rule, that CI sets the variable, and that the database tests are the only tests that can be skipped. On
  my Mac, with Docker off and the variable set, the run is red (exit code 1); without it, green.
- `docs/testing.md` is corrected: the floor no longer shows whether the database tests ran, and the new rule
  does. The comment in the CI file that said the same is corrected too.
- One fault found on the way: the size script's first version failed in this folder, whose name has blanks
  in it (`%20` in the path). It reads its folder the right way now.

**The tests.** Python: 539 collected; without a database 491 passed and 48 were skipped (Docker was off); the
lint is clean. Frontend: 25 passed; lint, type check, build and size limit pass. The old page is untouched:
`build_page.py --check` says it is up to date, and all 37 frozen files match.

## 2026-12-24 (3) — the page's work goes to main stage by stage; its pictures are made with the Chrome on my Mac

**The work must not live on my Mac alone** (Vaibhav, 24 December). After each stage's commit it goes to GitHub
as well. It goes to main, and not to a branch of its own, because a push of these paths starts CI there and
nothing else:

- Render builds the API only for the eleven paths under `buildFilter` in `render.yaml`. Stage 1 changes 31
  paths. None of them is one of the eleven, read from the top of the repository, and none is even named like
  one. `tests/test_web_paths.py` holds that for every file in `web/` from now on.
- The hourly job, `.github/workflows/ingest.yml`, starts by its schedule or by hand, never by a push. It loads
  11 Python files of the repository and reads the three model files, its requirements and its own workflow
  file. Stage 1 changes none of them.
- `.github/workflows/ci.yml` starts on a push to main. None of its steps deploys, publishes or writes to the
  database: it runs the tests, builds the API's image without sending it anywhere, and now checks and builds
  the frontend.
- GitHub Pages serves `docs/` from main. `docs/index.html` does not change, so the live page stays what it is.

So on main the frontend job in CI runs from stage 1 on, on GitHub's machines. That is the first part of the
switch (entry (2)), in small pieces. A branch on GitHub would be as safe, but CI does not run for a branch.

The cost: an unfinished `web/` is on main. The README says so. "Also planned and not started: the live page
rebuilt as a React project" becomes "Also in work and not live: the live page rebuilt as a React project, in
`web/`", and its table of files names `web/`. The local branch `react-page` stays the place where a stage is
committed; main moves forward to it with each push, after a yes.

**The pictures** (Vaibhav, 24 December). The look in a real browser uses the Chrome that is on my Mac, started
by Playwright with an empty temporary profile and no window. Only for this project's own pages on this
computer: never with my own profile, and no other site. The script for it, `web/browser/look.mjs`, comes into
the repository with stage 2. It serves the built page here, answers its questions from the saved answers, and
refuses and reports a request to any other address. It worked on the first try, so no browser is downloaded,
for stage 5 either.

**The nine questions of the plan: all nine answers are agreed** (Vaibhav, 24 December). Newsreader with Hind;
two buttons for the stations; `?sensor_id=` in the address; no map; deploying by a workflow with my one
change in the Pages setting; CPCB's own words on each level stay out until I have seen the exact quotes; new
wording for the two sentences that stop being true, and the new sentences, come on a list; and the full
version of the page, with no cut.

**The six colours of India's scale are not CPCB's exact colours, and nothing calls them that** (Vaibhav, 24
December). CPCB's main site, cpcb.nic.in, could not be read on 24 December: a certificate error on its side.
Its document "About National Air Quality Index" (`airquality.cpcb.gov.in/ccr_docs/About_AQI.pdf`) could be
read. It shows the six levels as the coloured rows of a table: green, light green, yellow, orange, red and
dark red. It names no colour values, and exact ones could not be read out of the file. So the meter's six
colours are chosen to look like that table: `#00B050`, `#92D050`, `#FFFF00`, `#FF9900`, `#FF0000`, `#C00000`.
They are not called CPCB's exact colours on the page, in the code or in the README.

The same document gives the limits for PM2.5 as the page has them: 0 to 30, 31 to 60, 61 to 90, 91 to 120,
121 to 250, and 250 and more. Its footnote says they are for "2h-hourly average values", which can only be a
slip for 24-hourly: the text above it speaks of standards for "upto 24-hours". It calls the third level
"Moderately polluted". The page says "Moderate", as it always has; that is not changed here.

## 2026-12-24 (4) — the page, stage 2: the first screen is built; its look is not approved yet, so it goes to GitHub as a branch

**Stage 2, the first screen.** Built on the local branch `react-page`, from the service's real answers of 24
December, saved byte for byte in `web/fixtures/2026-12-24/`:

- the top: the title, the two stations as two buttons under the word "Station", the opening sentence, and the
  status line;
- the answer for one hour: when, the number, its level with India's scale drawn as a strip of six, the picture
  of the air, the range with ten dots, and when it was written down;
- what the page says when no forecast is on file for the hours ahead, and why;
- the record at a glance: live, or the test's numbers under their own name when nothing is checked yet.

**The look is not approved yet** (Vaibhav, 24 December). I have the pictures and have not said yes. Nothing
more is built on the page until I answer. The pictures are made by `web/browser/look.mjs` with the Chrome on
my Mac (entry (3)) and are not in git. For every picture the script also checks three things: no fault that
axe can find, nothing sticks out to the side, and the picture of the air draws as many specks as its words
say, none of them cut off.

**So stage 2 goes to GitHub as the branch `react-page`, and not to main** (Vaibhav, 24 December). The work
must not live on my Mac alone, and main takes a stage only after my yes to it. A push of this branch starts
nothing:

- `.github/workflows/ci.yml` starts on a push to main only (`branches: [main]`), on a pull request, or by
  hand. No pull request is opened for this branch. If one were, CI would run its tests and deploy nothing.
- `.github/workflows/ingest.yml` starts by its schedule or by hand, never by a push.
- `render.yaml` names no branch for the API. Render's documentation says that such a service follows the
  branch of its Blueprint, and that `autoDeployTrigger: commit` means a commit "to the service's linked
  branch". Every deploy so far came from main. And a commit builds the API only if it changes one of the
  eleven paths under `buildFilter`: stage 2 changes none of them (`tests/test_web_paths.py`). The file has no
  `previews`, so Render builds no preview either.
- GitHub Pages builds from main. GitHub lists three workflows for the repository, our two and its own for
  Pages, and all of the last 30 runs were for main.

What the files cannot show is what is set in Render's dashboard and in GitHub's settings. So it is checked
after the push as well: no run for the pushed commit, the API on the same commit, the live page unchanged.

**The words: three decisions** (Vaibhav, 24 December).

1. India's levels are defined for 24-hour averages, and the page puts single hours on them. Today's page says
   so in its footer. On the new page the same three sentences stand directly under the scale, in small text,
   word for word: "The names “Good” to “Severe” follow India's national scale for PM2.5. That scale is
   defined for 24-hour averages. Here it is applied to single hours, as a guide." They are on the page once,
   so not again in the footer. Where no scale is shown, because no forecast is ahead, they are not shown.
2. The picture of the air gets these words: "48 specks: one for each microgram of fine dust that the forecast
   expects in a cubic metre of air.", with the number of the hour that is shown. It is the number the page
   shows, the rounded forecast. Every speck is drawn. The first version stopped at 300, because more cannot
   be told apart. Above 300 the sentence would then have been untrue, so the stop is gone.
3. The third level stays "Moderate", as on today's page. CPCB's document calls it "Moderately polluted"
   (entry (3)).

**Waiting for my yes: the words for a forecast of 1 and of 0.** For 1: "1 speck: one for each microgram of
fine dust that the forecast expects in a cubic metre of air." For 0: "No specks: the forecast expects less
than one microgram of fine dust in a cubic metre of air." A forecast of 0 can happen: the hourly job never
writes a number below 0 (`predict` in `forecast.py`), and the page shows the rounded number. Both sentences
are in `web/src/text/drafts.json` until I say yes.

**How the words are held.** The page takes its fixed words from three files in `web/src/text/`:

- `fixed.json`: sentences of today's page. `tests/test_web.py` holds each of them to `page/template.html`,
  word for word, and the three sentences about 24-hour averages to today's paragraph as a whole.
- `approved.json`: new sentences with my yes. The same test file holds that this log quotes each of them.
- `drafts.json`: new sentences that wait for my yes.

The sentences that are built from numbers are in `sentences.ts`. Each is tested against today's page's words,
on the saved answers.

**The saved answers hold no measured value.** Every field of the eight files was looked at: 95 fields. They
are our forecasts, times, counts, names, and the record as averages. `tests/test_web.py` holds it: a saved
answer has only fields that were looked at, the newest reading is in it as a time and never as a number, and
every record is over no checked hour at all or over at least 24. Why the last rule: over a single checked
hour the record's average is that hour's own miss, and with the forecast the reading could be worked out.
That finding is about the service itself and gets an entry of its own.

**Seen in the made-up picture at 900, and not changed.** The strip of the scale ends at 500, because its last
level has no upper end. At 900 the dot stands at the right end of the strip, and the range, 673 to 1273, is
not drawn: all of it lies beyond the strip.

**The numbers of stage 2.** 93 frontend tests (25 after stage 1). 548 Python tests (541 before): the 7 of
`tests/test_web.py`. A first visit loads 155,836 bytes, compressed: JavaScript 73,284, styles 2,792,
typefaces 78,932, against limits of 100,000, 12,000 and 90,000.

## 2026-12-24 (5) — found: single readings can be worked out from what the service publishes; `/stats` stays as it is until the API's deploy in January

**Found on 24 December, while the saved answers were checked for measured values** (entry (4)). The service
publishes no reading. But from what it does publish, the reading of a single hour can be worked out. Nothing
in the service is changed now (Vaibhav, 24 December). This entry holds the finding, a proposal, and at its
end my decision of the same day.

**How it works.** `/stats` gives each record as a count of checked hours and averages over them: the average
miss (`mae`) and the average of forecast minus reading (`bias`), both rounded to two decimals (`service.py`,
`SCORE_COLUMNS` and `_r`). `/forecast` gives every forecast before its hour, with all its decimals.

1. *A record over one checked hour.* Its `bias` is that hour's forecast minus that hour's reading. Whoever
   saved the forecast the day before has the reading, to within 0.005 µg/m³. Every record passes through this
   once: a new station, a new tier, a new model version.
2. *Every later hour as well.* Someone who saves `/stats` every hour sees the count go from n to n + 1. Then
   (n + 1) times the new average, minus n times the old one, is the new hour's miss, and `last_scored` says
   which hour it was. With the saved forecast that gives the reading. The rounding blurs it by at most
   0.005 × (2n + 1) µg/m³: 0.245 at 24 hours, 0.835 at 83, 1.315 at 131, 6.065 at 606, 8.205 at 820. Tried
   with made-up numbers only: in 20,000 tries for each of these lengths the error stayed inside that bound.
   So a young record gives each new reading away almost exactly, and an old one roughly.

The other numbers of a record say more about the same hour: `coverage_80` whether the reading was inside the
range, and `persistence_mae` how far it was from the reading 24 hours earlier.

**Where the live records stand** (the answers saved on 24 December). Pashan: the main model 606 checked hours,
"day" 131, "short" 83, together 820. So a new hour of the "short" model can be worked out to within 0.835
µg/m³, and one of the main model to within 6.065. It has been so since the service has had `/stats`.
Transport Nagar-Nigdi: nothing is checked yet, so its record will begin at one hour.

**What today's page shows when few hours are checked.** With none: a sentence that says so, and the test's
numbers. From the first checked hour on it shows the live record: since when, how many hours, the average
miss against "same as now" with one decimal, and how many readings in 100 were inside the range. While fewer
than 168 hours are checked it adds: "This record is short: fewer than seven days of hours. A few bad hours
can move these numbers a lot." So with one checked hour the page itself shows that hour's miss, without its
sign. The bias is not on the page, today's or the new one: only `/stats` gives it. And with exactly one
checked hour the page writes "1 forecasts" and "1 hours".

**When Nigdi's first forecast can be checked** (asked on 24 December at 04:30 Indian time). Six forecasts are
written, all on 22 December, for 23 December from 08:00 to 13:00. No reading is on file for any of these six
hours. If the source still delivers one, the hourly job takes it, until 26 December: it reads back 72 hours.
The source has sent nothing for any of the 13 stations since 23 December, 16:00. A new forecast needs the
reading of its own hour and of 1, 2, 3, 6, 12, 24, 48, 144 and 168 hours before. With the hourly job's own
functions, on the hours that are on file, and a reading on file about 4 hours after its hour:

- the source comes back within the hour and delivers the hours it missed: the first new forecast is written
  about 07:00 on 24 December, for 25 December, 03:00, and is checked about 07:30 on 25 December;
- it comes back within the hour and the missed hours stay missing: checked about 19:30 on 25 December;
- it comes back a day later: about 19:30 on 25 December with the missed hours, about 05:30 on 28 December
  without them.

So not before the morning of 25 December.

**Proposal, not decided: the record moves in steps of 24 checked hours.** `/stats` gives every record over its
first 24, 48, 72 and so on checked hours, in the order of their hours, and never over a part of a step. A
record with fewer than 24 checked hours has no averages. The record of all tiers together is the sum of its
tiers' steps, so that the two cannot be set against each other. Then every change in a published average
comes from 24 hours at once. What can still be worked out from `/stats` is the average miss of those 24 hours,
and with the saved forecasts the average reading of those 24 hours: an average, as the record is. A bigger
step, 168 for a week, makes that coarser and the record older. It closes the two ways above, and not the
third one below.

What it costs: each record is up to 23 hours behind. The page needs words for the time between the first and
the 24th checked hour, when forecasts are checked and there is no record yet, and for a count that says 600
where 606 are checked. Those words come on a list. The change itself is small: one more step in the query of
`service.py`, and its tests. The hourly job and the tables are not touched.

Smaller, and not enough: averages only from 24 checked hours on. That closes the first way and leaves the
second open: at 24 hours a new reading is still found to within 0.245 µg/m³.

**Can it wait for the next deploy of the API?** Nothing breaks if it waits, and the readings themselves are
free to read at OpenAQ. What it weakens is our own rule: the service publishes no reading, but a reading can
be worked out from what it publishes. No deploy of the API is planned before the repair, which comes after the
report of 8 January. Until then every newly checked hour can be worked out, and Nigdi's first days almost
exactly. So the proposal is a small deploy of its own, soon after a yes, and not with the repair.

**A third way, through the forecasts themselves. No change to `/stats` closes it.** It was looked at because
the proposal says what can still be worked out. A forecast is a formula of readings, and the formula is
public: the model files are in the repository. So a run of forecasts can be worked backwards hour by hour,
with no reading in hand and without `/stats`. Tried with made-up readings and the real model files, from a
flat first guess, with a forecast for every hour:

- Pashan's "day" and "short" models gave the made-up readings back to within 0.04 and 0.12 µg/m³, on average
  over the fifth and sixth day;
- Pashan's main model did so slowly: 8.66 over the fifth and sixth day, 3.37 over the tenth and eleventh,
  0.38 over the last ten of 40 days;
- with the forecasts rounded to whole numbers the same three ended at 0.66, 0.60 and 0.97, so rounding does
  not close it;
- for Nigdi's model the way hour by hour fails: its error grows. A fit over all hours at once had a usual
  error of 3.7 and a worst of 17.2, where the made-up readings moved by 28.1 around their mean.

Real runs have hours without a forecast, and each of them sets the working back. But this is in the nature of
publishing every forecast together with its model, and it is written here so that our rule is not taken for
more than it is: the service publishes no reading, and its forecasts and its averages still carry them. What
follows from it is not decided. It makes the open question to OpenAQ, under which licence these readings
stand, more important than it was.

All numbers of this entry that are not from the service come from trials with made-up numbers. Their three
small scripts are not in the repository and are not published. They are on my Mac, beside the repository, in
`../pune-aqi-backups/trial_scripts_2026-12-24/`, together with the two read-only scripts that gave the times
for Nigdi.

**Decided: `/stats` stays as it is until the API's deploy in January** (Vaibhav, 24 December). No steps of 24
now. My reasons:

- the third way shows that no change to `/stats` closes this fully;
- the readings are public at the source;
- I want no deploy of the API in the middle of the work on the page.

It is noted in `CLAUDE.md` under what waits. In the new page instead, a record's numbers are shown only from
24 checked hours on, and below that the page says only how many are checked so far (entry (6)).

What this leaves as it is, until the switch to the new page: the live page is today's page. It shows a record
from its first checked hour on, and for exactly one hour it writes "1 forecasts" and "1 hours". And the
reason for our rule is that OpenAQ names no licence for these stations. That question is still to be put to
OpenAQ.

## 2026-12-24 (6) — the look is approved; a record's numbers only from 24 checked hours on; no level's name without the three sentences

**The look: yes** (Vaibhav, 24 December). I looked at the pictures of stage 2: Pashan on a desktop and on a
phone, Nigdi with no forecast ahead, and the made-up ones. The rest of the page is built in this look. Main
does not move yet: the work stays on the branch `react-page` on GitHub until I have read entry (5).

**The words for a forecast of 1 and of 0: yes** (Vaibhav, 24 December), as entry (4) has them: "1 speck: one
for each microgram of fine dust that the forecast expects in a cubic metre of air." and "No specks: the
forecast expects less than one microgram of fine dust in a cubic metre of air." They are in
`web/src/text/approved.json` now.

**The new page shows a record's numbers only from 24 checked hours on** (Vaibhav, 24 December). This is what
the page does about the finding of entry (5), since `/stats` stays as it is. Below 24 the page says only how
many forecasts are checked so far, and shows the test's numbers under their own name, as it does when nothing
is checked. Over one checked hour the average miss is that hour's own miss. The same holds for every record
the page shows, so also for each smaller model's row when that part is built.

- The sentence for it is new and waits for my yes: "5 forecasts have been checked so far. The record is shown
  when 24 are checked." For one: "1 forecast has been checked so far." For a station with smaller models:
  "5 forecasts of the main model have been checked so far." It is in `web/src/text/drafts.json`.
- On the list of rewordings, and waiting for my yes: "1 forecast" and "1 hour", where today's page writes
  "1 forecasts" and "1 hours". The list is `web/src/text/changes.json`: today's words, the new words, where,
  and the day of my yes. What is removed from today's page goes on the same list.

**A rule for every state of the page: wherever the name of a level is shown, the three sentences about 24-hour
averages are shown too** (Vaibhav, 24 December). It is held three times. After every test that draws the whole
page, the page is asked this rule, whatever state the test left it in. A test file of its own,
`web/src/rules.test.tsx`, asks it state by state: every hour of the real forecast, a made-up forecast in each
of the six levels, no hour ahead, no answer. And the browser script asks it of every picture. Tried by taking
the sentences out of the page on purpose: 12 tests failed, 7 of them tests that never speak of the rule.

**The pictures stay out of git** (Vaibhav, 24 December). A script makes them and they change at every stage.
`web/browser/pictures/` has been in `.gitignore` since stage 1, and git holds only the script.

**The three trial scripts of entry (5) stay out of the repository** (Vaibhav, 24 December). Where they are is
written in entry (5).

## 2026-12-24 (7) — the page, stage 3: the data and the words; today's page is the judge of the new one's words

**Stage 3, the data and the words.** Nothing new is to be seen on the page. This stage is what the rest of the
page is built from in stage 4.

**The words.** Every fixed sentence of today's page is now in `web/src/text/fixed.json`: 83 of them, each cut
out of `page/template.html` by a program and not typed. Every sentence that today's script builds from the
service's numbers is in `web/src/text/sentences.ts`. That they are the same words is held three ways:

- `tests/test_web_text.py` lists every piece of text of today's page, 67 written in it and 115 that its script
  puts together, and holds that each is in the new project in the same words, or on the list in
  `changes.json`. `python tests/test_web_text.py` prints the list.
- `tests/test_web.py` holds the other direction: a fixed sentence of the new page is on today's page.
- Today's page is the judge. `web/src/text/same-words.test.ts` runs today's page, `docs/index.html`, the file
  that is live, on a set of answers, and compares every sentence it writes with the new project's sentence for
  the same answers: both stations as they were on 24 December, every hour of the forecast, hours without a
  forecast, hours of the smaller models, every state of the job, answers that did not arrive, the saved copy,
  no answer at all. On the first run 11 of the 12 sets were the same, letter for letter. The twelfth differed
  where it is meant to: in the saved copy of 28 November the "day" model had 18 checked hours, and the new page
  shows no numbers below 24 (entry (6)). The test names that one difference.

The two tests that need today's page go when today's page goes. The sentences written out in
`web/src/text/sentences.test.ts` stay.

**The fixed numbers** of the new page's text are held to their sources as today's page's are
(`tests/test_web_text.py`, after `tests/test_page.py`): rule W's report, rule S's results and the audit,
`dataset.py`, Nigdi's model file, `results/early_hours.txt`.

**The data.**

- The hours ahead (`web/src/logic/hours.ts`): every hour from the first after the moment of asking to the last
  with a forecast, with its forecast or without, and the hours without one as runs.
- The record (`web/src/logic/record.ts`): the main model live and in the test, each size of the model, the
  numbers only from 24 checked hours on, "short" below seven days of hours.
- The check of an answer's shape (`web/src/api/shape.ts`). The page checks an answer before it draws. A
  forecast in a wrong shape is no answer, and the page says "The service did not answer." A record or a status
  in a wrong shape is left out, as when it does not arrive.
- The types of the answers are held three ways, as planned: TypeScript compiles every real saved answer against
  them; the page checks the shape; and a database test asks the API itself, on a local database of made-up rows
  in the state of that night, and compares every part of each saved answer and its kind of value with the
  API's (`tests/test_db_integration.py`). Tried by breaking a saved answer on purpose, twice: the test failed
  both times and named the part. With it there are 49 database tests, and the README says 49.
- On my Mac `npm run dev` now feeds the page with the saved answers, so it needs no internet and does not wake
  the service. They never travel in the built page: `npm run size` checks that.

**On the list of rewordings, new with this stage, waiting for my yes** (`web/src/text/changes.json`):

- "A small service reads the database and answers three questions." becomes "A small service reads the
  database and answers four questions.": the new page also asks which stations are served.
- "One file, no libraries.", after "Built by Vaibhav Panchal.", becomes "A React project in TypeScript.": the
  new page is no longer one file.
- "1 times" becomes "1 time", where the page says how often the job ran in the last 24 hours.

Still to come on the list, with stage 4: words for a station that the service refuses.

**Found, and not changed: a test of the launch fails in the last three minutes of every hour.**
`test_the_healthcheck_says_when_the_readings_of_a_one_tier_models_station_are_old`, in
`tests/test_db_integration.py`, was written with the launch on 23 December. Its newest reading is made 8 whole
hours before the hour the test runs in. So the reading's age is 8 hours plus the minutes of that hour, and from
minute 57 on the health check writes it as "9.0", where the test looks for "8.". It failed three times in the
last minutes before midnight UTC on 23 December, the last time at 23:59:52, and passed at 00:00:06, on the same
code. The health check is right; the test is not. CI runs this test too, so a run that reaches it in those
three minutes fails for no reason: three minutes in sixty. A change to a test needs my yes, so it is not
changed here.

**The numbers of stage 3.** 152 frontend tests (106 before). 563 Python tests (549 before): the 13 of
`tests/test_web_text.py` and one more database test. A first visit loads 159,253 bytes, compressed:
JavaScript 76,703, styles 2,792, typefaces 78,932, against limits of 100,000, 12,000 and 90,000.

The database tests ran on my Mac for this stage, on the local Postgres in Docker, with CI's rule that nothing
may be skipped. Its image was on the Mac already; nothing was downloaded.

## 2026-12-24 (8) — the test that read the minute is repaired; the new sentence and five rewordings are approved; the branch goes to main; stage 4 begins

**The test that depended on the minute is repaired** (Vaibhav, 24 December: yes). The test of entry (7) now
accepts an age from 8.0 to 9.0 hours, which is what its own readings give at any minute of the hour. Shown
inside the three minutes: at 12:57:25 UTC the test as it was failed, and at 12:57:30 the repaired one passed.
Then all 563 Python tests passed between 12:57 and 12:59:48 UTC.

**Looked once for other tests that read the clock in the same way.** Three Python test files read the clock.
`tests/test_api.py` reads it once, to make its made-up answers. `tests/test_weather_live_check.py` checks only
that a time lies between two readings of the clock. `tests/test_db_integration.py` makes its times in two
ways: so many whole hours before the hour the test runs in (`ago`, on 56 lines), or so many hours before this
second (`now() - timedelta`, on 8 lines). Four places check an age. Three of them make their reading to the
second, so its age is the same at every minute. Only the repaired test made its reading on the whole hour and
then looked for its age as a number. The other uses of the whole hour feed counts of hours and the question
whether an hour is ahead or past, and those do not move within an hour: a window of 24 hours always holds 24
whole hours. The runs agree: every Python test passed in minutes 57 to 59 and in minutes 0 to 3. The frontend's
code does not read the clock, and its browser script sets the browser's clock.

What is left, and not changed: a database test that is running at the very second an hour turns. It fixes
"this hour" when it starts, and the database's clock moves on. The 49 database tests take about 7 seconds, so
this can happen in about 7 seconds of an hour. It has not been seen.

**The new sentence: yes, with its second sentence, in all three forms** (Vaibhav, 24 December). "5 forecasts
have been checked so far. The record is shown when 24 are checked." For one: "1 forecast has been checked so
far." For a station with smaller models: "5 forecasts of the main model have been checked so far." They are in
`web/src/text/approved.json` now.

**The five rewordings: yes, all five** (Vaibhav, 24 December). "1 forecast", "1 hour" and "1 time", where
today's page writes "1 forecasts", "1 hours" and "1 times". "A small service reads the database and answers
four questions." And "A React project in TypeScript.", after "Built by Vaibhav Panchal.". `changes.json` has
the day of the yes with each. Nothing waits in `web/src/text/drafts.json` now.

**Entry (5): I have read it, and changed one sentence before it reached main.** It said: "What is broken is our
own rule, that the service publishes no reading." That is too strong, because the service still publishes no
reading. It now says: "What it weakens is our own rule: the service publishes no reading, but a reading can be
worked out from what it publishes." The entry was on the branch `react-page` only, and the last paragraph of
its decision stays.

**The branch goes to main** (Vaibhav, 24 December: yes for that push). Stages 2 and 3 and the answers of
today reach main together, after two checks: no path that differs between main and the branch is one of
Render's eleven paths or a file the hourly job loads; and every test passes on exactly the committed files,
the database tests among them. The live page stays today's page: `docs/index.html` does not change.

**Stage 4, the rest of the page: yes, with four rules** (Vaibhav, 24 December).

1. The timeline "written, then checked" shows times only, never a measured value.
2. Every new sentence, the plain words on tap among them, comes on the list for my yes.
3. Links to the documents (the decisions, the API, the runbook) point to the repository on GitHub, not to
   files beside the page. After the switch, Pages will no longer serve `docs/`.
4. At the end, pictures of the whole page open on my screen: desktop and phone, both stations, and the two or
   three states I should see.

Stage 4 goes to the branch `react-page`. Main does not move for it until I have seen it.

## 2026-12-24 (9) — the page, stage 4: the rest of the page is built; it goes to the branch, and main waits until I have seen it

**Stage 4, the rest of the page.** Under the answer the page now has four parts and the credits, in today's
words:

- **The hours ahead.** A title that says how many hours have a forecast, the chart (the forecast as a line, its
  range as a shade, India's levels named at the side, the night shaded), the sentence that names the hours
  without a forecast and says why, and the same hours as a table that folds away. Moving along the chart, or
  the arrow keys, picks an hour, and the answer above changes with it. Under the drawing lies a slider of the
  browser's own, so the keys and a screen reader work as they do on any slider.
- **How it has done so far.** The live record next to the test's, as two bars and as readings in 100, today's
  notes, the line "written, then checked", and the same record for each size of the model, folded away.
- **Where it loses.** What the model does not know and where it lost in the test. The weather test, the other
  stations and, for Nigdi, "This station's forecast" fold away. The title of the first two is a sentence out of
  the folded text itself: "So the weather is not used." and "One passed: Transport Nagar-Nigdi."
- **How it runs.** The five steps, the facts, the links, when the answers are from, and "Ask again".
- **The credits.** Where the readings come from, who built the page, the typefaces with their licences. The
  three sentences about 24-hour averages are not here: they stand once, under the scale.

**Every state of today's page is there:** asking; "Waking the service." with its count after three seconds;
no answer, with "Try again" and "Show a saved copy"; given up after 75 seconds; the saved copy with its line at
the top and `?saved` in the address; no forecast ahead; nothing checked yet; a short record; a record that did
not arrive; late readings; a stopped job; a change of station, after which nothing of the station before stays.
Asking again keeps the picked hour and what is on the page, and says so if no answer comes.

**The four rules of entry (8), and how each is held.**

1. *The timeline shows times only.* A test draws it for every hour of the real forecast, takes its three times
   away, and no digit may be left. It has no forecast, no range and no measured value.
2. *Every new sentence is on the list.* The list is below. `web/src/text/all-words.test.tsx` draws the page in
   each of its states and holds that every fixed, every approved and every waiting sentence is found in one.
3. *Links to the documents point into the repository on GitHub.* A test holds that every link on the page
   leads to the service, to the repository on GitHub, or to one of the two licence files that are packed in
   with the page, and that no link ends in `.md` beside the page.
4. *Pictures of the whole page* are made by `web/browser/look.mjs`: both stations on a desktop and on a phone,
   the page at 320 pixels with every fold open, and the states "hours without a forecast", "no answer" and
   "saved copy".

**New sentences, waiting for my yes** (`web/src/text/drafts.json`).

- The line "written, then checked": its title "Written, then checked", and its points "The reading it starts from",
  "The hour it is for" and "Checked when the reading for that hour arrives". The second point is today's "Written down".
- Plain words on tap, each a question with its answer:
  "What is PM2.5?" "PM2.5 is the dust in the air whose grains are 2.5 thousandths of a millimetre across or smaller. It is far too fine to see."
  "What is µg/m³?" "A microgram is a millionth of a gram. µg/m³ says how many micrograms of this dust are in one cubic metre of air."
  "What is the range?" "A forecast is one number, and it will be a little off. The range says how far: the real reading should fall inside it eight times in ten."
  "What is “same as now”?" "It is the simplest guess there is. A forecast is worth something only when it misses by less than this guess does."
  "What is the average miss?" "How far the forecasts were from the real readings, on average over all checked hours. Too high and too low count the same."
- Three links to the documents in the repository: "The log of decisions", "The service, described", "The runbook".
- The credits: "The typefaces are Hind and Newsreader, used under the SIL Open Font License." with the links "Hind's licence" and "Newsreader's licence".
- For a station that the service does not serve: "The service has no forecast for this station."

**Removed, waiting for my yes** (`web/src/text/changes.json`): "The hours ahead". Today it stands over the chart
only while the page waits or has no hour ahead. The new page draws no chart then, and over a chart the title
says how many hours it shows.

**The saved copy** is now Pashan's three answers of 24 December, the same files the tests use. Today's page
carries a copy of 28 November inside itself. The new page loads its copy only when a visitor asks for it: a
first visit does not carry it, and `npm run size` checks that.

**Built this way, for me to look at.** The record stands on the page twice: one row at a glance under the
answer, as in the look I approved, and in full in its own part. With no hour ahead the part "the hours ahead"
is not drawn. While the page has no answers, it shows the answer's place and the credits, and no other part.

**Found by the picture at 320 pixels:** a table that scrolls sideways on so narrow a screen could not be
reached by keyboard. Both tables can now take the focus, each named by the title it folds under.

**Two older tests of the page were made exact.** The whole page shows the number of the picked hour three
times (the answer, the chart, the table) and has more than one line for a screen reader. The two tests now
say which element they mean. What they check is unchanged.

**The numbers of stage 4.** 196 frontend tests (152 before). 563 Python tests, as before. A first visit loads
168,003 bytes, compressed: JavaScript 84,175, styles 4,067, typefaces 78,932, against limits of 100,000,
12,000 and 90,000. The saved copy is 2,661 bytes more, when it is asked for.

## 2026-12-25 — the whole page is approved and goes to main; every new sentence has its yes; the gap at the source of 23 and 24 December

**The whole page: yes** (Vaibhav, 24 December, late evening). I looked at the pictures of stage 4. It goes to
main, after the same two checks as before.

**The list of stage 4: yes to all of it, with two changes to the plain words** (Vaibhav, 24 December).

- The range. "It will be a little off" said too little. Now: "A forecast is one number, and it is rarely exactly
  right. The range says how far off it may be: the real reading should fall inside it eight times in ten."
- "Same as now". The first words did not say what the guess is. I asked for a check against the code and
  against today's page, and for today's words if today's page already says it. It does, in the key over the
  bars: "“same as now”: the reading from 24 hours earlier, repeated". And the code agrees: the service compares
  each reading with the reading at the hour the forecast started from, 24 hours before (`service.py`, `SCORED`
  and `SCORE_COLUMNS`). So the plain words are: "It is the simplest guess there is: the reading from 24 hours
  earlier, repeated. A forecast is worth something only when it misses by less than this guess does."
- The removal of "The hours ahead": yes.

All 21 new sentences of entry (9) are in `web/src/text/approved.json` now, these two in their new words.
Nothing waits in `drafts.json`.

**The gap at the source is noted in `docs/data_quality.md`** (Vaibhav, 24 December: yes). First it was shown
that the gap is at the source and not in our job. Asked once on 24 December at 22:57 Indian time, read only,
OpenAQ answered without an error for Pashan and for Transport Nagar-Nigdi, and its newest hour was the same as
ours: 23 December, 16:00. Not an error: nothing new. Our job had run 28 times in the 24 hours before, each
time without an error and with no new row. I had asked for the note "with its start and still going on". By
the time it was written, on 25 December at 08:52, the readings were back. So the note gives the start and the
end: no reading from any of the 13 stations for 28 hours, from 17:00 on 23 December to 20:00 on 24 December,
and those hours were not delivered later.

**The turn of an hour is a known limit of the database tests** and is written in `docs/testing.md` now: about
7 seconds in an hour, not seen so far, and a run that fails this way passes when it is run again.

**The saved copy is saved again before the switch** (Vaibhav, 24 December). The saved answers are from 24
December at 00:54, a night when the readings were late: the copy itself says so in its status line. When the
source is back and a day is normal, new answers are saved, for the tests and for the saved copy. On 25
December at 08:52 the source was back and the day was not normal yet: Pashan had 7 hours ahead where a normal
day has about 20, and Nigdi had no forecast.

**Stage 5: yes** (Vaibhav, 24 December): the real browser, the size and the documents, on the branch
`react-page`. The switch is not started.

## 2026-12-25 (2) — the page, stage 5: the walk in a real browser, the final size limits, the documents; and what the switch needs, in order

Stage 5 is built, on the branch `react-page`. Nothing is deployed, and the switch is not started. No sentence
on the page changed, and nothing was downloaded.

**The walk in a real browser** (`web/browser/walk.mjs`, `npm run walk`). The pictures of `look.mjs` show how
the page looks. The walk does what a visitor does, on the built page, in the Chrome that is on my Mac, with an
empty temporary profile and no window. It makes 27 checks and prints a line for each:

- The keyboard alone. The Tab key reaches 23 controls, in the page's order. Each shows where the focus is, and
  none shows that mark without the focus. The arrow keys change the station. On the chart the arrow keys, Home
  and End pick an hour, and the answer above changes with it. Enter opens a part that folds away, and asks
  again.
- Motion. Nothing on the page moves: for a visitor who asked their device for less motion, and for anyone else.
- The states. No answer, and "Try again". The saved copy, and the way back to the live service. `?saved` in
  the address. A slow service: "Asking the service." first, "Waking the service." after three seconds. A
  station that the service refuses. Asking again with no answer.
- A phone, 360 pixels wide. A tap on the chart picks an hour, a tap on a station changes the station, and
  nothing sticks out to the side.
- The page asked no address but its own and the service's, and the browser's console stayed empty.

All 27 pass. The walk found no fault on the page. Two of the walk's own checks were wrong at first: one looked
before the page was live again, and one tapped at a place that was not on the phone's screen. Both were
corrected in the script. The page was not changed for them.

What this does not show: the walk and the look run in one browser, Chrome, and only on my Mac. They are not in
CI. Firefox and Safari are not tested.

**Every state can be opened on my Mac.** `npm run dev` shows the page from the saved answers. A word in the
address now opens a state that the saved answers do not have: `?state=no-answer`, `?state=slow`,
`?state=refused`, `?state=holes` and `?state=checked-5` (`web/README.md` has the table). The last two show
made-up numbers. The made-up answers are in one file, `web/src/made-up.ts`, for the tests and for
development. They are not in the built page: its JavaScript weighed 84,219 bytes before this file and weighs
84,219 bytes with it, and the size script still finds no saved answer in a first visit.

**The final size limits.** The plan's ceilings were 100,000 bytes of JavaScript, 12,000 of styles and 90,000
of typefaces. Now that the whole page is built, the limits are what it weighs plus a tenth, rounded up to the
next hundred, and never above the ceilings:

| What       | The build, bytes | The limit, bytes |
| ---------- | ---------------- | ---------------- |
| JavaScript | 84,219           | 92,700           |
| Styles     | 4,067            | 4,500            |
| Typefaces  | 78,932           | 86,900           |

A build that grows past a limit fails CI. A first visit loads 168,045 bytes in all. The size script now also
prints today's page, counted the same way: 71,305 bytes, as one file with its script, its typefaces and its
saved copy. So the new page is the heavier one, by 96,740 bytes on a first visit. The README has to say this
when the new page goes live.

**The tests.** The frontend has 197 tests, one more than after stage 4: the states in development. The Python
tests are unchanged.

**What the switch needs from me, in this order.** It is not started. Each point waits for my yes.

1. My look at stage 5, and my yes. Then main moves forward to `react-page`. That push deploys nothing: it
   changes `web/`, documents and `CLAUDE.md`.
2. A normal day at the source. Then the saved answers are saved again: the files in `web/fixtures/`, and with
   them the saved copy. The tests that name an hour or a count of the saved night change with them, and I see
   each change. A commit of its own.
3. My yes to a list of three things, before anything is built:
   - The deploy workflow, `.github/workflows/pages.yml`. It uses three actions of GitHub's own. GitHub's
     documentation shows them as `actions/configure-pages@v5`, `actions/upload-pages-artifact@v4` and
     `actions/deploy-pages@v4`. The deploy job needs the permissions `pages: write` and `id-token: write` and
     names the environment `github-pages`. The actions run on GitHub's machines, free for a public repository.
     They are new dependencies, so they need my yes.
   - The README's new words: the page is a React project and it is live, and where the new page loses: it is
     heavier.
   - The test in `tests/test_readme.py` that today holds that `pages.yml` does not exist. It changes because
     the fact changes, and I see the change before it is made.
4. My one click, then the push, in that order. The click: the repository's Settings, Pages, "Build and
   deployment", Source: "GitHub Actions". Then I say that it is done, and the commit with `pages.yml` is pushed
   to main and starts the first deploy. Why in this order: GitHub's documentation, read on 25 December, does
   not say what a deploy workflow does while the Source is still "Deploy from a branch". It also does not say
   what Pages serves between my click and the first deploy. So a gap of a few minutes stays possible, as the
   first entry of 24 December says.
5. The check, as at the launch: the deploy workflow green, CI green, both stations in Chrome at the live
   address, the links, no console messages, the API at the same commit, the next hourly run green.
6. If something is wrong, the way back is my click: the same place, "Deploy from a branch", `main`, `/docs`,
   Save. The old page is still in the repository. GitHub's documentation does not say whether the old page
   then comes back at once. It does say that a push to the source branch publishes the folder.
7. Only when the new page is proven: the old page's files are removed, in a commit of their own. One decision
   comes with it. The new project's tests use today's page as the judge of its words
   (`web/src/text/same-words.test.ts`, `tests/test_web_text.py`). Without the old page they have no judge, so
   I decide then what holds the words afterwards.

The decision on `/stats` and the tag v2.0 are not part of the switch. They wait for January, as before.

## 2026-12-25 (3) — my answers on stage 5: the Nigdi finding is noted and the window of rule L stays; the switch comes before the new saved copy; `?state=` does nothing on the built page; stage 5 goes to main

**The Nigdi finding is noted, and the window of the report stays as it is** (Vaibhav, 25 December). The gap at
the source of 23 and 24 December is felt again later: a model's full size reads the readings of 24 and 48
hours before, and of 6 and 7 days before. Nigdi's model has the full size alone. Worked out with made-up
readings and the project's own feature code, the gap alone leaves Nigdi without a forecast for 128 of the 336
hours of the report: 24 December 17:00 to 27 December 20:00, and 30 December 17:00 to 1 January 20:00. Seen on
25 December: Nigdi has no forecast for any hour of the 14 days yet, also not for the first 17, so it can have
one for at most 191 of the 336 hours. The table is in `docs/data_quality.md`, marked as worked out and not
seen. The script is a trial script and stays outside the repository.

The window of the report of 8 January stays as it is: the hours from 24 December 00:00 to 6 January 23:00.
Nothing is moved and nothing is added because of the gap. The report says Nigdi's live numbers, whatever they
are (2026-12-21 (5)). On 8 January it also compares what was worked out here with what happened.

**The switch comes before the new saved copy** (Vaibhav, 25 December). I change my order of 24 December. We do
not wait for a normal day at the source. The switch comes first, with the saved copy of 24 December. That copy
says in its own status line that the readings were late that night. The answers are saved again on about 28
December, as a small deploy of its own. `CLAUDE.md` notes it under what waits.

**On the built page, `?state=` does nothing.** The states of development show made-up numbers, so they must
never be reachable on the live page. Three things show that they are not:

- The code. The page reaches for the file that knows the states only when it is built for development. A
  build for the live page drops that branch.
- The build. No script of the build holds a word of the states, and no source map names `saved-dev.ts` or
  `made-up.ts`. `npm run size` checks this now, and it runs in CI: a build that held them would fail there.
- The real browser. The walk opens the built page with each of the five words in the address, for both
  stations. Each time it is the same page as without the word: the same words on it, the same four questions
  to the service, and as fast. That makes six more checks, 33 in all. The same comparison against the
  development page on my Mac finds another page for all five words, so the check can fail.

**Stage 5 goes to main** (Vaibhav, 25 December), with these three points, checked as before: no changed path
is one of Render's eleven or a file the hourly job loads, and every test passes on exactly the committed
files. The live page stays today's page.

## 2026-12-25 (4) — the second part of the switch is prepared on the branch: CI's last job deploys the page; the README's new words; the changed test

This is prepared on the branch `react-page` alone. Main does not have it, so nothing is deployed. I click
only after I have read the workflow, the README's words and the order below.

**My two rules for the workflow** (Vaibhav, 25 December).

1. The page is deployed only if every test of CI passed on that same commit. The Python tests too, because
   they hold the page's numbers.
2. Only GitHub's own actions, with their versions named, and no more rights than Pages needs.

**The deploy is the last job of CI, not a workflow of its own.** Entry (2) planned a file `pages.yml`. Rule 1
decided against it. Two ways were looked at, with GitHub's documentation read on 25 December:

- A workflow of its own that starts when a run of CI ends, and goes on if that run's conclusion is
  "success". The documentation shows this pattern. But the pages read do not say what the conclusion of a
  whole run is when one of its jobs failed or was skipped, and such a workflow starts on the newest commit of
  main, so it would have to fetch the tested commit itself.
- The deploy as a job of CI that names every other job under `needs`. The documentation says: "If a job fails
  or is skipped, all jobs that need it are skipped". One run is one commit. This is chosen.

What is given up: CI's file now holds a job that may write to Pages, and a mistake in the deploy job is a
mistake in CI's file.

**How rule 1 is kept.**

- The job `deploy` has `needs: [tests, image, web]`. These are all the other jobs: the Python tests on 3.12
  and 3.14 with the database, the build of the API's image, and the frontend's five checks. GitHub skips
  `deploy` when one of them has failed or was skipped.
- No Python test can be left out: in CI a run with a skipped test fails (`PYTEST_NO_SKIPS`).
- Nothing in the workflow lets a job go on, or count as passed, after a failure: no `always()`, no
  `continue-on-error`.
- The same commit: all jobs of one run work on the commit of that run. The deploy job checks out nothing and
  builds nothing. It hands Pages the build that the `web` job of its own run kept, after that job's size check.
- The condition is written out: the step that keeps the build and the deploy job both have
  `if: success() && github.ref == 'refs/heads/main'`. So nothing rests on a default: what came before has
  passed, and the branch is main. A pull request never has this name.

**How rule 2 is kept.**

- The actions: `actions/checkout@v5`, `actions/setup-python@v6` and `actions/setup-node@v7`, which CI used
  before, and two new ones, `actions/upload-pages-artifact@v5` and `actions/deploy-pages@v5`. On 25 December
  both new ones stood at v5.0.1. They run on GitHub's machines and cost nothing for a public repository.
  `actions/configure-pages`, which entry (2) named, is not needed and not used.
- The rights: every job may read the repository, as before. The deploy job alone has `pages: write` and
  `id-token: write`. GitHub's documentation and the action's README name these two as the least a deploy
  needs. The release note of `deploy-pages` v4.0.0 names a third, `actions: read`. The action's code of today
  finds the build through the run's own artifact service and not through that right, so it is not given. If
  the first deploy fails with "Resource not accessible", this is the first place to look.

**Held by tests, because it cannot be tried.** The deploy job has never run: its first run is the switch.
`tests/test_deploy_page.py` reads the workflow file and holds each point above, in seven tests. Eight copies
of the workflow, each broken in one way, were each caught: `web` taken out of `needs`; `continue-on-error`
on the Python tests; the deploy job for every branch; the deploy job with `always()`; every job allowed to
write; an action that is not GitHub's own; the size check taken out before the build is kept; a second
workflow that can deploy. The
Python tests are 571 now.

**The README's new words** (they are true from the switch on):

- "How it works", point 5: "The page is a React project in `web/`, served by GitHub Pages as plain files.
  The reader's browser asks the API its four questions, and the page draws the answers."
- "A page with no server": "The live page is a React and TypeScript project in `web/`, built by Vite into
  plain files that GitHub Pages serves. It asks no address but the API: its typefaces are files of its own."
- New, where the page loses: "The new page is heavier than the old one. A first visit loads 168,045 bytes,
  counted as a browser receives them: 84,219 of JavaScript and 78,932 of typefaces among them. The old page
  was one hand-written file of 71,305 bytes." The numbers are in `results/page_size_2026-12-25.txt`, which
  the size script wrote (`npm run size -- --write`), and a test holds the README to that file.
- New: "The page is deployed by CI, and only when every job has passed."
- "CI on every code push" now also names the frontend's checks.
- Taken out of what is not built: "Words of its own for a refused station". The new page has them: "The
  service has no forecast for this station." It also lists only the stations the service names.
- What waits: the saved copy of 24 December is to be saved again; and "The old page, one hand-written file
  built from `page/` into `docs/index.html`, is still in the repository as the way back. It is removed when
  the new page is proven."
- "What is where": `web/` is the live page; `page/`, `build_page.py` and `docs/index.html` are "The old page,
  kept as the way back".

**The changed test.** `test_what_the_readme_calls_not_built_is_not_built` in `tests/test_readme.py` held
that the new page was in work and that `pages.yml` did not exist. The facts change with the switch, so it now
holds: the approved sentence for a refused station exists and the README no longer calls it not built; CI's
file has the deploy; the old page's files are still there; and the README's new words for both. It was not
changed to make it pass: the old test would fail on the new facts, and that is why it is replaced.

**The order of the switch.** It replaces points 2 to 7 of entry (2). The saved copy comes after the switch
(entry (3)).

1. I read the workflow, the README's words and this order, and say yes.
2. My click, first: the repository's Settings, Pages, "Build and deployment", Source: "GitHub Actions". Until
   the next step the live page should stay as it is, but GitHub's documentation does not say so.
3. I say that it is done. Then main moves forward to `react-page`, checked as always: the changed paths, and
   every test on exactly the committed files. Then the push of main, with my yes for that push.
4. CI runs on that commit, about four minutes. If every job passes, the deploy job runs, and the new page is
   live. If a job fails, nothing is deployed.
5. The check, as at the launch: CI's five jobs, both stations in Chrome at the live address, the links, no
   console messages, the API at the same commit, the next hourly run green.
6. If something is wrong, the way back: my click back ("Deploy from a branch", `main`, `/docs`, Save), then a
   new commit that takes the deploy job out and puts the README's words back.
7. Afterwards, each with my yes: the saved answers again on about 28 December, as a small deploy of its own;
   and, when the new page is proven, the removal of the old page's files, with my decision on what holds the
   words when today's page is no longer there as the judge.

The click must come before the push. GitHub's documentation does not say what the deploy job does while the
Source is still "Deploy from a branch".

## 2026-12-25 (5) — yes to the workflow, the README's words and the order; before the switch: on main a newer run never cancels a run that is going

**Yes to all three** (Vaibhav, 25 December): the workflow, the README's new words and the order of the switch
of entry (4). And yes to the deploy as the last job of CI, not a workflow of its own.

**One change before the switch: on main, runs wait for each other.** CI had `cancel-in-progress: true` for
every branch: a newer run cancelled the older run of the same branch. Since entry (4) a run on main can be in
the middle of a deploy, and a newer run must never cancel that. Now the line is
`cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}`. On main it is false, so nothing is cancelled and
the newer run waits. On a pull request it stays true: nothing is deployed there.

What GitHub's documentation says, read on 25 December:

- "When a concurrent job or workflow is queued, if another job or workflow using the same concurrency group in
  the repository is in progress, the queued job or workflow will be `pending`."
- "To also cancel any currently running job or workflow in the same concurrency group, specify
  `cancel-in-progress: true`." So a run that is going is cancelled only where that is given. The
  documentation does not say in so many words that it then runs to its end.
- The line may be an expression. The documentation's own example keeps the runs of one kind of branch from
  being cancelled in the same way.
- "By default, any existing `pending` job or workflow in the same concurrency group will be canceled and the
  new queued job or workflow will take its place." So only one run waits. If a still newer run arrives, the
  waiting one is dropped before it starts, and the newest takes its place. That one holds the dropped
  commit's changes too, so the newest commit of main is what is tested and deployed last.
- There is an option that lets every run wait, `queue: max`. The documentation says that it is not allowed
  together with `cancel-in-progress: true`, which the pull requests here still use. It is not used.

Held by a test: `test_on_main_a_newer_run_waits_and_never_cancels_a_run_that_is_going` in
`tests/test_deploy_page.py`. It holds the line itself, that it is the only line of its kind in the workflow,
and that no job has a rule of its own. The Python tests are 572 now.

**After my word "clicked", and not before** (Vaibhav, 25 December):

1. The changed paths, the check on exactly the committed files, and the push of main.
2. CI is watched. If the deploy job fails, nothing more is changed, and it is reported.
3. When the page is live, the check as at the launch: CI's five jobs, both stations at the live address in
   Chrome at desktop and phone size, `?saved`, the links, no console messages, no request to any address but
   the page and the API, and the API's commit. If the new page does not work at the live address, I am told
   at once, so that I can click back.
4. The report does not wait for the next hourly run. Its line is added later.
5. The page on my Mac is stopped.

After the switch, a new task, as a plan only: tidy the repository. Nothing is changed for it before my yes.

## 2026-12-25 (6) — one test failed once, right after the Mac had slept; the branch is pushed only after one more clean check

The check on exactly the committed files of the commit of entry (5) gave `1 failed, 571 passed`. The same
files gave `572 passed` three minutes later. The push of the branch was stopped, and I was told.

What is known: the Mac had slept for 260 seconds and woke 5 seconds before the failed run began. A trial
showed that two database tests fail when the test database's clock and the Mac's are more than 180 seconds
apart. What is not known: which test failed, because only the last line of the output had been kept, and
whether the clocks were apart at that moment. So the cause is likely and not proven. `docs/testing.md` has the
whole of it as a known limit.

**My decision** (Vaibhav, 25 December): not to push on the strength of the second run alone. The check runs
once more, with the two clocks compared first, the Mac kept awake, and the full output kept. If everything
passes, the branch is pushed. If a test fails, its name and its output come to me, and nothing is pushed.

From now on this is how the database tests are run on my Mac before a push: the clocks compared, the Mac
kept awake, the whole output kept.

## 2026-12-25 (7) — the switch is done: the React page is live at the old address, and CI deployed it

I clicked on 25 December: in the repository's Settings, under Pages, the Source is "GitHub Actions" now. Then I
wrote "clicked", and main moved forward from `16442b5` to `4d32e80`, the commit that had been checked an hour
before. It was pushed at 18:27 Indian time. Of its 12 changed paths none is one of Render's eleven, and none is
one of the 16 files the hourly job loads.

**CI deployed the page.** Run 51788572162, on `4d32e80`: all five jobs passed. The last test job ended at
18:29:43. The deploy job started at 18:29:52 and ended at 18:30:01. So the page was live about three minutes
after the push, and only after every test had passed on that same commit.

**What was checked at the live address,** from 18:32 to 18:36:

- All 16 files of the built page are served, byte for byte as a fresh build of `4d32e80` makes them.
- In Chrome at desktop width: Pashan with its forecast; Transport Nagar-Nigdi with "No forecast is on file for
  the hours ahead."; and `?saved` with the saved copy and its line "It is not live."
- The same three at phone width. Nothing sticks out to the side.
- No message in the browser's console, and no request to any address but the page's own and the API's.
- The page has 12 links. Ten addresses answer with HTTP 200. The other two lead into the README, on the
  repository's front page, and the heading that one of them names is there.
- The API still runs `2f5f93f`: the switch did not touch it.
- The first hourly run on the new main, at 18:30:58, was green.

**What this check does not show.**

- The phone width was a frame 360 pixels wide inside a desktop window: the Chrome window on my Mac would not go
  narrower. That shows the layout. It does not show touch, and it is not a real phone.
- It was one browser, Chrome. Firefox and Safari are not tested.
- Whether the page was away for a moment between my click and the deploy. After the click and before the push
  the old page was still served, byte for byte. Between the push and 18:32 nobody looked.

**What is different from now on.**

- A push to main that runs CI deploys the page from `web/`, when every job of that run has passed. A push that
  only changes documents, results or figures runs no CI and deploys nothing.
- `docs/` is no longer served: `decisions.md` at the old address answers 404. The page's links to the documents
  lead to the repository on GitHub.
- The old page, `docs/index.html`, stays in the repository. The way back is point 6 of the order in entry (4):
  my click back, then a commit that takes the deploy job out and puts the README's words back.

## 2026-12-25 (8) — the repository is tidied in steps: my eight decisions, and step 0

48 Python files lie next to each other at the top of the repository. From their names nobody can tell which of
them run live, which made a number in the README, and which are run by hand. After the switch a plan was
written, and I said yes to it.

**What shapes the steps.** The API's image holds 5 of the 48 files and the hourly job loads 11. Three are in
both, so 13 files are live. They import only each other: the other files can move without touching a live one.
But the 13 cannot be moved apart, because `healthcheck.py`, which is in the API's image, imports `forecast.py`,
which the hourly job runs.

**My eight decisions** (Vaibhav, 25 December).

1. The code goes into one package, `aqi`. Its folders now: `tools` (run by hand), `explore` (know the data),
   `modelling` (build and judge models), `rule_w` and `rule_s` (the two December tests). In January: `pipeline`
   (what runs every hour) and `api`.
2. `SETUP.md` is removed. It was written before the first real run, and nothing names it. The README's "Run it"
   and the runbook say how the project is run.
3. `docs/resume_admin.md` and `docs/interview_prep.md` leave the repository. My own rule is that my resume and
   my study notes are in no repository.
4. `docs/sql_notes.md` and the five weekly notes in `docs/notes/` leave it too, for the same reason.
5. `.claude/settings.json` stays public. It holds the rules the assistant works under, as `CLAUDE.md` does, and
   no secret.
6. The time: step 0 now. Step 1, the files that are not live, on a branch of its own, `tidy`. Steps 2 and 3, the
   13 live files, together in January with the API's deploy that is planned anyway. Until 6 January the hourly
   job writes the forecasts of rule L's 14 days, and a forecast that is not written cannot be made again.
7. The old page is not removed yet. It stays as the way back. I decide on about 28 December, when the saved
   copy is saved again. For the words afterwards I prefer `web/src/text/fixed.json` as the record, with its
   fingerprint in this log.
8. The branch `react-page` is deleted, on GitHub and on my Mac: main holds all of it. The branch `launch` on my
   Mac stays as it is.

**Step 0, with this entry.** The nine files of points 2 to 4 are out. The eight notes were copied to a private
folder outside the repository first, and each copy was compared byte for byte. They stay in the repository's
history: taking them out of it would rewrite the history, and my rules forbid that. No number in the README, no
result file and no other document rests on one of the nine. One line of the README changed: its list of
documents named the weekly notes. The plan had said that no file links them, and that was wrong.

`CLAUDE.md`, `docs/deploy.md`, `docs/runbook.md`, `docs/testing.md` and `page/README.md` now say that the React
page is live and the old page is not. Comments in the code still call the old page "today's page". They stay
until the old page goes: a change to them would run CI and deploy the page again for nothing.

**The rules of step 1.** Main does not move and nothing is deployed. Five commits, and for each of them:

- every file is moved with `git mv`, so that its history follows it;
- none of the 13 live files, none of Render's eleven paths and none of the hourly job's 16 files changes;
- every file in `results/`, `figures/` and `models/`, and `data/SHA256SUMS`, keeps its fingerprint;
- pytest collects the same tests by the same names, and all of them pass on exactly the committed files, with
  the database, none skipped.

If a check fails, the work stops at that commit, and the reason is written down. Main moves only after I have
read the report.

## 2026-12-26 — step 1 of the tidying: the 33 Python files that neither the API nor the hourly job loads are in the package `aqi/`; the table from old name to new name

33 of the 48 Python files have left the top of the repository, in four commits on the branch `tidy`; this entry
comes with the fifth. Why, and by which rules: entry 2026-12-25 (8). At the top 15 are left: the 13 files that the
API or the hourly job loads, `conftest.py`, which pytest needs there, and the old page's `build_page.py`. None of the
13 has changed, no path that makes Render build the API, no file the hourly job loads and no kept result.

**From old name to new name.** Older entries of this log and the files in `results/` keep the old names. This table
is the bridge.

| Before | Now | Started as |
| --- | --- | --- |
| `apply_schema.py` | `aqi/tools/apply_schema.py` | `python -m aqi.tools.apply_schema` |
| `backfill.py` | `aqi/tools/backfill.py` | `python -m aqi.tools.backfill` |
| `bench.py` | `aqi/tools/bench.py` | `python -m aqi.tools.bench` |
| `make_readonly_role.py` | `aqi/tools/make_readonly_role.py` | `python -m aqi.tools.make_readonly_role` |
| `readme_figures.py` | `aqi/tools/readme_figures.py` | `python -m aqi.tools.readme_figures` |
| `readme_tables.py` | `aqi/tools/readme_tables.py` | `python -m aqi.tools.readme_tables` |
| `seed_local.py` | `aqi/tools/seed_local.py` | `python -m aqi.tools.seed_local` |
| `audit_sensors.py` | `aqi/explore/audit_sensors.py` | `python -m aqi.explore.audit_sensors` |
| `early_hours.py` | `aqi/explore/early_hours.py` | `python -m aqi.explore.early_hours` |
| `explore_api.py` | `aqi/explore/explore_api.py` | `python -m aqi.explore.explore_api` |
| `quality_report.py` | `aqi/explore/quality_report.py` | `python -m aqi.explore.quality_report` |
| `runsql.py` | `aqi/explore/runsql.py` | `python -m aqi.explore.runsql` |
| `band_calibration.py` | `aqi/modelling/band_calibration.py` | `python -m aqi.modelling.band_calibration` |
| `band_weekly.py` | `aqi/modelling/band_weekly.py` | `python -m aqi.modelling.band_weekly` |
| `baselines.py` | `aqi/modelling/baselines.py` | `python -m aqi.modelling.baselines` |
| `error_analysis.py` | `aqi/modelling/error_analysis.py` | `python -m aqi.modelling.error_analysis` |
| `error_direction.py` | `aqi/modelling/error_direction.py` | `python -m aqi.modelling.error_direction` |
| `evaluate.py` | `aqi/modelling/evaluate.py` | `python -m aqi.modelling.evaluate` |
| `fit_model.py` | `aqi/modelling/fit_model.py` | `python -m aqi.modelling.fit_model` |
| `intervals.py` | `aqi/modelling/intervals.py` | `python -m aqi.modelling.intervals` |
| `metrics.py` | `aqi/modelling/metrics.py` | not started, only imported |
| `splits.py` | `aqi/modelling/splits.py` | `python -m aqi.modelling.splits` |
| `tiers.py` | `aqi/modelling/tiers.py` | `python -m aqi.modelling.tiers` |
| `train.py` | `aqi/modelling/train.py` | `python -m aqi.modelling.train` |
| `rule_w.py` | `aqi/rule_w/rule_w.py` | `python -m aqi.rule_w.rule_w` |
| `weather_live_compare.py` | `aqi/rule_w/weather_live_compare.py` | `python -m aqi.rule_w.weather_live_compare` |
| `weather_live_field.py` | `aqi/rule_w/weather_live_field.py` | `python -m aqi.rule_w.weather_live_field` |
| `weather_quality.py` | `aqi/rule_w/weather_quality.py` | `python -m aqi.rule_w.weather_quality` |
| `rule_s.py` | `aqi/rule_s/rule_s.py` | `python -m aqi.rule_s.rule_s` |
| `station_features.py` | `aqi/rule_s/station_features.py` | `python -m aqi.rule_s.station_features` |
| `station_hours.py` | `aqi/rule_s/station_hours.py` | `python -m aqi.rule_s.station_hours` |
| `station_weather.py` | `aqi/rule_s/station_weather.py` | `python -m aqi.rule_s.station_weather` |
| `frozen.py` | `aqi/frozen.py` | `python -m aqi.frozen` |

Not every command in this table may simply be typed. `apply_schema`, `backfill` and `make_readonly_role` write to the
cloud database. Several others write over kept files: `early_hours`, for example, writes over its two files in
`results/` every time, and over three frozen files as well unless it is started with `--saved`.

New are `aqi/paths.py`, the one file of the package that looks at its own place and tells others where the top
folder is, and an `__init__.py` in each of the six folders, with a line on what the folder is for.

**How a file is used now.** It is started from the top folder of the repository, as the table says. It is imported
as `from aqi.modelling import splits`. Two folders hold a file of their own name: it is
`from aqi.rule_s import rule_s`, never `from aqi import rule_s`, which gives the folder.

**What changed inside the files.** Three things only: the imports; eleven lines in nine files that looked for
`results/`, `data/` or `.env` beside the script and now ask `aqi/paths.py`; and the commands in descriptions and in
two printed messages. The code of every file was compared with the old one, read as code and not as text: nothing
else differs.

**What keeps an old name on purpose.**

- A text that a script writes into a kept result file, such as "Written once by rule_w.py." With a new name in it
  the script would no longer write the same file.
- Comments in files that must not change before the API's deploy in January: `forecast.py` (two places), `dataset.py` (three),
  `transform.py`, `live_weather.py` and `weather.py`, and `render.yaml`, where a changed comment would deploy the
  API.
- A file name without its folder in a document or a comment. Every name is there only once, and the README's "What
  is where" says in which folder.

**The rules of the assistant** (`.claude/settings.json`). Four of the commands it must ask for have a new name:
`backfill`, `apply_schema`, `make_readonly_role` and `runsql`. A rule looks at the text of a command, so the old
rules would have matched nothing any more. No rule was added or taken out.

**The lint and two tests would have looked at less, and stayed green.** CI's lint read `*.py` and `tests/*.py`; now
it reads `aqi/` too. The test that every script is in the README's table looked at the top folder alone; now it
looks into `aqi/` as well and wants the folder in the same row. The test that `rule_l.py` is not written yet does so
too. No test was added, taken out or renamed.

**What each of the five commits was checked for,** before it was pushed to the branch:

- the 13 files at the top, Render's eleven paths and the hourly job's 16 files are not among the changed paths;
- the fingerprints of 70 files are the ones written down before the first commit: every file in `models/`,
  `results/` and `figures/`, `data/SHA256SUMS`, the 13 files at the top and the other paths that deploy;
- git sees every moved file as a rename, so `git log --follow` shows its whole history;
- every import in the repository, also inside a function, finds its file and the name in it;
- pytest collects the same tests by the same names as before, and all of them pass on exactly the committed files,
  with the database, none skipped; the lint is clean; the frontend's five checks pass.

The first four were checked by scripts that are not in the repository. They are on my Mac beside it, in
`../pune-aqi-backups/tidy_2026-12-26/`, for January. They were tried on eight wrong moves, for example a forgotten
import that no test runs, a changed comment in `forecast.py` and one blank more in a kept result. Each was caught.

**The same words before and after.** Nine scripts only read and print when they are started like this: `frozen`,
`rule_w`, `rule_s`, `station_features --check`, `weather_live_compare`, `weather_live_field`, `fit_model --again`,
`readme_tables --check` and `splits`. They were started on main before the move and by their new commands after it,
and what they print is the same, sign for sign. So rule W's and rule S's code still gives v1.0's 8.911, v2's 171
numbers still come out of the frozen file with a difference of zero, and all 37 frozen files are unchanged.

**What this does not show.**

- The other scripts were not started: they write over kept files, ask OpenAQ, Open-Meteo or our API, or reach a
  database. Seven of them have no test either: `apply_schema`, `backfill`, `runsql`, `quality_report`, `explore_api`,
  `audit_sensors` and `baselines`. For those seven there is only the comparison of the code and of the imports.
- Six scripts take no options, so even `--help` runs them for real: `apply_schema.py` would write to the cloud
  database, `error_direction.py` and `readme_figures.py` would write over kept files, and `audit_sensors.py` would ask
  OpenAQ. `station_hours.py` and `station_weather.py` ask only for what is not saved yet.
- CI has not seen the package yet. By itself it starts only for a push to main. A pull request, or a start by hand
  on the branch, would run its tests and deploy nothing; neither was done. So Python 3.12 and Linux meet the package
  for the first time when main moves. CI tests before it deploys, and the hourly job loads none of the 33 files.

**Left for the API's deploy in January,** after the report of 8 January, all in one commit:

- the 13 files at the top move together, and the comments named above get the new names;
- the paths in `render.yaml`, the `Dockerfile` and `ingest.yml`;
- the rules for `ingest.py`, `forecast.py` and `healthcheck.py` in `.claude/settings.json`: under new names the old
  ones match nothing;
- four lines that look for a folder beside their own file, in `ingest.py`, `modelfile.py`, `weather.py` and
  `weather_live_check.py`. `weather.DATA` is one of them, and scripts in `aqi/rule_w/`, `aqi/rule_s/` and
  `aqi/modelling/` build their paths on it;
- the comparison of two dry runs in the runbook, which looks only at files at the top.

## 2026-12-26 (2) — one more guard before main moves: a test imports every module of the package; CI runs on `tidy` first

**Why.** Seven of the moved scripts have no test of their own and were not started: `apply_schema`, `backfill`,
`runsql`, `quality_report`, `explore_api`, `audit_sensors` and `baselines`. Until now only scripts beside the
repository had looked at their imports. A wrong import in one of them would show on the day somebody starts it.

**Is importing safe?** Importing a module is not starting it: an import runs the top of the file and nothing else.
So the question was what stands at the top. It was answered by reading, before anything was imported:

- No module of `aqi/` does more at its top than import, define and set values. The values are made by `Path`,
  `date`, `namedtuple`, `pd.Timedelta`, `pd.Timestamp` and `re.compile`. The work of a script is in `main()`, under
  the main guard. Two files have no main guard and need none: `metrics.py` and `paths.py` are only imported.
- The files at the top that the package imports do three things at import. `db.py` and `openaq_client.py` load
  `.env`. `ingest.py` makes the folder `logs/` and opens `logs/ingest.log`. None of them opens a connection or asks
  an address. The database tests imported all three before.

So importing is safe for all seven.

**The test** is `tests/test_package.py`, one test in three parts:

1. By reading: a module that does more at its top than import, define and set values fails the test and is not
   imported. So a script that is added later without a main guard cannot run inside the tests by accident.
2. Every one of the 40 modules of `aqi/` is imported.
3. Every import in the package is looked up, also the 14 that stand inside a function or under the main guard,
   which an import does not run. Its module must be there, and for our own code the name in it.

It was tried on six wrong cases in a copy, and each failed at the part that is meant for it: a wrong name at the
top of `quality_report.py`; an old name, `from splits import ...`, inside `main()` of `early_hours.py` and under the
main guard of `splits.py`; a wrong name inside a function of `fit_model.py`; a new module that would write a file
at import; and a new script without a main guard. The module that would write was never imported: its file was not
written. The first form of the test missed the old name inside `main()`. It took `splits` for a package from
outside, because no file of that name lies at the top any more. The trial showed it, and the test was corrected.

The Python tests are 573 now. The 572 names from before the move are unchanged; this is the one new name. Entry
2026-12-26 says that no test was added: that holds for the commits of step 1.

**What it still does not show:** what the seven scripts do when they are started.

**CI runs on `tidy` before main moves** (Vaibhav, 26 December). I start it by hand: Actions, `ci`, "Run workflow",
branch `tidy`. So Linux and Python 3.12 see the package before main does. It must be green in its four jobs, with
the deploy job skipped: that job runs for main alone. If a job fails, main does not move.

## 2026-12-26 (3) — main moves to the tidied repository; older slips in the documents are repaired; a second gap at the source; the saved copy waits for a normal day

**Main moved.** CI ran on `tidy` first, started by me by hand: run 51922271320 on `a1df28d`. It was green in its
four jobs, on Python 3.12 and 3.14, and the deploy job was skipped. Then main moved forward to `tidy`, the same
commit, and was pushed on 26 December at 14:07 Indian time. Of its 127 changed paths none is one of Render's
eleven, none is one of the 16 files of the hourly job, and none lies in `web/`.

What was seen afterwards:

- CI on main, run 51922835386: five jobs green. Its last job deployed the page again, from the same `web/`. The
  16 served files are byte for byte a fresh build of the commit. In Chrome both stations show, the console is
  empty, and the page asks its own address and our API alone.
- The API runs `2f5f93f`, as before: Render built nothing.
- The top folder as GitHub lists it: 13 folders and 27 files. 15 of the files are Python: the 13 that the API
  or the hourly job loads, `build_page.py` and `conftest.py`.

So steps 0 and 1 of the tidying are on main. Steps 2 and 3 wait for January (2026-12-25 (8)).

**Older slips, repaired in the documents alone.** They were found while the documents were read for step 1. No
code changes with them.

- `docs/testing.md`: without Docker, "49 skipped" is normal. It said 48.
- README, in two places: "CI on every code push" was not true. CI starts by itself for a push of code to main
  alone. It also runs for a pull request, and on any branch when it is started by hand. A push to another
  branch does not start it, and neither does a push that changes only documents, results or figures.
- README, "Run it": the line `cp .env.example .env` named a file that never existed. It now says which two
  names the file `.env` needs: `OPENAQ_KEY` and `DATABASE_URL`. No file is added.
- README, "Run it": `python -m aqi.modelling.train` writes over `results/model_comparison.csv`, which the README
  cites. The line now warns, and names `--out` for a trial.
- Runbook: "Reproduce locally with the same command" would have led to a write into the live database from the
  laptop. It now gives the safe way: `python forecast.py --dry-run` for the forecast step, and the local
  database for the ingest step. The second recipe comes from `docs/docker.md` and from reading the code. It was
  not run.
- Runbook: `UPSTREAM_HOURS` is 6. It said 9. A long gap is noted under "After this report" in
  `docs/data_quality.md`, not in its section F.
- Runbook, a new model version: the text still named `models/v1.json`, and `DEFAULT_MODEL` as what decides.
  Since 18 December `models/live.json` decides. The recipe is five steps now, with the rule first. It warns that
  `tiers` writes over two result files that the README links, and that it has no option for another file. That
  option is code, so it waits. No step of the recipe has been run since v2.

**Never filled in: listed, and left as they are.** Ten places from the first weeks still hold a note to myself
where my own words or an old printout should stand:

- `docs/data_sources.md`, lines 22, 28 and 43: the rate limit, the stations near Pune, and CPCB;
- `docs/data_inventory.md`, lines 9, 12, 15 and 18: three tables to paste, and what they say;
- `docs/decisions.md`, lines 15, 26 and 33: two reasons of 17 August, and the minute of the first scheduled run.

What goes there is mine to write. Nobody fills them in for me.

**Seen and left**, so that nothing is hidden: `docs/testing.md` says of the training and evaluation scripts
"Their functions are tested", and `baselines.py` has no test of its own. And for the API's deploy in January:
`web/` is not in `.dockerignore`, the `Dockerfile` speaks of four Python files where there are five, and a
comment in `service.py` still says "until the launch".

**A second gap at the source.** The readings came back from the first gap for 14 hours and stopped again. The
last hour is Friday 25 December, 10:00 Indian time. OpenAQ was asked once on 26 December at 14:03, read only and
for times alone. It answered without an error for both served stations, with that same newest hour. Our job
runs: 28 runs since, each without an error and with no new row. The gap is noted in `docs/data_quality.md` with
its start, as still going on. Since 11:00 on 26 December no hour ahead is on file for either station, and the
page says so.

**The saved copy and the old page wait for a normal day at the source, not for 28 December** (Vaibhav, 26
December). On 25 December I named about 28 December for both (2026-12-25 (3) and (8)). With the second gap no
date can be named. `CLAUDE.md` says so under what waits.

## 2026-12-26 (4) — a correction to (3): one sentence said more than was checked

Entry (3) says of the recipe for a new model version: "No step of the recipe has been run since v2." The runbook
said the same. That was not checked, and it may be wrong: `python dataset.py`, the recipe's second step, can have
been run since then for other work.

What was checked: `models/` holds no version of Pashan's model after v2, which is of 13 November. So the true
sentence is this: the recipe was brought up to date by reading the code, and it has not been tried. The runbook
says that now. Nothing else changes.

## 2026-12-26 (5) — the repository rests; three small things wait; the branch `tidy` goes

**This repository rests now** (Vaibhav, 26 December). Nothing is worked on here until I ask. The hourly job, the
API and the page run on by themselves. `CLAUDE.md` says so at the top of where the work stands. What waits is
listed there too, and none of it starts without my word.

**Three small things wait**, with the others in `CLAUDE.md`:

- The ten places that were never filled in (entry (3) lists them). Each is filled from a file of the
  repository, or it says "not recorded". Entry (3) says of them that they are mine to write and that nobody
  fills them in for me. I had not decided that. This is my decision. Three of the ten are in old entries of
  this log, and old entries are not rewritten: how those three are done is asked of me first.
- A test for `baselines.py`. It has none. Eleven other scripts import its `load_features`, and no test runs a
  line inside one of its functions. `docs/testing.md` said of the training and evaluation scripts "Their
  functions are tested". It names this exception now.
- An option for `tiers` to write to another file. As it is, it writes over two result files that the README
  links.

**The branch `tidy` goes**, on GitHub and on my Mac: main holds all of it.

**Still open:** what "a normal day at the source" means in numbers. The saved copy and the old page wait for
such a day ((3)). A proposal comes to me with the report of this step. No file changes for it.

## 2026-12-26 (6) — what "a normal day at the source" means, in numbers

**The definition** (Vaibhav, 26 December). A day at the source is normal when both of these hold at the moment
the answers are saved:

1. Pashan's status is `ok`.
2. Pashan has at least 20 hours ahead on file.

No condition on the size: the hours ahead may come from any of Pashan's three tiers. No condition for Nigdi
yet. That is decided after the report of 8 January.

This closes what (5) left open. The saved answers are saved again, and I decide when the old page's files go,
on such a day ((3)). `CLAUDE.md` has the definition under what waits.

**Where the two are read.** Both are in the API's answer `/status` for Pashan: `status`, and
`forecasts.hours_ahead_on_file`. The status is `ok` when the hourly job ran in the last 12 hours and the newest
reading is under 6 hours old (`STALE_HOURS`, `UPSTREAM_HOURS`). The hours ahead on file are the forecasts of
the served model for hours still to come.

**The numbers it rests on:** 1 to 22 December, the 22 days before 23 December. Pashan was looked at 45 minutes
past each hour of those days, after that hour's run of the job: 528 moments. The live tables were read with
plain SELECTs on 26 December: counts and times only, no reading.

- Both held in 370 of the 528 hours (70.1%).
- On 21 of the 22 days both held in at least one hour. The day without one is 1 December: 18 hours ahead at
  the most.
- 370 is also the count of hours with at least 20 hours ahead. So in every such hour the status was `ok`: 20
  hours ahead never came together with late readings.
- The status alone was `ok` in 468 of the 528 hours. The job's part of it held in all 528: at these moments
  the last good run was at most 2.2 hours old.
- 22 hours ahead is the most that was ever on file, and the most common count: 236 of the 528 hours.
- Every hour ahead came from the full tier in only 94 of the 528 hours. Mixed sizes are the usual state for
  Pashan. That is why the size is no condition.
- Nigdi had no forecast before 23 December: its first six are for 23 December, 08:00 to 13:00. So these days
  say nothing about its hours ahead. That is why it has no condition yet.

**A stricter choice** was put to me and I did not take it: both hold in all 24 hours of a day. That was true
on 7 of the 22 days.

**26 December is not such a day.** A little after 14:00 no forecast was on file for an hour still to come,
and the API's status was `upstream_lag` (the second gap, (3)).

**Where the numbers come from.** The questions and their printouts are kept outside the repository, in
`../pune-aqi-backups/normal_day_2026-12-26/`. No script of the repository wrote these numbers into `results/`,
so by the rule for the README none of them goes there.

## 2026-12-31 — the page: one small round of fixes after two reviews; "Show a saved copy" is shown while the service wakes

**The decision** (Vaibhav, 31 December). I read two reviews of the live page, made on my Mac today with the
design tool Impeccable: a design critique and a technical audit. Both only report. They are kept on my Mac and
are not in the repository. I want one small round of fixes on the page now. Everything else in the two reports
stays as it is.

**One change of what the page shows, and my one yes for words.** While the service wakes, the page shows the
approved button "Show a saved copy" from the third second on, for a station that has a saved copy. The words
are the same; the place is new. This changes my decision of 2026-12-24 (9). That entry says: "While the page
has no answers, it shows the answer's place and the credits, and no other part", and the button stood only
under "The service did not answer." Why: after a quiet spell the free host needs about 20 seconds to start,
and sometimes longer. For that time a visitor had nothing to look at, and the page waits up to 75 seconds
before it gives up. No other sentence or number on the page changes.

**Eight fixes that change no words.**

1. While the page asks again, the text stays at full strength. Until now the whole page was shown paler, and
   its text fell below the contrast the page holds everywhere else (4.5 to 1).
2. On the chart, a touch that turns into a scroll, or a mouse that leaves without a click, does not pick an
   hour.
3. The saved copy's files are fetched when its button appears, so that the button also works offline. This
   changes one more sentence of 2026-12-24 (9): "The new page loads its copy only when a visitor asks for it".
   The files are still not part of what a first visit loads when the service answers in time.
4. A screen reader is not read the waiting sentence again every second.
5. After "Try again", "Show a saved copy" and "Try the live service", the keyboard's focus moves to the
   answer's sheet.
6. The picture of the air shows no sun for a night hour.
7. `?saved` leaves the address after "Try the live service".
8. Small text gets a shorter widest line, and no paragraph ends with a single word alone on its last line: in
   the styles only.

**The rules of this round.**

- It is done by hand, under this project's rules, and not with the tool's fixing commands. Nothing is
  installed and nothing is downloaded.
- Each fix gets a test. All Python tests and all frontend tests, the size limit, the walk in Chrome and the
  check of a clean copy must pass.
- Only files under `web/`, `tests/` and `docs/` change. Nothing of the eleven paths that deploy the API, and
  nothing of the hourly job's 16 files.
- The saved copy itself stays as it is: today is not a normal day at the source (2026-12-26 (6)).
- The work is on a new branch, `page-fixes`. Nothing is pushed to main and nothing is merged until I have
  seen the result: a push to main deploys the live page.

## 2026-12-31 (2) — the round of fixes is built on the branch `page-fixes`: what changed, what was checked, and what waits for me

**Built, for me to look at. Not live, and not pushed.** The branch `page-fixes` is on my Mac alone. It changes
29 files: 27 under `web/` and 2 under `docs/`. No file under `tests/` changed, none of the eleven paths that
deploy the API, and none of the hourly job's 16 files.

**What changed, point by point.**

- **The button while the service wakes.** From the third second of a wait the page shows "Show a saved copy"
  under the waking sentence, for Pashan, the station that has a saved copy. "Try again" is not shown then:
  the page is still trying. A press opens the saved copy, and the question to the service is given up.
- **1, asking again.** The rule that showed the page at 0.6 is gone. A screen reader is still told through
  `aria-busy`. Nothing takes its place for the eye: see what waits for me, below.
- **2, the chart.** The chart remembers the hour from before. A mouse still reads the hours it moves over, and
  when it leaves, the hour from before is back. A click, or the end of a drag, keeps the hour under it. A touch
  that the browser takes for a scroll gives the hour back; a tap, or a finger drawn along the chart and
  lifted, keeps it. The keys choose as before. The walk found one more thing on a phone that no test without
  a browser had shown: under a finger the browser's own slider moves too and says that its value changed, and
  the chart took that for a choice. While a finger is down, only the place under it counts now.
- **3, the saved copy's files.** They are fetched when the button appears: in the third second of a wait, or
  when no answer came. A visit that gets its answers in time never fetches them, and neither does a station
  without a saved copy. If the fetch fails all the same, a press is not lost: the page asks the service once
  more and offers the button again.
- **4, the count of seconds.** The words and their place are the same. The count is marked as not to be
  announced (`aria-live="off"`), so the waking sentence is said once, and nothing that is announced changes
  while the count runs. This is the markup the standard asks for; it was not heard in a screen reader.
- **5, the focus.** The answer's sheet can take the focus (`tabindex="-1"`, so the Tab key never stops on
  it). After "Try again", "Show a saved copy" and "Try the live service" the page puts the focus there.
  "Ask again" stays on the page, and the focus stays on it.
- **6, the sun.** The picture has no sun from 18:00 to 06:00 in India. The rule for night stands once now, and
  the chart's shade and the picture share it.
- **7, the address.** `?saved` is taken out whenever the page asks the live service at a visitor's word. A
  station that stood beside it stays.
- **8, the lines.** Small text has a widest line of its own, 28rem beside the 40rem of the other text, and the
  seven rules that set a line of small text use it. Paragraphs, list items and captions ask the browser for
  `text-wrap: pretty`. No sentence is changed. Two rows keep the full width, because they are not lines of
  text: the key over the bars, and the row with the button "Ask again".

**Checked on 31 December, on the last commit before this entry.**

- Python: 573 passed, none skipped, with a local Postgres. The lint is clean, and the old page is up to date
  with `page/`.
- The frontend's five checks, as CI runs them: lint, type check, 231 tests (197 before the round), build,
  size. JavaScript 84,577 bytes of 92,700 allowed, styles 4,095 of 4,500, typefaces 78,932 of 86,900. A first
  visit loads 168,434 bytes; on 25 December it was 168,045 (`results/page_size_2026-12-25.txt`).
- The walk in the Chrome on my Mac: 51 checks, none failed. 33 are from before and 18 are new. One commit
  message of this branch says 13 new: that count was wrong.
- The look: 19 pictures, no fault that axe can find, no message in the console.
- The two new checks of the lines were tried by taking their style rules out on purpose: both failed, with
  lines of up to 110 characters and with the lonely last words the review had found.
- One existing test was changed, and not only tests added: the one for the slow answer looked for the waking
  sentence as one piece of text. The sentence is two pieces in one paragraph now, so the test reads the
  paragraph, and holds the same words.
- Two of the walk's new checks were wrong at first: one read the page a moment too early, and one took the
  large number of the answer for a line of its own. One picture showed a fault of the round itself: the
  shorter line had put the two labels of the key over the bars one under the other. It was put back.

**What waits for me, because it would need new words or a new look.**

- While the page asks again, nothing shows it to the eye any more. A sign without words would be a new look
  for a button, or a line of words a new sentence.
- With a mouse an hour is kept by a click now. No sentence on the page says so. The hint over the chart,
  "Move along the chart, or use the arrow keys, to read another hour.", is still true: moving reads.
- If the saved copy's files cannot be fetched, the page has no words to say so. It asks the service again
  and offers the button again.
- If the connection is already gone when the button appears, its files cannot be fetched either. The button
  works offline only when the connection went after it appeared.

**Seen and left as it is, because it was not part of the round.** Text of the usual size keeps its line of
40rem, which is up to about 90 characters. Choosing a station while the saved copy is shown does not take
`?saved` out of the address, and "Show a saved copy" does not write it. The saved copy itself is unchanged.

## 2026-12-31 (3) — the round of fixes is live: the two runs, the times, and what was checked

**Live since 31 December 2026, 17:29 Indian time.** GitHub Pages serves the build of commit `5e71aba`, the
last commit of the branch `page-fixes` ((2)). All times here are Indian time.

**How it went live.**

- 17:10: the branch `page-fixes` was pushed to GitHub. That deployed nothing, and no run started by itself.
- 17:13 to 17:16: CI on the branch, started by me by hand. Run 52958518629 (number 48), on `5e71aba`: the
  four jobs green (the tests on Python 3.12 and on 3.14, the image, the frontend), the deploy skipped.
- 17:27: main was moved forward to `5e71aba`, by a fast-forward, and pushed. 29 paths: none of the eleven
  that deploy the API, and none of the hourly job's 16 files.
- 17:27 to 17:30: CI on main. Run 52960311867 (number 49), on `5e71aba`: all five jobs green. The deploy job
  ran from 17:29:50 to 17:29:59.

**Checked afterwards.**

- GitHub Pages serves all 16 files of this build byte for byte, the source maps too. The script and the
  styles of the build before it answer 404.
- The API was not rebuilt. It still reports the commit of the launch, `2f5f93f`: asked at 17:32 and at 18:15.
- In Chrome both stations show and the console is empty. The page asked 14 addresses: 7 of its own and 7 of
  the API. The saved copy's files were not fetched, because the service answered in time.
- The first hourly job on the new main ran at 17:31 and was green.

**The documents, brought up to date with this entry.**

- The README's sizes of the page are those of the live build, from a new file that the size script wrote on
  the build of `5e71aba`: `results/page_size_2026-12-31.txt`. A first visit loads 168,434 bytes, 84,577 of
  them JavaScript. The limits that CI holds did not change: they are the sizes of 25 December plus a tenth,
  and the README says that now in place of "these sizes plus a tenth". `tests/test_readme.py` holds the sizes
  to the new file and the limits to the old one.
- One sentence in `docs/testing.md` said that this test holds the README's sizes to the file of 25 December.
  It names both files now. That file was not among the ones I had named for this step; I allowed it when
  asked.
- `CLAUDE.md` names the three entries of today among those to read before touching `web/`.
- The README lists the four things that wait for me ((2)).
- No document outside `web/`, `tests/` and `docs/` gave the old counts, 197 frontend tests and 33 checks of
  the walk. They stood in `docs/testing.md` alone, and the round had brought that up to date.

**The branch `page-fixes` stays for now.** A second round is not started.

## 2026-12-31 (4) — the page, a second round: two new sentences, a sign while the page asks again, one wrong plural; every wording for every state

**The decision** (Vaibhav, 31 December). A second round on the page, after the first went live ((3)). I accept
two more findings of the design critique: the page leads with the hour furthest ahead and does not say so, and
"can it be trusted" has no sentence. The page also gets a sign for the eye while it asks again, which (2) had
left open. And one wrong plural goes. These four are my yeses for words. No other sentence and no other number
on the page changes.

The wordings were written down for every state before today's numbers of the service were looked at, so that
no wording is fitted to one day. I chose among them.

**1. Under the main number: the lowest and the highest forecast on file.**

- Two or more forecasts on file: "Of the 16 forecasts on file, the lowest is 48 and the highest is 93."
- All of them show the same number: "The 3 forecasts on file are the same: 48."
- One forecast on file, or none: no sentence.
- An hour ahead that has no forecast is not counted. Only forecasts on file are.
- The numbers are whole numbers, as the page shows a forecast. The lowest, the highest and "the same" are
  decided on those.
- The sentence stands in the answer's sheet, under the main number and above the sentence about India's
  scale. It speaks of all forecasts on file, so it stays as it is when another hour is picked.
- Transport Nagar-Nigdi and the saved copy get the same sentence, from their own forecasts.

**2. In the record's glance: what the numbers say.** One sentence, under "How it has done so far" and above
the bars.

- 24 or more checked hours: "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same
  as now” with 15.7, and 75 readings in 100 fell inside the range, fewer than the aim of 80."
- The model behind: "Over 606 checked hours the forecasts missed by 16.2 on average, more than “same as now”
  with 15.7, and 75 readings in 100 fell inside the range, fewer than the aim of 80."
- The two equal: "Over 606 checked hours the forecasts missed by 15.7 on average, as much as “same as now”,
  and 75 readings in 100 fell inside the range, fewer than the aim of 80."
- The range above its aim: the sentence ends "and 81 readings in 100 fell inside the range, more than the aim
  of 80."
- The range at its aim: the sentence ends "and 80 readings in 100 fell inside the range, which is the aim."
- Fewer than 24 checked hours, also none: the test's numbers, in the same words. "In the test, over all 2,863
  scored hours, the forecasts missed by 11.3 on average, less than “same as now” with 13.1, and 76 readings
  in 100 fell inside the range, fewer than the aim of 80." It stands after the sentence that says how many
  forecasts are checked so far.
- The test's numbers are missing, or the record did not arrive: no sentence.
- The words are decided on the numbers as the page shows them: the miss with one decimal, the readings in 100
  as a whole number.
- The sentence does not depend on the hours on file. It stands there also when no forecast is on file, and
  the saved copy gets it with the copy's numbers.
- It has no word of judgement. It says what the numbers say, also on a day when the model is behind.
- In these examples 16.2, the second 15.7 of the equal case, 81 and 80 readings are made up, to show the
  words. The other numbers are the saved copy's of 24 December and Nigdi's test.

**3. While the page asks again: the line beside the button says so.**

- From the press until the answer comes, the line beside "Ask again" says "Asking the service." These are the
  page's own words for its first asking. The words are the same; the place is new.
- When the answers come, the line says when they were asked, as before. When none comes, it says "The service
  did not answer this time. The page still shows the last answers.", as before.
- In the saved copy the button is "Try the live service", and the answer's sheet says "Asking the service."
  then, as before.
- A screen reader is told the line once, and then the line that follows it.

**4. One wrong plural.** With exactly one forecast on file, the title over the chart reads "The next hour".
Until now it read "The next 1 hours". On the new page only: the old page, kept as the way back, is not
touched.

How this is read for the build, for me to confirm when I see the result: only the title with the wrong plural
changes. When hours ahead have no forecast, the title was right and stays, for example "1 of the next 3 hours
has a forecast".

**The rules of this round**, as in the first.

- It is done by hand, and not with the design tool's commands. Nothing is installed and nothing is
  downloaded. Searches are plain ones, with no background readers.
- Every wording gets a test for every state. All Python tests and all frontend tests, the size limit, the walk
  in Chrome, the look and the check of a clean copy must pass.
- The documents are brought up to date in the same round, so that nothing is old after it goes live: the
  README (what waits, the sizes from a new size file, any count), `CLAUDE.md`'s list and `docs/testing.md`.
- Nothing of the eleven paths that deploy the API, and nothing of the hourly job's 16 files. The saved copy
  itself stays as it is.
- The work is on a new branch, `page-fixes-2`. Nothing is pushed and nothing is merged until I have seen the
  result.

## 2026-12-31 (5) — the second round is built on the branch `page-fixes-2`: what was built, what was checked, and what waits for me

**Built, for me to look at. Not live, and not pushed.** The branch `page-fixes-2` is on my Mac alone. Against
main it changes 30 files: 23 under `web/`, 2 under `tests/`, 2 under `docs/`, and `README.md`, `CLAUDE.md` and
one new file in `results/`. None of the eleven paths that deploy the API is among them, and none of the
hourly job's 16 files. The live page is still the one of (3).

**What was built, point by point.** The words and their states are those of (4).

- **1, under the main number.** One sentence gives the lowest and the highest forecast on file. It stands in
  the answer's sheet, under the number and above the sentence about India's scale.
- **2, the record's glance.** One sentence over the bars says what the numbers say. One function now picks
  the record that the glance shows: the live one from 24 checked hours on, the test's before that. The bars
  and the sentence both read it, so they cannot speak of different numbers. The bars show what they showed
  before. The aim, 80, is one number in the code now. A test holds it to the words under the meter, to the
  place of the upright mark, and to what the service says of its range ("80% interval").
- **3, asking again.** The line beside "Ask again" says "Asking the service." until the answer comes. Two
  things were built with it that I had not ordered:
  - The line keeps the room it had. "Asking the service." is a short line where a long one stood. Without
    the room, the button jumped away at the press: 333 pixels to the left at desktop width, and up and
    sideways on a phone, where the page also got shorter. Measured in Chrome, in a trial on purpose.
  - The busy mark for screen readers moved. It was on the whole main part (`aria-busy`). The standard says
    that a screen reader "MAY ignore changes to content owned by that element" while it is marked busy, and
    take them as one change afterwards (WAI-ARIA 1.2, aria-busy). The new line stands inside the main part.
    So it might never have been read out, and (4) says that a screen reader is told the line. The mark is
    now on the four parts that the new answers replace: the answer's sheet, the hours, the record and where
    it loses. The line and its button are in no busy part. The way back is two lines in `web/src/App.tsx`;
    the sentence of (4) about the screen reader would then not be sure.
- **4, the title.** With one forecast on file and no hour ahead without one, the title over the chart reads
  "The next hour". A title for hours with gaps is as it was, as (4) read it.

**The page's words now.** `approved.json` holds 41 pieces, 29 before: three for the sentence under the
number, eight for the record's sentence, and the title "The next hour". `fixed.json` is unchanged: 84
sentences. `changes.json` has one more rewording, "The next 1 hours" to "The next hour".

**Tests that knew the old behaviour were changed, and not only tests added.** Each is as strict as before.

- The test that lets the old page judge the new one (`same-words.test.ts`) sets the one title aside, after
  it has seen that the old page writes exactly "The next 1 hours" there. Everything else must be the same.
- The Python test that names the old page's wrong plurals (`tests/test_web_text.py`) names four now, and
  checks that the old page's script really builds this title.
- The test and the walk's check of the first round that read the busy mark on the main part read it at the
  new place.
- The list of the rules for small text (`lines.test.ts`) has one more rule, the line under the number. The
  test of the README's sizes reads the new size file.

**Checked on 31 December, on the last commit before this entry (acdef86), in a clean copy of the committed
files.**

- Python: 573 passed, none skipped, with a local Postgres. No Python test is new, and none was renamed. The
  lint is clean, and the old page is up to date with `page/`.
- The frontend's five checks, as CI runs them: lint, type check, 279 tests, build, size. 231 tests were
  there before, and 48 are new: 11 for point 1, 22 for point 2, 10 for point 3 and 5 for point 4.
- The size: JavaScript 85,156 bytes of 92,700 allowed, styles 4,110 of 4,500, typefaces 78,932 of 86,900. A
  first visit loads 169,026 bytes, 592 more than the live page (`results/page_size_2026-12-31_round_2.txt`;
  the file of the first round stays as it is).
- The walk in the Chrome on my Mac: 71 checks, none failed. 51 are from before and 20 are new. It reads each
  new sentence off the built page in each of its states, and checks the button's place and what Chrome hands
  to a screen reader while the page asks again.
- Two trials on purpose. Without the room that the line keeps, both checks of the button fail. With the busy
  mark back on the main part, the check of the screen reader fails.
- The look: 27 pictures, 19 from before and 8 new. No fault that axe can find, and no message in the console.
- The build of the clean copy is the build in the repository's folder, file for file. The numbers in the
  new size file are what the size script prints on it.
- No saved answer is changed, and the old page is not touched.
- Five of the walk's new checks were wrong at first, and two of the new tests: each time the fault was in
  the check and not in the page.

**What could not be checked.** What a screen reader says aloud was not listened to. Checked is what Chrome
hands to it: the line is a polite status, and no part around it is marked busy. Other browsers were not
looked at.

**What waits for me.** Two things that this round found and did not change. Both show only when exactly
one forecast is on file.

- The chart tells a screen reader "Forecast and range for the next 1 hours.": the same wrong plural, in the
  chart's own words. My yes of (4) was for the title alone.
- The chart draws that one hour at its left edge. The hour's label is written over the unit in the corner,
  no hour is named along the bottom, and the rest of the chart is empty. The chart's code was not touched
  in this round, so the live page draws it the same way. The look has a picture of this state now.

The three open points of (2) still wait: a sentence that a click keeps an hour, words for a saved copy
whose files cannot be fetched, and the button without a connection before it appeared.

**Seen and left as it is.** While the page asks again and the server sleeps, the line says "Asking the
service." for the whole wait, up to 75 seconds, and not that the service is waking. That is (4) as decided.

## 2026-12-31 (6) — one more wording before the second round goes live: the chart's own words for one forecast; and the route to live

**The decision** (Vaibhav, 31 December). After the report of the second round ((5)) I said: go live by the
same route as the first round. Before the push, one of the two things that (5) found is repaired, with my yes
for its words.

**The chart's own words for a screen reader.** With exactly one forecast on file, the chart tells a screen
reader "Forecast and range for the next hour." Until now it said "Forecast and range for the next 1 hours.",
the same wrong plural that the title over the chart had.

- One forecast on file, and no hour ahead without one: "Forecast and range for the next hour. The table
  under the chart has every value." The second sentence is as it was.
- Two or more forecasts, and no hour ahead without one: as before, for example "Forecast and range for the
  next 16 hours. The table under the chart has every value."
- Hours ahead without a forecast: as before, for example "Forecast and range for 1 of the next 16 hours. The
  table under the chart has every value." These words were right.
- On the new page only. The old page is not touched.

How this is read for the build, as with the title in (4): only the words with the wrong plural change.

**The other thing that (5) found stays as it is for now**, and stays on the list of what waits: with one
forecast on file the chart draws that hour at its left edge, and the hour's label is written over the unit.

**The rules** are those of (4). The wording gets its test, and the check of a clean copy runs again on the
new last commit, before anything is pushed.

**The route to live**, as in the first round ((3)), with my yes for each step.

1. Only the branch `page-fixes-2` is pushed to GitHub. That deploys nothing.
2. I start CI on that branch by hand, and say when it has finished.
3. The run must be on the last commit that was pushed, with all four jobs green and the deploy skipped. If
   anything is different, nothing more is done.
4. Then main is moved forward to `page-fixes-2`, fast-forward only, and pushed. That deploys the live page.
5. After CI on main: the deploy job ran, GitHub Pages serves the files of this build byte for byte, and the
   API was not rebuilt.
6. The entry of going live is written and pushed to main, if only documents change in it.
7. Last, when it is shown that main contains both branches, `page-fixes` and `page-fixes-2` are deleted, on
   my Mac and on GitHub.

## 2026-12-31 (7) — the second round is live: the two runs, the times, and what was checked

**Live since 31 December 2026, 23:03 Indian time.** GitHub Pages serves the build of commit `e629b8c`, the
last commit of the branch `page-fixes-2` ((4), (5), (6)). All times here are Indian time.

**The last wording, (6), before the push.**

- It was built in commit `7176845`: with one forecast on file the chart tells a screen reader "Forecast and
  range for the next hour." It has two new unit tests and one new check of the walk.
- One older check of the walk failed once while this was built: "Enter on Ask again asks again, and the page
  stays". It read the line beside the button at once after the press, and since point 3 of (4) that line says
  "Asking the service." for a moment. It had passed four times before, by timing. It waits for the answers
  now, and so does the one unit test that read the line the same way. After that the walk passed three times
  in a row, and the unit tests eleven times, six of them at the same time.
- The sizes of this build are in a new file, `results/page_size_2026-12-31_round_2b.txt`: a first visit loads
  169,055 bytes, 85,186 of them JavaScript, and that is 621 more than the page of (3). The file `round_2` of
  (5) stays as it is: it is the build before this wording.
- The check of a clean copy passed on `e629b8c`: 573 Python tests, none skipped; 281 frontend tests; the size
  inside its limits; the walk with 72 checks, none failed; the look with 27 pictures; the build file for file
  as in the repository's folder. Against the main of (3) the branch changed 31 paths: none of the eleven that
  deploy the API, none of the hourly job's 16 files, no saved answer, and nothing of the old page.

**How it went live.**

- 22:43: the branch `page-fixes-2` was pushed to GitHub. That deployed nothing, and no run started by itself.
- 22:49 to 22:52: CI on the branch, started by me by hand. Run 53007111375 (number 51), on `e629b8c`: the
  four jobs green (the tests on Python 3.12 and on 3.14, the image, the frontend), the deploy skipped.
- Before the push of main I asked for a look at the clock: the Python tests must not run across a full hour
  (`docs/testing.md`, "the turn of an hour"). In run 51 they had run from 48 seconds to 3 minutes 31 seconds
  after the start of the run. It was 22:57: a push then would have put them across 23:00. So the push
  waited until 23:00 had turned.
- 23:01: main was moved forward to `e629b8c`, by a fast-forward, and pushed.
- 23:01 to 23:03: CI on main. Run 53008887952 (number 52), on `e629b8c`: all five jobs green. The Python
  tests ran from 23:01:50 to 23:03:24. The deploy job ran from 23:03:30 to 23:03:40.

**Checked afterwards.**

- GitHub Pages serves all 16 files of this build byte for byte, the source maps too: asked at 23:05. The
  script and the styles of the build before it answer 404.
- The API was not rebuilt. It still reports the commit of the launch, `2f5f93f`: asked at 23:05.
- In Chrome both stations show and the console is empty. The page asked 14 addresses: 7 of its own and 7 of
  the API. The saved copy's files were not fetched, because the service answered in time.
- A press on "Ask again" on the live page: the line said "Asking the service." and then when the answers
  were from. It changed twice, the button stayed in its place, and the busy mark was on the parts that are
  renewed and not on the whole main part.
- At that moment neither station had a forecast on file: the source was late. So the page said "No forecast
  is on file for the hours ahead." for both. Of the new words it showed the record's sentence: for Pashan
  the live record's, over 617 checked hours, and for Nigdi, with 5 hours checked, the test's. The sentence
  under the number, the title "The next hour" and the chart's words could not be seen live then. They are in
  the files that are served, and the walk had read them off the same build.
- The first hourly job on the new main ran at 23:31 and was green.

**The documents** were brought up to date on the branch, before it went live ((5), (6)): the README,
`CLAUDE.md`, `docs/testing.md` and `web/README.md`. With this entry `CLAUDE.md` says that the second round is
live, and names this entry.

**The branches.** main contains `page-fixes` and `page-fixes-2`: neither has a commit that main lacks, on my
Mac and on GitHub. After this entry is pushed both are deleted in both places, as I said in (6). The branch
`launch` on my Mac is not part of this and stays as it is.

**What waits for me** is unchanged: the drawing of the chart with one forecast on file, where the hour's label
is written over the unit, and the three points of (2).

## 2027-01-01 — the report of 8 January runs without any AI: I run it by hand, once; its words for every case; the tag v2.0 comes right after it

**The reason** (Vaibhav, 1 January 2027). From 4 January I have no Claude, and I am not sure about Claude Code.
So the report of rule L must run without any AI: I type a few commands myself. Everything it needs is prepared
now and tested on made-up numbers. Nothing of the live service changes, and no word on the page.

**a. The report, as decided before the launch** (2026-12-18 (16), 2026-12-21 (5), 2026-12-23 (3),
2026-12-25 (3)).

- The hours are Nigdi's target hours from 24 December 2026 00:00 to 6 January 2027 23:00 Indian time: 336
  hours.
- An hour counts if Nigdi's model wrote a forecast for it and OpenAQ gives a final value above 0 and below
  985.
- The truth is OpenAQ's final values, not our table. They are asked once and frozen outside git before any
  miss is worked out.
- Our own forecasts for these hours are exported from our table and frozen in git.

**b. New: I run it myself, by hand,** on 8 January 2027 or on a later day. It runs once.

- The script refuses to run before 8 January 2027, 00:00 Indian time, and it refuses a second run.
- It has a dry run that I can start on any day. The dry run checks that `.env` has what is needed, that the
  database answers, and how many forecasts are in the window. It works out no miss.
- The script needs no Docker. It prints no reading and no secret. If any step fails, it changes nothing.

**c. New: with fewer than 24 counted hours the report gives counts only, and no average.** That is the page's
rule of 24 (2026-12-24 (6)): over a few hours an average, with the forecasts that are public, gives single
readings away.

**d. New: the README's words for each case.** They are fixed here. On the day the script fills in numbers
only. A place for a number stands in braces.

Until the report is run, the README says:

> **The report has not been run yet.** Vaibhav runs it by hand, once, on 8 January 2027 or on a later day ([docs/runbook_8_jan.md](docs/runbook_8_jan.md)). With fewer than 24 counted hours it gives counts and no average.

After the run, every case begins with the same sentences:

> **The report was run on {day}** ([results/rule_l.txt](results/rule_l.txt)). Of the 336 hours, Nigdi's model had written a forecast for {forecasts}.

With one counted hour or more, this follows:

> For {counted} of them OpenAQ gave a final value that counts, above 0 and below 985.

24 counted hours or more. Then the averages follow:

> Over these {counted} hours the forecasts missed by {mae} µg/m³ on average, and forecast minus reading was {bias} on average. The 80% band held {inside} of the readings and was {width} µg/m³ wide on average.

and after them one of two sentences about "same as now", which needs a final value 24 hours before the hour
too. If 24 or more of the counted hours have one:

> For {both} of these hours OpenAQ also gave a value that counts for the hour 24 hours before. On those the forecasts missed by {mae_both} and "same as now" by {same}.

If fewer than 24 have one:

> For {both} of these hours OpenAQ also gave a value that counts for the hour 24 hours before. That is fewer than 24, so no average is given for "same as now".

Fewer than 24 counted hours, but at least one. Then this follows, and no number about the forecasts:

> That is fewer than 24, so the report gives counts and no average: over so few hours an average would give single readings away.

No counted hour. Then the first sentences are followed by:

> For none of them did OpenAQ give a final value that counts, above 0 and below 985. So the report gives counts and no average.

One more number in the README changes on the day: how many files `python -m aqi.frozen` checks, because two
files are frozen by the run.

**e. New: the tag v2.0 is set after the report is pushed.** The repair of the early-saved hours and the move
of the 13 live files are not part of v2.0. The README names them as not built. This changes the order of
four earlier entries:

- 2026-12-18, first entry: the repair was to come "before the tag v2.0". It comes after the tag now.
- 2026-12-18 (16), last sentence: the same.
- 2026-12-21 (5): the repair, and with it the small gap in "stored before its hour", were to be closed
  before the tag v2.0. Both come after the tag now.
- 2026-12-23 (3): what waited was "the report, the repair, the tag". It is now: the report, then the tag.
  After the tag, and not part of v2.0: the repair, the decision on `/stats` and the move of the 13 live files,
  which stay with the API's deploy in January (2026-12-24 (5), 2026-12-25 (8)).

It also changes 2026-12-18 (16) and 2026-12-23 (3) in one more point, through b: the check was fixed on
8 January alone. It may now also be a later day, and the report says on which day it was run.

**How this is read for the build, for me to confirm when I see the result.**

- **One run does all of it**, in this order: export our forecasts; ask OpenAQ once; write both files and
  work out their sha256; only then work out any miss; then write the result file, the README's words, the
  lines in `data/SHA256SUMS` and `data/README.md`, and a log entry. 2026-12-18 (16) wanted the sha256 in the
  log and in `data/SHA256SUMS`, committed and pushed, before any error is worked out. On a day without any
  AI there is one run and one commit: the fingerprints are committed together with the result. That the
  files are frozen before any miss is worked out is held by the script's order, and by a test of that order.
- **The files.** The script is `aqi/rule_l/rule_l.py`: `python -m aqi.rule_l.rule_l --dry-run` and `--run`.
  OpenAQ's values go to `data/rule_l/openaq_12236457.csv`, which git ignores. Our forecasts go to
  `data/rule_l_forecasts_12236457.csv`, which is in git: forecasts only, no measured value. The result is
  `results/rule_l.txt`: counts and averages, and no single reading and no single miss.
- **What OpenAQ is asked:** Nigdi's hours from 23 December 2026 00:00 to 6 January 2027 23:00 Indian time.
  That is the 336 hours and the 24 before them, which "same as now" needs.
- **The numbers**, with 24 counted hours or more: the MAE, the average of forecast minus reading, the share
  of readings inside the 80% band and the band's average width, as in the live record. "Same as now" says
  that an hour will be like the hour 24 hours before. It is worked out on the counted hours whose hour
  24 hours before also has a final value above 0 and below 985, with the model's MAE on the same hours beside
  it. The rule of 24 holds for that average too. Misses are written with three decimals, shares with three,
  the width with one, and the README carries them as the result file has them.
- **Also in the result file, as 2026-12-25 (3) said:** the table that was worked out on 25 December
  (`docs/data_quality.md`), span by span, beside the hours that really got a forecast. Counts only.
- **If a step fails,** nothing in the repository is changed. One thing can stay: once OpenAQ has answered,
  its values are on my Mac, outside git, with their sha256. A second try reads that file and does not ask
  OpenAQ again. So OpenAQ is asked once, also when a later step failed.
- **The refusals:** before 8 January 2027, 00:00 Indian time; when `results/rule_l.txt` is there already;
  when one of the files it will write has a change that is not committed; and anywhere but on the branch
  main.
- **The log entry of the day** is written by the script from this form, with the day, the two sha256 and the
  counts filled in:

  > ## {date} — the report of rule L is run: Nigdi's live forecasts against OpenAQ's final values
  >
  > **Run once, by hand** (Vaibhav, {day}), with `python -m aqi.rule_l.rule_l --run`, as fixed on 1 January 2027 (2027-01-01).
  >
  > **Frozen before any miss was worked out.** OpenAQ was asked once, on {asked}, for Nigdi's hours from 23 December 2026 00:00 to 6 January 2027 23:00 Indian time. That file stays out of git. Our own forecasts for the 336 hours were exported from the table of forecasts.
  >
  > `{sha_values}  data/rule_l/openaq_12236457.csv`
  >
  > `{sha_forecasts}  data/rule_l_forecasts_12236457.csv`
  >
  > **The counts.** Of the 336 hours, {forecasts} have a forecast of Nigdi's model, and {counted} of those have a final value above 0 and below 985.
  >
  > **The result** is in `results/rule_l.txt` and in the README, in the words fixed on 1 January 2027. {case}
  >
  > **What comes next:** the commit and the push of the report, then the tag v2.0 (`docs/runbook_8_jan.md`).

  The last sentence of "The result" is one of three: "With {counted} counted hours the report gives
  averages.", "With {counted} counted hours, fewer than 24, the report gives counts and no average.", or
  "No hour counts, so the report gives counts and no average."

**The rules of this round.**

- This entry comes before any code. Then the script, with tests on made-up numbers for every case.
- `docs/runbook_8_jan.md` says every command of the day in simple words, what I should see, how I check the
  result myself, and what to do when a step fails.
- Nothing of the hourly job's 16 files and nothing of the eleven paths that deploy the API. No deploy.
- The work is on the branch `report-8-jan`. Nothing is pushed and nothing is merged until I have seen it.

## 2027-01-01 (2) — the report script is built on the branch `report-8-jan`: what was built, what was checked, and what waits for me

**Built, for me to look at. Not pushed, and not merged.** The branch `report-8-jan` is on my Mac alone.
Against main it changes 11 files: two in `aqi/rule_l/`, `tests/test_rule_l.py`, `tests/test_readme.py`,
`docs/runbook_8_jan.md`, `docs/testing.md`, this log, `README.md`, `CLAUDE.md`, `data/README.md` and
`.gitignore`. None of the eleven paths that deploy the API is among them, none of the hourly job's 16 files,
and nothing of the page. Nothing is deployed.

**What was built.**

- **The script,** `aqi/rule_l/rule_l.py`, as the first entry of today describes it. `--dry-run` for any day,
  `--run` once.
- **The README** has the place for the report's words. Until the run it says that the report has not been
  run. It names the new order: the report, then the tag v2.0, and after the tag the repair of the early-saved
  hours and the move of the 13 live files.
- **`data/README.md`** has the table for the frozen forecasts, and `.gitignore` lets that one file into
  git. OpenAQ's values stay in `data/rule_l/`, which git ignores.
- **The runbook,** `docs/runbook_8_jan.md`: every command of the day, what I should see, how I check the
  result, the commit, the push, the tag, and what to do when a step fails.
- **23 tests** on made-up numbers, in `tests/test_rule_l.py`. They try every case, every refusal, a failure
  at each step and the dry run, on copies of the real README, the real list of frozen files and the real log.

**The dry run was run twice on 1 January, each time with my yes.** It changed nothing.

- Everything the run needs is there. The database answers through `API_DATABASE_URL`, the role that can only
  read. OpenAQ answers with my key.
- One line said NO, as it should on a branch: the branch is not main.
- Nigdi's model had 5 forecasts in the window, for 29 December 15:00 to 30 December 16:00. Nine of the 14
  days were over. So the report may well come out as in c: counts and no average.
- After the first run the dry run was made stronger: it reads our forecasts with the run's own question and
  puts them through the run's own check. The second run tried that on the real table: each forecast is as
  the run needs it.

**Checked on 1 January, on the last commit before this entry (cec6024), in a clean copy of the committed
files.**

- Python: 596 passed, none skipped, with a local Postgres. 573 were there before and 23 are new, all in
  `tests/test_rule_l.py`. The lint is clean, the old page is up to date with `page/`, and the README's tables
  of December are as the script writes them.
- **Four rehearsals of the real run,** each in a clean copy, on made-up forecasts and made-up values: 200
  counted hours; 30 counted hours of which too few have a value 24 hours before; 5 counted hours; none. In
  each the run ended well, and git saw exactly the six files that the runbook names. Then OpenAQ's values were
  taken out of the copy, because CI does not have them, and every Python test was run on that state: 596
  passed each time. So the tests that CI runs after my push on the day pass in every case.
- **The rehearsals found a fault before the day.** On the state after the run one new test failed, in all
  four cases: it put its copy back a second time, and its helper could not do that. The script was right. The
  helper is repaired and has a test. Without the rehearsals CI would have been red after the push of the
  report, on a day without help.
- The frontend's checks were not run: nothing under `web/` changed.

**What went wrong on the way, and is not from this work.**

- My plain run of all tests takes ten minutes on my Mac, not two as the runbook first said. The runbook now
  names a short set of 91 tests, half a minute, which are the tests that read the files the run changes.
- For a while the Mac was under heavy load from programs that are not part of this work. One test of the
  API failed once in a slow rehearsal: it sets its hours when its file is read and allows about three minutes
  until they are checked. The check now runs that file first. It passed in every run after that.

**What could not be checked.** The real run itself: it runs once. Tried for real are the settings, the
connection to the database, the reading of our forecasts and the key for OpenAQ. Not tried for real: the one
question to OpenAQ for the hours, which goes through the same code as the hourly job's question every hour,
and the writing of the real files, which was tried on copies and in the rehearsals.

**What waits for me.**

- My yes or no to the points under "How this is read for the build" in the first entry of today. Above all:
  the fingerprints are committed together with the result, where 2026-12-18 (16) wanted them committed and
  pushed before any error is worked out.
- The merge into main. It starts CI, and CI puts the same page up again: no file under `web/` changed.
- On 8 January or later: the runbook.

## 2027-01-01 (3) — my answers on the report script; no sentence may be left untrue after the run and after the tag, so the run changes two more places; the key in the runbook

**My answers** (Vaibhav, 1 January 2027), to the readings that the first entry of today asked me about.

- **One run and one commit: yes.** The fingerprints are in the same commit as the result. The report decides
  nothing, and I am alone on that day. This changes 2026-12-18 (16), which wanted the sha256 committed and
  pushed before any error is worked out. What stays of it: both files are frozen before any miss is worked
  out. The script's order holds that, and a test of that order.
- **The run works on the branch main only: yes. OpenAQ is asked for 360 hours: yes.** Those are the 336 hours
  and the 24 before them.
- **The README's words for each case** I read first. They are not confirmed yet.

**The key, in the runbook.** With a `401` from OpenAQ the runbook told me to make a new key. It must not: the
hourly job on GitHub uses the same key. The runbook now says: copy the key from my OpenAQ account into `.env`.
If a new key is ever made, the secret `OPENAQ_KEY` in GitHub must be changed too. That is my click in GitHub's
settings.

**No sentence may be left untrue after the run and after the tag.** I asked whether any sentence in the README,
in `CLAUDE.md` or in `docs/` would be untrue then, and ruled: if so, the run's own changes cover it, with a
test.

What a plain search found. It read the README, `CLAUDE.md` and every document in `docs/` but two: this log,
whose entries are dated, and the runbook of the day, which is for the hours before the run. The page's words
and the API's words do not name the report or the tag.

- The README, under "What is not built or not finished": "The order of what is left: first the report …;
  then the tag v2.0 …". After the run the report is not left, and after the tag the tag is not.
- `CLAUDE.md`, under "What waits": point 1, the report. After the run it does not wait.
- Nothing else would be untrue after a run on 8 January. A few sentences are worded more carefully now,
  because they would be untrue on a later day, after the tag, or after my own dry run: see below.

So the run changes two more places, **in words that are fixed here**. On the day the script fills in the day
and nothing else. The run then writes seven files: the six of before, and `CLAUDE.md`. This adds to d of the
first entry of today.

The README, what is left. Until the run, as it is now:

> The order of what is left: first the report of 8 January 2027, which Vaibhav runs by hand with `aqi/rule_l/rule_l.py` ([the part on Nigdi](#transport-nagar-nigdi-since-23-december-2026) says whether it has been run); then the tag v2.0, which is set when the report is pushed. The repair of the early-saved hours and the move of the 13 live files come after the tag ([docs/decisions.md](docs/decisions.md), 2027-01-01).

After the run:

> The report of 8 January 2027 is run: Vaibhav ran it by hand on {day}, with `aqi/rule_l/rule_l.py` ([the part on Nigdi](#transport-nagar-nigdi-since-23-december-2026) says what it found). The tag v2.0 is set when the report is pushed and the checks on GitHub are green: the list of tags on GitHub shows whether it is there. What is left comes after the tag and is not part of v2.0: the repair of the early-saved hours and the move of the 13 live files ([docs/decisions.md](docs/decisions.md), 2027-01-01).

`CLAUDE.md`, point 1 of what waits. Until the run, as it is now:

> 1. The report of rule L: Nigdi's live numbers for 24 Dec 2026 to 6 Jan 2027, against OpenAQ's final values. Vaibhav runs it himself, by hand and without any AI, once, on 8 Jan 2027 or on a later day: `python -m aqi.rule_l.rule_l --run` (`docs/runbook_8_jan.md`; "2027-01-01", which fixed the script, the README's words for every case and the rule of 24 counted hours). Never start `--run`, not for him and not to try it: it asks OpenAQ once and writes the result. `--dry-run` changes nothing, but ask first: it reads the cloud database. `results/rule_l.txt` is there once the report has been run.

After the run:

> 1. The report of rule L is run: Vaibhav ran it by hand on {day}. Nigdi's live numbers for 24 Dec 2026 to 6 Jan 2027 against OpenAQ's final values are in `results/rule_l.txt` and in the README, and the log has an entry of that day. It runs once: never start `--run` again. Never delete or change `data/rule_l/`: it holds OpenAQ's frozen values, outside git.

**The tag.** The run cannot know whether the tag is set: I set it after the push. So what the run writes about
the tag is true before the tag and after it. It says when the tag is set and where to see whether it is there.

**Worded more carefully now, not by the run.** Each is true before and after:

- The README, "The truth": OpenAQ's final values are asked "once on the day the report is run". It said "on
  the day of the check", which is 8 January alone.
- `CLAUDE.md`: the heading of what waits says where to see that a point is done. Point 2 says that the tag
  is done once `git tag` shows it. Point 3 says "until the repair, hours are saved as they are now", where it
  said "until the report is done".
- `docs/testing.md`: the dry run "was first run on 1 January 2027", where it said "run twice on 1 January".
  I will run it myself too. And the report is "run by hand, once", where it said "which Vaibhav runs".
- `docs/data_quality.md`: "The report of 8 January compares this table with what happened", where it said
  "On 8 January the report compares".

**How this is read for the build, for me to confirm when I read the words.** The words above are drafted for
me. They are not mine until I have read them.

- The two new places have marks in their files, as the place for the report's words has. If a mark is
  missing, the run stops before it changes anything. It does not look at the words between the marks: it
  writes the words fixed above.
- The dry run has three more lines: `CLAUDE.md` is there, and each of the two places is there.
- A new test holds, on a copy after a made-up run and on the repository itself, that the two places carry
  the words of their state, and that the README, `CLAUDE.md` and the documents do not say any more that the
  report has not been run, that it is left, or that the tag is not set. It knows the sentences found today.
  It cannot know a sentence that nobody has written yet.

**The route**, as for the two rounds of the page. Only the branch `report-8-jan` is pushed first, which
deploys nothing. I start CI on it by hand. When it is green, with four jobs and the deploy skipped, main
moves forward to it, fast-forward only, after a look at the clock, and is pushed. Then I do parts 1 and 2 of
the runbook myself, by hand.

## 2027-01-01 (4) — built and checked after my answers: the run writes seven files, and the branch goes to GitHub

**Built**, as the entry before fixed it. Not on main yet.

- The run writes the two new places in the fixed words, and `CLAUDE.md` is its seventh file. A missing mark
  stops it before anything is changed.
- The dry run has 20 lines that start with `ok` when everything is ready. It had 17.
- One new test: 24 tests for the report, and 597 Python tests in all. It found a sentence that the search
  had missed, a description of a test in `docs/testing.md`. That sentence is true before and after, so the
  test now looks for the exact claim.
- The runbook has the new words about the key, the seven files and the new counts.

**Checked on 1 January, on the commit before this entry (16eae5b), in a clean copy of the committed files.**

- 597 Python tests passed, none skipped, with a local Postgres. The lint is clean, the old page is up to
  date with `page/`, and the README's tables of December are as the script writes them.
- The four rehearsals of the real run on made-up numbers were run again, with 200, 30, 5 and 0 counted
  hours. Each ended well, git saw exactly the seven files, and all 597 tests passed on the state after the
  run, with OpenAQ's values taken out as CI will not have them.
- On my Mac without Docker, as on the day: 548 passed, 49 skipped.

**Two things I asked, and what the files say.**

- The seven files that the run writes are none of the eleven paths that deploy the API (`render.yaml`) and
  none of the hourly job's 16 files.
- The hourly job does not read `data/SHA256SUMS`. That file is read by `aqi/frozen.py`, by
  `aqi/rule_l/rule_l.py` and by four test files, and the hourly job loads nothing from `aqi/`.
- The push of the report on the day does start CI: `data/SHA256SUMS` and the file of our forecasts are not
  documents. CI then puts the same page up again, and the API is not built again.

**What waits for me:** to read the README's words for the three cases and the words of the two new places;
CI on the branch, which I start by hand; then main; then parts 1 and 2 of the runbook, by hand.

## 2027-01-02 — the report script is on main: I confirm the words; the two runs, the times, and what was checked; my own dry run by hand

**The words: confirmed** (Vaibhav, 2 January 2027). I confirm the README's words for the three cases: 24 or
more counted hours, fewer than 24, and none. They are the words of d in the first entry of 1 January. And I
confirm the words of the two new places, as (3) of 1 January fixed them: what is left, in the README, and
point 1 of what waits, in `CLAUDE.md`, each before the run and after it. I read them as they were printed for
me on 1 January. No word was changed. This closes what (3) left open, where it says "They are not confirmed
yet" and "They are not mine until I have read them". They are mine now.

**How the round reached main.** The route was the one of (3) of 1 January. All times here are Indian time.

- 1 January, 17:50: the branch `report-8-jan` was pushed to GitHub, with `424ce1d` as its last commit. That
  deployed nothing, and no run started by itself.
- 2 January, 15:01 to 15:04: CI on the branch, started by me by hand. Run 53278841686 (number 53), on
  `424ce1d`: the four jobs green (the tests on Python 3.12 and on 3.14, the image, the frontend), the deploy
  skipped. The Python tests ran from 15:02:46 to 15:04:48.
- Before the push of main, a look at the clock: the Python tests must not run across a full hour or a half
  hour. It was 15:09. In run 53 they were done less than three minutes after the start of the run, so they
  would end long before 15:30.
- 15:09: main was moved forward from `17aad05` to `424ce1d`, by a fast-forward, and pushed.
- 15:09 to 15:12: CI on main. Run 53279602200 (number 54), on `424ce1d`: all five jobs green. The Python
  tests ran from 15:10:06 to 15:12:21. The deploy job ran from 15:12:27 to 15:12:37.

**Checked.**

- Against the main before it, the round changed 12 paths: none of the eleven that deploy the API, none of the
  hourly job's 16 files, nothing of `web/` and nothing of the old page.
- Before the push, at 15:07: GitHub Pages served the 16 files of the page byte for byte as the build on my
  Mac. The API's first answer was a 429. It was asked again, plainly, 70 seconds later, and at 15:08 it
  reported the commit of the launch, `2f5f93f`.
- After the deploy, at 15:13: the same 16 files, byte for byte, as before the push and as the build. So the
  deploy put the same page up again. No word on the page changed.
- The API was not rebuilt. It still reports `2f5f93f`: asked at 15:13.
- The first two hourly jobs on the new main, at 15:31 and at 16:31, were green: runs number 1542 and 1543,
  both on `424ce1d`.

**My own dry run, by hand.** On 2 January at 16:45 I did parts 1 and 2 of `docs/runbook_8_jan.md` myself, in
a new Terminal window. The dry run showed 20 lines with `ok`, and its last line was "EVERYTHING IS READY for
the real run, apart from the day." That is the last line the runbook names for a day before 8 January.

**The branch.** main contained `report-8-jan`: the branch had no commit that main lacks, on my Mac and on
GitHub. I said to delete it, and on 2 January at about 16:47 it was deleted in both places. GitHub has the
branch main alone. The branch `launch` on my Mac is not part of this and stays as it is.

**This entry** changes `docs/decisions.md` alone. It is pushed only if the tests pass with it, and if the dry
run, started once more on the commit of this entry, says again that everything is ready apart from the day.
The dry run has to come after the commit: it says NO while a file that the run will write has a change that
is not committed, and this log is one of those seven files. A push of this file alone starts no run and
deploys nothing.

**What waits for me:** the report itself, which I run by hand on 8 January 2027 or on a later day, from
`docs/runbook_8_jan.md`; then its commit and its push; then the tag v2.0.
