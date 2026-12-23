# The API

Read-only endpoints over the `forecasts` table, served by FastAPI (`app.py`, queries in
`service.py`). Three at first: `/health`, `/forecast` and `/stats`. `/status` and `/stations` came
later and are described further down. Interactive documentation is generated from the code at `/docs`.

Run it locally:

```bash
uvicorn app:app --reload          # http://127.0.0.1:8000/docs
pytest tests/test_api.py -v       # no database needed
python service.py                 # the answers for Pashan as JSON, straight from the database
```

Times are UTC in ISO 8601 (`...Z`); `/forecast` adds a human-readable IST label per row.

## GET /health

Is the pipeline alive. Always 200; read `status`:

| status | meaning | rule (same as healthcheck.py) |
|---|---|---|
| `ok` | our job runs and data is fresh | last ok run < 12 h ago and newest reading < 6 h old |
| `upstream_lag` | our job runs; OpenAQ/CPCB is behind | newest reading ≥ 6 h old |
| `broken` | our job has not run | last ok run ≥ 12 h ago |

Sections: `pipeline` (last ok run, runs in the last 24 h), `data` (newest reading of the served
sensor), `forecasts` (hours ahead on file, newest target, last issued).

## GET /forecast?sensor_id=12238693

The forecasts on file for hours still ahead, oldest target first. One row per target hour, each
made 24 h before its target by the v1 ridge model, with the 80% residual-ratio band.

| code | when |
|---|---|
| 200 | the served sensor; `forecasts` may be an empty list when nothing is ahead (upstream outage) |
| 404 | a sensor id with no model (only the modelled station is served) |
| 422 | `sensor_id` is not an integer |

Fields per row: `target_time`, `target_time_ist`, `lead_hours` (from now), `point`, `lower`,
`upper` (µg/m³), `issued_at`. Top level: `station`, `model_version`, `horizon_hours`, `band`,
`data_as_of` (the newest reading hour the forecasts used), `generated_at`.

Example row, from the first batch issued on 9 Nov 2026 at 10:17 IST (the Diwali-night forecast):

```json
{
  "target_time": "2026-11-09T17:30:00Z",
  "target_time_ist": "Mon 09 Nov 23:00 IST",
  "lead_hours": 12.7,
  "point": 138.4,
  "lower": 100.3,
  "upper": 193.9,
  "issued_at": "2026-11-09T04:47:12Z"
}
```

Why `lead_hours` is less than 24: readings reach OpenAQ 3–11 h after the hour, so a forecast made
"24 h ahead of its origin hour" is issued later than that. The lead time you actually get is
24 h minus the upstream lag; `/stats` reports the mean.

## GET /stats

The live record next to the figure the model was chosen on:

- `live` — forecasts whose target hour now has a reading, scored as they were issued (never
  revised): `scored_hours`, `mae`, `bias`, `coverage_80`, `mean_width`, and `persistence_mae` on the
  same hours. Grows by about one hour per hour.
- `lead_time` — mean issue delay and mean / minimum lead.
- `availability_7d` — how many of the last 168 hours had a forecast on file (none when a feature
  was missing at issue time).
- `walk_forward` — the Step 8 result from `results/model_comparison.csv`, read out of the model
  file: ridge 8.657 vs persistence 9.357 µg/m³ over 6 folds.
- `trained_on` — rows and dates the live model was fitted on.

When `live.scored_hours` is small the live MAE is noise; the walk-forward number is the one to
quote until a few hundred hours have been scored.

## Design notes

- The served sensor, model version, horizon and band come from `models/v1.json`, so the API cannot
  disagree with what `forecast.py` writes.
- One database connection per request, closed after. Neon's free tier sleeps when idle, so the first
  request after a quiet spell can take about a second. A pool is a v2 item.
- Inputs and outputs are validated by Pydantic models; `/openapi.json` is generated from them.
- No writes, no authentication: everything served is already public data or derived from it.

## Changes with model v2 (13 Nov 2026)

- `/forecast`: every row has a `tier` field: `full`, `day` or `short`, the tier of the model that made it.
  The band is that tier's own 80% band.
- `/stats`: `live_by_tier` (the live record split by tier), `live_by_version` (v1's record stays visible
  next to v2's), `tiers` (each tier's features, the history it needs, and its out-of-sample figures), and
  `walk_forward` is now the cascade's figure from results/tier_comparison.csv: MAE 8.59 against 9.36 for
  persistence on 6,822 hours.
- The served model is the one named in modelfile.py, not a fixed v1 file.

## Reading it from a web page (28 Nov 2026)

A browser lets a page read an answer from another address only if the answer allows it. The rule is
called CORS. Since 28 Nov every answer to a request from a web page carries
`Access-Control-Allow-Origin: *`, so any page may read it. The
[live page](https://vaibhavpanchal9.github.io/pune-aqi/) is the first one that does.

- Nothing is given away. Every answer was public already, and the API takes no cookies and no logins.
- Other sites may only read. A browser that asks first whether it may `POST` is told no (status 400).
- `Server-Timing` is listed in `Access-Control-Expose-Headers`, so a page can show how long the server took.
- A request without an `Origin` header, such as plain `curl`, gets no `Access-Control-Allow-Origin`.

```bash
curl -s -D - -o /dev/null -H "Origin: https://example.org" https://pune-aqi-api.onrender.com/health
```

The setting is one line in `app.py`. Three tests in `tests/test_api.py` hold it in place.

**`GET /status` (added the same day).** The same answer as `/health` under a second name. Content
blockers stop a web page from asking any address that starts with `onrender.com/health`: the
EasyPrivacy list, which Brave and uBlock Origin use, has the rule `||onrender.com/health`. In Brave
the live page could not read `/health`, so it asks `/status`. `/health` stays for `curl` and for
monitors, which no blocker touches.

## Several stations (the routes since 22 Dec 2026; two stations since the launch of 23 Dec 2026)

Which model serves each station comes from `models/live.json`. Since the launch that is Pashan (12238693) with
v2 and Transport Nagar-Nigdi (12236457) with its v3. Asked without a station, every route answers for Pashan,
so every answer for Pashan is what it was (docs/decisions.md, 2026-12-18 (15) and 2026-12-23 (2)).

- **`GET /stations`** lists the served stations, the default one first:
  `{"default": 12238693, "stations": [{"sensor_id", "station", "model_version", "weather"}]}`. `weather` is the
  field the model reads, `previous_day1` or `previous_day2`, or `null` for a model without weather.
- **`GET /forecast?sensor_id=`** and **`GET /stats?sensor_id=`** answer for every served station, each from its
  own model; any other station gets 404. Without `sensor_id` both answer for Pashan, as before.
- **`GET /health?sensor_id=`** and **`GET /status?sensor_id=`** (since 23 Dec 2026) answer for a served station
  too: the job is the same for all, `data` is that station's newest reading, and `forecasts` is what that
  station's served model has on file (`hours_ahead_on_file`, `newest_target`, `last_issued`). So `status` can be
  `upstream_lag` for one station and `ok` for another. Any other station gets 404, a `sensor_id` that is not a
  number 422. Without `sensor_id` both answer for Pashan, as before.
- **`/stats` → `live_by_version`** lists every version that wrote for the station.
- **A station's model can have one tier only.** Nigdi's has the full tier alone, so it has no forecast for an
  hour whose readings are not all there, and `/forecast` then has holes or an empty list. `/stats` → `live` has
  `scored_hours: 0` and empty numbers until its first forecast has been checked.
- **Changed on 22 Dec 2026:** `/stats` used to ignore a `sensor_id`; now it answers 404 for a station that is
  not served and 422 for one that is not a number, as `/forecast` always did.

## Which commit the API runs (live since 22 Dec 2026)

`/health` and `/status` have a field `commit`: the git commit the running API was built from, as Render sets it
for every build (`RENDER_GIT_COMMIT`), or `unknown` where it is not set, for example on a laptop. After a push
that rebuilds the API, `/status` must name the new commit; until it does, the old build still answers.
