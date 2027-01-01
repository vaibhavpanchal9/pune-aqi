# pune-aqi — PM2.5 forecasts for Pune, 24 hours ahead, running live

[![ci](https://github.com/vaibhavpanchal9/pune-aqi/actions/workflows/ci.yml/badge.svg)](https://github.com/vaibhavpanchal9/pune-aqi/actions/workflows/ci.yml)

Every hour this project collects PM2.5 readings from 13 air-quality stations around Pune, forecasts
the next day for two of them with a range around each number, stores every forecast before the actual
is known, and serves it through a public API and a live page.

**Live page:** https://vaibhavpanchal9.github.io/pune-aqi/ (the next day hour by hour, the range around
each number, and the record so far)

**Live API:** https://pune-aqi-api.onrender.com/docs (free hosting: the first request after a quiet
spell can take up to a minute)

| | |
|---|---|
| **Data** | 150,000+ hourly readings since February 2025 from 13 reference-grade stations (CPCB / MPCB / IITM), through OpenAQ. Collected every hour, unattended, since 26 October 2026. |
| **Model** | Ridge regression on a station's own past: lags, rolling means, time of day and season. 24 hours ahead, with an 80% band. Each of the two stations has a model of its own. |
| **Accuracy** | Pashan: 7.3% better than "same as now" over 48 test weeks (MAE 8.91 against 9.61 µg/m³), and the 80% band held 81% of the actuals. Transport Nagar-Nigdi: 13.2% better as the mean of its six test windows (15.092 against 17.382), and its band held 76.4% of the actuals. |
| **Live record** | Each forecast is written once and scored when the actual arrives. The running record is public at `/stats` and on the live page. |
| **Engineering** | PostgreSQL, FastAPI, Docker, CI on every push of code to main, more than 500 automated tests, 49 of them against a real Postgres. |

Where the models lose is in this README too: [Pashan's](#where-it-loses),
[Nigdi's](#where-nigdis-model-loses-and-what-is-not-known-yet), and
[what is not built or not finished](#what-is-not-built-or-not-finished).

## How it works

```mermaid
flowchart LR
    S["Scheduler<br/>every hour"] --> J["GitHub Actions job<br/>ingest.py, forecast.py"]
    O[("OpenAQ v3 API")] -->|new readings| J
    J -->|readings, forecasts,<br/>one row per run| D[("Postgres<br/>on Neon")]
    D -->|read-only role| A["FastAPI on Render<br/>Docker image"]
    A --> U["/forecast  /stats  /health  /stations"]
    U -->|read by| P["Live page<br/>on GitHub Pages"]
```

1. **Collect.** `ingest.py` asks OpenAQ for the last 72 hours of every station and saves what is new.
   The primary key throws away what is already there, so the job can run as often as it likes. Every
   run leaves a row in `ingestion_runs`, and `healthcheck.py` tells "our job broke" from "the source
   is late".
2. **Forecast.** `forecast.py` builds the features for the newest hours and applies each station's
   model file. `models/live.json` names them: `models/v2.json` for Pashan and
   `models/v3_12236457.json` for Transport Nagar-Nigdi. Each new reading gives one forecast for the
   same hour of the next day, if the older readings the model needs are there. A station's data
   arrives about 4 hours late, so with no holes in the readings about 20 hours of forecasts are
   ahead of the clock.
3. **Store.** A forecast is written once. A later run cannot change it, so the live accuracy is the
   accuracy of what was really said at the time.
4. **Serve.** `app.py` reads the database through a role that can only read. It answers for both
   stations, and for Pashan when no station is named.
5. **Show.** The page is a React project in `web/`, served by GitHub Pages as plain files. The reader's
   browser asks the API its four questions, and the page draws the answers. It has no server of its own.

## Try it

In a browser: the [live page](https://vaibhavpanchal9.github.io/pune-aqi/). From a terminal:

```bash
curl https://pune-aqi-api.onrender.com/forecast    # the hours ahead: point, lower, upper, issued when
curl https://pune-aqi-api.onrender.com/stats       # how the forecasts already made have turned out
curl https://pune-aqi-api.onrender.com/health      # is the pipeline alive, is the data fresh
curl https://pune-aqi-api.onrender.com/stations    # the stations that have a forecast
curl "https://pune-aqi-api.onrender.com/forecast?sensor_id=12236457"    # the same for Transport Nagar-Nigdi
```

Without `sensor_id` the first three answer for Pashan. Every field is described in
[docs/api.md](docs/api.md).

## Results

This section is about Pashan's model, as tagged in v1.0. The second station's test is in
[December 2026](#december-2026-a-weather-test-and-eight-more-stations).

Every number in this section comes from one frozen data file: 10,225 usable hours of the
Panchawati_Pashan station through 11 November 2026. The run of all eight evaluation scripts on it is
kept whole in [results/frozen_run_2026-11-11.txt](results/frozen_run_2026-11-11.txt), and the later
checks use the same file.

**How it was tested.** Walk-forward: train on everything before a window, test on the next 8 weeks,
six times over, with a 24-hour gap between the two. That is 48 weeks, 11 December 2025 to
11 November 2026, and 5,532 forecasts the model had never seen. The score is MAE, the average size of
the error in µg/m³. The yardstick is persistence: "tomorrow at this hour = now".

### The model against simpler and fancier ones

Mean MAE over the six test windows, best first ([results/model_comparison.csv](results/model_comparison.csv)):

| Forecaster | MAE |
|---|---|
| **Ridge regression, all 21 features** | **8.91** |
| Ridge without the calendar features | 8.96 |
| Average of ridge and gradient boosting | 9.10 |
| Persistence (the yardstick) | 9.61 |
| Gradient boosting, best of five variants | 9.73 |
| Mean of the last 24 hours | 11.01 |
| Usual value for that month and hour | 11.66 |
| Same hour last week | 13.63 |

A straight line through the lags beats every gradient-boosting variant here. Trees cannot go beyond
the values they were trained on, and the winter window is higher than the months before it: there
boosting scored up to 21.85 where persistence scored 15.98.

| Test window | Ridge | Persistence |
|---|---|---|
| 1: 11 Dec to 3 Feb (winter) | 16.27 | **15.98** |
| 2: 5 Feb to 1 Apr | **9.76** | 10.70 |
| 3: 2 Apr to 27 May | **8.57** | 9.84 |
| 4: 28 May to 22 Jul | **4.73** | 5.21 |
| 5: 23 Jul to 16 Sep | **4.47** | 5.29 |
| 6: 17 Sep to 11 Nov | **9.66** | 10.66 |
| Mean | **8.91** | 9.61 |

### The band

A forecast of 60 is more useful as "60, and between 45 and 85 eight times out of ten". The band is a
share of the forecast, so it is narrow on a clean day and wide on a bad one. Its two edges come from
the model's relative errors on the 8 weeks before it was fitted
([results/intervals.csv](results/intervals.csv)).

| Band | Share of actuals inside (target 0.80) | Worst and best test window |
|---|---|---|
| **Share of the forecast (used)** | **0.814** | 0.721 to 0.871 |
| Fixed width | 0.791 | 0.522 to 0.964 |
| Quantile regression | 0.701 | 0.600 to 0.786 |

![Two weeks of forecasts next to what was measured](figures/forecast_example.png)

The picture is an ordinary fortnight from the newest test window, 22 September to 6 October 2026. It
was chosen by a rule and not by eye: the most recent 14 days in which at least 80% of the hours have a
forecast. On it the MAE is 7.51 against 8.21 for persistence, and 77% of the actuals are inside the
band. A break in a line is an hour with no forecast or no reading.

Three later checks, all kept in the repo:

- **Would sizing the band from more recent errors be better?** Eight ways were compared under a rule
  written down before the numbers were seen. None earned a switch
  ([results/band_calibration.csv](results/band_calibration.csv)).
- **Is the band the right width at every level?** No. It is a share of the forecast, and in bad air
  that makes it wider than it needs to be. Of the forecasts made at 90 µg/m³ or more it held 94% of
  the actuals; of those made under 30, 79% ([results/error_direction.csv](results/error_direction.csv)).
- **How far can one week stray?** Over the year the band holds 0.81, but 5 of 36 single test weeks
  were under 0.70, and 1 of 19 fortnights ([results/band_weekly.csv](results/band_weekly.csv)).

![The band one week at a time](figures/band_weekly.png)

### When the data has holes

The full model needs a complete week of history, and on its first live day one gap silenced it for a
day. Two smaller models now stand behind it: one needs 24 hours of history, one needs 3. The richest
model whose inputs are all there makes the forecast, and each forecast records which one it was
([results/tier_availability.csv](results/tier_availability.csv),
[results/tier_comparison.csv](results/tier_comparison.csv)).

| Models allowed | Test hours with a forecast |
|---|---|
| Full only | 73.3% |
| Full, then the 24-hour model | 85.5% |
| Full, then 24-hour, then 3-hour | 90.6% |

The extra hours cost nothing in accuracy: MAE 8.59 with all three, against 8.60 for the full model on
its own hours. On the hours only they could serve, both smaller models still beat persistence (7.89
against 9.08, and 10.15 against 10.67).

### Where it loses

This list is Pashan's. Nigdi's is
[further down](#where-nigdis-model-loses-and-what-is-not-known-yet).

- **Winter.** In the winter test window the ridge does not beat persistence (16.27 against 15.98), and
  in January it loses.
- **Bad-air hours.** In the hours that turned out at 90 µg/m³ or more, the ridge is worse than
  persistence (27.47 against 22.99, [results/error_analysis.csv](results/error_analysis.csv)), and the
  80% band holds 74% of the actuals ([results/error_direction.csv](results/error_direction.csv)).
  These are 253 of the 5,532 test hours, 4.6%, and they are the hours people care about most.
- **No weather.** The model sees only past PM2.5 and the calendar. When the level jumps or drops from
  one day to the next, it cannot see that coming. Weather forecasts were tried in December 2026 and did
  not pass their rule ([The weather test](#the-weather-test)).
- **Two stations of thirteen.** 13 stations are collected and two are served: Pashan, and since
  23 December 2026 Transport Nagar-Nigdi. Seven more were tested and did not pass, and four were left
  out for their missing hours ([Eight more stations](#eight-more-stations)).
- **An untested month.** Six 8-week windows cover 48 weeks. 12 November to 10 December has never been
  a test window.

The week of Diwali 2026 shows the second and third points in one picture. On Monday 9 November at
09:00, the morning after Diwali night, the station read 285 µg/m³. The forecast made a day earlier
said 77, with a band reaching up to 113. The model can only react once a spike is in its own inputs,
and that is a day too late. The breaks are real holes: only 62 of that week's 168 hours have both a
forecast and a reading.

![Diwali week: the forecast a day ahead and what was measured](figures/forecast_diwali.png)

**Why it loses there.** The model bets that bad air will ease. After a reading of 90 µg/m³ or more
(106 on average) it forecasts 91, and the next day came in at 95.5. With "bad" meaning 90 or more,
three things can happen ([results/error_direction.csv](results/error_direction.csv)):

| When the forecast was made → a day later | Hours | Ridge MAE | Persistence MAE | Actuals inside the 80% band |
|---|---|---|---|---|
| Bad air → cleared | 102 | **16.4** | 31.1 | 96% |
| Bad air → still bad | 148 | 19.9 | **15.1** | 93% |
| Not bad yet → bad air | 105 | 38.1 | **34.1** | 49% |

The first two rows are every forecast made in bad air, and over them the bet pays: 18.5 against 21.6.
The last two are the hours that turned out bad, and over them it does not: 27.5 against 23.0. When a
bad spell arrives, neither forecaster sees it coming: all 105 forecasts were too low, from both, and
half of the actuals were above the band.

Winter is a second problem. In that test window the ridge ran about 5 µg/m³ low whatever level it
started from. With that average error taken out it is level with persistence (15.9 against 16.0), so
the offset accounts for the whole loss. It was the model's first winter, and that may be the reason:
the training data ran from late February to early December. But the autumn window, a time of year the
model had seen, ran 4 low as well, so this is not settled.

## December 2026: a weather test and eight more stations

After v1.0 two things were tried. For each one, the rule that decides was written into
[docs/decisions.md](docs/decisions.md) and committed before the test ran. The test is the one above: six
8-week windows, a 24-hour gap, the same ridge, MAE against "same as now" (persistence). Every number in this
section is in a result file that a script wrote. The three tables are written by
[`readme_tables.py`](aqi/tools/readme_tables.py) into [results/readme_tables.md](results/readme_tables.md), and a test
compares them with this page.

### The weather test

**What was tried.** Pashan's model got 16 more columns: the weather forecast for the hour that is forecast,
and for the hour the forecast starts from. Wind (its speed, and how much of it blows east and north),
temperature, humidity, rain, cloud cover and pressure, as the GFS weather model had forecast them a day
earlier ([Open-Meteo](https://open-meteo.com/), CC BY 4.0). Never the weather that was measured: a forecast
made a day ahead cannot know it, so a test must not use it either.

**The rule, of 13 December.** The weather goes in only if all three hold:

1. the mean of the six windows' MAE is at most 8.733, which is 2% below the model without weather;
2. it is better than the model without weather in at least 4 of the 6 windows;
3. it is not worse in the winter window.

| Window | Scored hours | “Same as now” | Without weather | With weather | Change |
|---|---|---|---|---|---|
| 1: 11 Dec 2025 to 3 Feb 2026, the winter window | 843 | 15.981 | 16.269 | 16.122 | -0.9% |
| 2: 5 Feb 2026 to 1 Apr 2026 | 845 | 10.699 | 9.762 | 9.611 | -1.5% |
| 3: 2 Apr 2026 to 27 May 2026 | 1,063 | 9.837 | 8.575 | 8.451 | -1.4% |
| 4: 28 May 2026 to 22 Jul 2026 | 1,075 | 5.213 | 4.728 | 4.848 | +2.5% |
| 5: 23 Jul 2026 to 16 Sep 2026 | 976 | 5.286 | 4.469 | 4.598 | +2.9% |
| 6: 17 Sep 2026 to 11 Nov 2026 | 730 | 10.660 | 9.665 | 9.805 | +1.5% |
| **Mean of the six windows** |  | 9.613 | 8.911 | 8.906 | -0.1% |

**The result, of 21 December: the weather does not go in.**

- The mean is 8.906 against 8.911. That is 0.1% better, and the rule asked for 2%.
- It is better in 3 of the 6 windows, and the rule asked for 4. It helps a little from December to May and
  hurts a little from June to November.
- In the winter window it is not worse, so the third condition holds. One of three is not enough.
- The test was made at Pashan only. By the rule its answer holds for the other stations too: they were
  tested without weather.
- Nothing was tried afterwards to rescue it: not the forecast of two days earlier, and no other columns.

The whole result is in [results/rule_w.txt](results/rule_w.txt). Before the test, a three-day check with 59
snapshots compared the weather the hourly job could read with the weather the test used, against a limit
fixed beforehand ([results/weather_live_check.txt](results/weather_live_check.txt),
[results/weather_live_field.txt](results/weather_live_field.txt)). It was inside the limit.

### Eight more stations

**What was tried.** The service collects 13 stations in the Pune area. Pashan has had a forecast since v1.0.
Four of the other twelve were left out before any test, because more than a quarter of their hours were
missing in the audit of 28 October: Bhosari, Dhankawadi, Hadapsar and the University
([results/quality_report_2026-10-30.txt](results/quality_report_2026-10-30.txt) has every station's count of
readings). Each of the remaining eight got a model of its own: Pashan's recipe, learned from that station's
readings, without weather.

**The rule, of 13 December.** A station is served only if all three hold:

1. its test has at least 2,000 scored hours;
2. the mean of the six windows' MAE is at least 3% below "same as now";
3. its 80% band holds at least 0.75 of the readings on average, and at least 0.60 in its worst window.

| Station | Scored hours | “Same as now” | Model | Change | Band, average | Band, worst window | Result |
|---|---|---|---|---|---|---|---|
| Mhada Colony | 4,520 | 15.252 | 13.818 | -9.4% | 0.760 | 0.518 (window 2) | fails: the band's worst window |
| Thergaon | 4,193 | 16.602 | 16.206 | -2.4% | 0.704 | 0.535 (window 3) | fails: the MAE, the band's average, the band's worst window |
| Park Street Wakad | 2,438 | 11.582 | 11.160 | -3.6% | 0.764 | 0.469 (window 3) | fails: the band's worst window |
| Revenue Colony-Shivajinagar | 4,566 | 11.256 | 11.434 | +1.6% | 0.762 | 0.645 (window 3) | fails: the MAE |
| Transport Nagar-Nigdi | 2,863 | 17.382 | 15.092 | -13.2% | 0.764 | 0.708 (window 4) | **passes** |
| Katraj Dairy | 2,198 | 8.141 | 8.022 | -1.5% | 0.740 | 0.481 (window 5) | fails: the MAE, the band's average, the band's worst window |
| Gavalinagar | 2,136 | 13.827 | 12.490 | -9.7% | 0.736 | 0.688 (window 3) | fails: the band's average |
| Bhumkar Nagar | 3,123 | 18.459 | 16.749 | -9.3% | 0.744 | 0.691 (window 6) | fails: the band's average |

**The result, of 21 December: one of the eight passes, Transport Nagar-Nigdi.** Its model has run in the
hourly job since 22 December 2026 and writes a forecast for every hour it can. Since 23 December 2026 the
live page and the API show it.

- All eight have enough hours.
- Five beat "same as now" by 3% or more. Three do not: Thergaon, Katraj Dairy, and Revenue
  Colony-Shivajinagar, where the model is worse than "same as now".
- The band is the harder condition: two pass it and six fail. Four stations (Mhada Colony, Park Street
  Wakad, Gavalinagar and Bhumkar Nagar) lose on the band alone. Their forecast beats "same as now" by more
  than 3%, but the range would not hold what it promises.
- Some miss by little: Bhumkar Nagar's band, Thergaon's MAE. The limits were fixed before the test and were
  not moved, and nothing was tried again with other columns.

**How to read Nigdi's numbers.**

- The rule judged the mean of the six windows: 15.092 against 17.382. Over all of its scored hours together
  the numbers are smaller, because the six windows do not hold the same number of hours:

| Station | Scored hours | “Same as now” | Model | Change | Band |
|---|---|---|---|---|---|
| Transport Nagar-Nigdi | 2,863 | 13.098 | 11.333 | -13.5% | 0.757 |

- One window weighs heavily in that mean. In window 6, 17 September to 11 November, the MAE is 45.250; in
  the other five it is between 4.828 and 14.849. That window holds the Diwali weekend.
- In its winter window Nigdi's model loses to "same as now": 14.849 against 14.170.
- Nigdi has the full model alone, because nothing else was tested there. A forecast needs ten of the
  station's readings: the newest one, and those of 1, 2, 3, 6, 12, 24, 48, 144 and 168 hours before it. When
  one is missing in a gap of more than 3 hours, there is no forecast for that hour, so Nigdi has many hours
  without one. Pashan has two smaller models for such hours
  ([When the data has holes](#when-the-data-has-holes)).
- Some windows are thin. Gavalinagar's first has 135 scored hours, and a window counts the same in the mean
  whether it has 135 hours or 1,001.

Every window of every station is in [results/rule_s.txt](results/rule_s.txt) and
[results/rule_s_folds.csv](results/rule_s_folds.csv).

## Where Nigdi's model loses, and what is not known yet

Transport Nagar-Nigdi is served by `models/v3_12236457.json`. "v3" is Pashan's recipe learned from Nigdi's own
readings: the same 21 columns, the same ridge, and a band cut the same way, from 5,462 hours up to
11 November 2026. It has the full model alone. It passed rule S
([Eight more stations](#eight-more-stations)), and this is where it loses.

- **Winter.** In its winter test window it lost to "same as now": 14.849 against 14.170. Pashan's model lost in
  its winter window too. Both run live in winter now.
- **The band held less than it aims at.** The band aims at 0.80. In the test it held 0.764 as the mean of the
  six windows and 0.757 over all scored hours, and it was under 0.80 in five of the six windows. The rule asked
  for 0.75, so it passed.
- **The range on the live page is wide, and it has never been scored.** The live model's band is cut from its
  errors in the last 8 weeks it learned from, 17 September to 11 November 2026: 243 hours, with the Diwali
  weekend and the start of the smoky season in them. So it is wide, and wider above the forecast than below.
  For a forecast of 60 it runs from 39 to 116; with Pashan's numbers it would run from 45 to 85. The test
  tried the recipe six times, each time with a band cut from the 8 weeks before the window. This last band had
  no later hours left to be tried on. Pashan's band was in the same place when it went live. Only the live
  record can show what it holds.
- **Many hours have no forecast.** A forecast is made from ten of the station's readings: the newest one, and
  those of 1, 2, 3, 6, 12, 24, 48, 144 and 168 hours before it. A gap of up to 3 hours is bridged with the last
  reading before it. When one of the ten is missing in a longer gap, that hour gets no forecast. So one long
  gap in the readings leaves holes in the forecasts for more than a week: on the next day, and again 2, 3, 7
  and 8 days after the gap. Nigdi's readings have many gaps. Of the 15,173 hours in the file the model learned
  from, 5,462 had all ten readings and a reading a day later to check against. At Pashan it is 10,225 of
  15,173 ([results/station_features.txt](results/station_features.txt)). Pashan has two smaller models for
  such hours ([When the data has holes](#when-the-data-has-holes)). Nigdi has none, because only the full
  model was tested there.
- **The first live day showed it.** On 23 December 2026 the station sent no readings from the early morning
  into the afternoon. The model wrote no new forecast that day. The forecasts it had written the day before
  were for hours in that gap, so by the evening none of them could be checked
  ([docs/decisions.md](docs/decisions.md), 2026-12-23 (3)).
- **The live record is days old.** It starts on 23 December 2026. A live forecast also starts from the first
  value the job saved for an hour, which is often not the final one
  ([The early-saved hours](#the-early-saved-hours)). The test started from final values. So the live numbers
  can be a little worse than the test's.

Not known yet:

- what the live band holds, and how the model does in a live winter. The report of 8 January 2027 is there
  to say it for its 14 days ([below](#transport-nagar-nigdi-since-23-december-2026));
- how often a live hour gets a forecast. Rule S scored the hours that had every reading. No script has counted
  how many hours of a live week those are;
- where inside its hours the model loses. Pashan's errors were taken apart by level and by direction
  ([Where it loses](#where-it-loses)). Nigdi's were not;
- whether smaller models would help at Nigdi as they do at Pashan. That needs a test of its own;
- what the early-saved hours cost at Nigdi. They were measured at three other stations.

## The live record

The numbers above are a replay of the past. The live record is the forecasts the running service
actually issued, each stored before its hour arrived. The current numbers are always on the
[live page](https://vaibhavpanchal9.github.io/pune-aqi/) and at
[/stats](https://pune-aqi-api.onrender.com/stats), and for Nigdi at
[/stats?sensor_id=12236457](https://pune-aqi-api.onrender.com/stats?sensor_id=12236457). The reasoning
behind each step is in [docs/decisions.md](docs/decisions.md).

### Pashan

On 29 November 2026, the day set for the live checkpoint, for the model that has been live since
13 November ([the printout of that moment](results/live_2026-11-29.txt)):

- **348 scored hours of the full model:** MAE 15.77 against 16.91 for persistence, 6.7% lower. Both
  are almost twice the test's (8.60 and 9.31 on the same tier): mid to late November was never in a
  test window, and these weeks change more from one day to the next.
- **The band:** 73% of actuals inside (253 of 348), against a target of 80%. It was 66% after the
  first week and 72% on 22 November. On 20 November a line was drawn for this day: under 70% after
  two weeks would be unusual, because only 1 of the test's 19 two-week stretches fell that low. 73% is
  inside what the test showed, and still short of the target. 61 of the 95 misses fell on six days
  whose average was 14 to 24 µg/m³ away from the forecast.
- **Availability:** a forecast for 163 of the last 168 hours. The 5 without one were on the morning of
  29 November: the station's readings paused the day before, and a forecast needs recent readings.

### Transport Nagar-Nigdi, since 23 December 2026

Nigdi's record starts with the launch, with nothing checked. Until a week or two of hours have been checked,
its numbers say little.

**The report after 14 days (rule L).** Rule L was written on 13 December, before the tests. After 14 live days
a new Pashan model with weather would keep the station only if it was at least as good as the old one, and
the live numbers of every new station would be reported, whatever they are. The weather did not go in, so
Pashan has one model and there is nothing to compare. The report is what is left of the rule. Its details
were fixed before the launch:

- **The hours:** the 14 days from 24 December 2026 to 6 January 2027, every hour for which Nigdi's model wrote
  a forecast and OpenAQ has a usable reading.
- **The truth:** OpenAQ's final values, asked once on the day the report is run and frozen before any error is
  worked out. Not the stored values, which can be early ones ([below](#the-early-saved-hours)).
- **The day of the check:** 8 January 2027, the first whole day on which every one of these hours is at least
  24 hours old.
- **What is reported:** the MAE, the MAE of "same as now" on the same hours, the bias, and what the band held
  and how wide it was. The numbers go into `results/rule_l.txt` and into this README, whatever they are.
- **Run by hand, once:** by Vaibhav, with `aqi/rule_l/rule_l.py`, on the day of the check or on a later day.
  With fewer than 24 counted hours the report gives counts and no average, as the page does: over a few hours
  an average, with the forecasts that are public, would give single readings away
  ([docs/decisions.md](docs/decisions.md), 2027-01-01).

<!-- rule L: the report's words, written by aqi/rule_l/rule_l.py (docs/decisions.md, 2027-01-01) -->
**The report has not been run yet.** Vaibhav runs it by hand, once, on 8 January 2027 or on a later day
([docs/runbook_8_jan.md](docs/runbook_8_jan.md)). With fewer than 24 counted hours it gives counts and no
average.
<!-- rule L: end -->

The page and `/stats` show the record as it grows, checked against the stored values. So their numbers can
differ a little from the report's.

### The early-saved hours

One thing in the stored readings is wrong and not repaired yet. A station sends four quarter-hour values per
hour. OpenAQ publishes the hour from the quarters it has, and corrects it when the rest arrive. The hourly job
saves the first value it sees and keeps it: "inserts skip what exists" also freezes an unfinished hour. This
was found on 16 December 2026 and measured the same day, by asking OpenAQ again for every hour of three
stations ([results/early_hours.txt](results/early_hours.txt)):

| Station | Hours the job saved | Differ from OpenAQ's value now | Share | Average difference | Largest | More than 5 apart |
|---|---|---|---|---|---|---|
| Pashan | 1,104 | 573 | 0.519 | 2.289 | 14.9 | 52 |
| Mhada Colony | 1,090 | 519 | 0.476 | 1.435 | 34.0 | 17 |
| Thergaon | 1,052 | 503 | 0.478 | 1.282 | 28.0 | 17 |

Differences are in µg/m³. A difference up to 0.05 counts as rounding.

- **Only the hours the job saved itself.** None of the hours loaded in the backfill differs.
- **The younger the hour, the more often.** At Pashan 0.894 of the hours saved 2 to 3 hours after their stamp
  differ, 0.276 of those saved an hour later, and none of those saved 5 hours after it or later.
- **It is noise, not a shift.** At Pashan the average difference with its sign is 0.007.
- **The test of v1.0.** 99 of the frozen file's 10,225 rows use such an hour. All 99 are in the test part of
  window 6, which has 730 rows. No training row of any window uses one, and no row of windows 1 to 5.
- **Pashan's live record.** On that day 650 forecasts had been checked, 407 of them against such an hour.
  Against OpenAQ's values the MAE would be 14.582 instead of 14.714, and the share inside the band 0.778
  instead of 0.766. So the published record is a little worse than the corrected one, not better.
- **The test of the eight stations** used final values, asked again from OpenAQ. A live forecast starts from
  the first value. So that test can be a little kinder than real life.
- **Not measured:** Nigdi. The job saves its hours in the same way.

**The repair** was decided on 18 December 2026. It keeps both values for every hour: the first one, which is
what the forecast saw, and the final one, which is the truth. It comes after the report of 8 January 2027, so
that all 14 days of the report run the same way, and after the tag v2.0: it is not part of v2.0
([docs/decisions.md](docs/decisions.md), 2027-01-01). Waiting loses nothing: the first values are in the
table, and OpenAQ still gives the final ones. The report is checked against the final values, so the early
hours do not touch it.

## What is not built or not finished

- **The repair of the early-saved hours** ([above](#the-early-saved-hours)): decided, not started. It is not
  part of v2.0.
- **The 13 live files are still in the top folder.** The scripts that do not run live are in the package
  `aqi/`. The 13 files that the API or the hourly job loads were to follow them. They move with the next
  deploy of the API, after the tag v2.0: the move is not part of v2.0.
- **"Stored before its hour" has a small gap.** `forecast.py` keeps an hour only if it begins after the moment
  the run started. The row is stored a few seconds later. So a run that starts in the last seconds before an
  hour could store a forecast for an hour that has just begun. No stored forecast is of that kind so far
  (looked up on 23 December 2026), and the smallest lead of a station's model is public at `/stats`
  (`min_lead_hours`). The gap is closed together with the repair.
- **Smaller models for Nigdi.** Pashan's model falls back to two smaller ones when older readings are missing.
  Nigdi's has the full model alone, because rule S tested nothing else there. Three tiers at Nigdi need a
  test of their own, with its rule written first.
- **Weather in the live job.** The code that would give a live model its weather forecast is in the
  repository with its tests: `live_weather.py`, and the weather paths in `forecast.py` and `fit_model.py`.
  The weather did not pass its rule, no model asks for it, and so none of that code runs live.

<!-- rule L: what is left, written by aqi/rule_l/rule_l.py (docs/decisions.md, 2027-01-01 (3)) -->
The order of what is left: first the report of 8 January 2027, which Vaibhav runs by hand with
`aqi/rule_l/rule_l.py` ([the part on Nigdi](#transport-nagar-nigdi-since-23-december-2026) says whether it has
been run); then the tag v2.0, which is set when the report is pushed. The repair of the early-saved hours and
the move of the 13 live files come after the tag ([docs/decisions.md](docs/decisions.md), 2027-01-01).
<!-- rule L: end of what is left -->

For the page: its saved copy is from 24 December 2026, a
night when the readings were late, and is to be saved again on a normal day. The old page, one hand-written
file built from `page/` into `docs/index.html`, is still in the repository as the way back. It is removed when
the new page is proven ([docs/decisions.md](docs/decisions.md), 2026-12-24 and 2026-12-25).

Four more things on the page wait for a decision. Three since the first round of fixes of 31 December 2026,
because each would need new words or a new look ([docs/decisions.md](docs/decisions.md), 2026-12-31 (2)):

- With a mouse, an hour on the chart is kept by a click. No sentence on the page says so.
- If the files of the saved copy cannot be fetched, the page has no words to say so. It asks the service
  again and offers the button again.
- The button for the saved copy works without a connection only if the connection went after the button
  appeared.

And one that the second round of the same day found and did not change (2026-12-31 (5) and (6)). It shows
only when exactly one forecast is on file:

- The chart draws that one hour at its left edge. The hour's label is written over the unit in the corner,
  no hour is named along the bottom, and the rest of the chart is empty.

## How it is built

- **Loads that are safe to repeat.** The key of a reading is (sensor, hour, source), and inserts skip
  what exists. Re-running a job, or a backfill that crashed halfway, cannot create duplicates.
- **A model is a file of numbers.** `models/v2.json` (Pashan) and `models/v3_12236457.json` (Nigdi) hold
  the scaler and the coefficients, and `models/live.json` says which file serves which station.
  `forecast.py` applies them with NumPy, and the result is checked against scikit-learn when a file
  is written. Model files are never overwritten: a new model is a new version.
- **Rules before results, on frozen files.** In December 2026 each rule was committed before its test
  ran. Every file a rule reads is frozen first: its sha256 is in `data/SHA256SUMS` and in the decisions
  log, and the scripts stop if a file is not the frozen one. `python -m aqi.frozen` checks all 37.
- **Forecasts are write-once.** The key of a forecast is (sensor, target hour, model version).
- **Least privilege.** The API connects with a database role that can only read.
- **One image, tested as it is built.** The Docker build runs the API tests; if they fail there is no
  image.
- **Measured with two clocks.** The server answers in about 1 ms when the answer is in its cache and in
  38 to 62 ms when it asks the database. From Pune a request takes about 125 ms end to end, p95 under
  290 ms ([results/latency_2026-11-23.csv](results/latency_2026-11-23.csv)). On free hosting the first
  request after a quiet spell also waits for the server to wake: 17.5 seconds when measured.
- **A page with no server.** The live page is a React and TypeScript project in `web/`, built by Vite into
  plain files that GitHub Pages serves. It asks no address but the API: its typefaces are files of its own.
  The API lets any web page read it, GET only: every answer is public already, and it takes no
  cookies and no logins. While the API wakes up the page says so, and its saved copy of real answers
  is always marked as saved. It asks `/status`, a second name for `/health`, because content blockers
  stop a web page from asking any address that starts with `onrender.com/health`.
- **The new page is heavier than the old one.** A first visit loads 169,055 bytes, counted as a browser
  receives them: 85,186 of JavaScript and 78,932 of typefaces among them. The old page was one hand-written
  file of 71,305 bytes
  ([results/page_size_2026-12-31_round_2b.txt](results/page_size_2026-12-31_round_2b.txt), the build of the
  second round of 31 December 2026). CI fails when the build grows past its limits, which are the sizes of
  25 December 2026 plus a tenth ([results/page_size_2026-12-25.txt](results/page_size_2026-12-25.txt)).
- **CI on every push of code to main.** Lint, the whole test suite on Python 3.12 and 3.14 with a Postgres
  started for the job, a coverage floor, the image build, and the frontend's lint, type check, tests, build and
  size limit ([docs/testing.md](docs/testing.md)). It also runs for a pull request, and on any branch when it is
  started by hand. A push to another branch does not start it, and neither does a push that changes only
  documents, results or figures.
- **The page is deployed by CI, and only when every job has passed.** The deploy is the last job of the CI
  workflow and needs every other job. So a commit whose Python tests, image build or frontend checks fail is
  not deployed, and what is deployed is the very build that the frontend job checked
  ([docs/deploy.md](docs/deploy.md)).
- **A written trail.** Every decision is dated and explained in
  [docs/decisions.md](docs/decisions.md), including the ones that turned out wrong.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# Make a file named .env in this folder, with two lines: OPENAQ_KEY=<your key from OpenAQ> and
# DATABASE_URL=<the address of your Postgres>. It holds secrets, and git ignores it.
python -m aqi.tools.apply_schema && python ingest.py --discover && python -m aqi.tools.backfill
python healthcheck.py
```

Then:

```bash
python dataset.py                    # the feature file for the primary station
python -m aqi.modelling.train        # every model and baseline on the six test windows. Careful: it writes
                                     # over results/model_comparison.csv, which this README cites. For a
                                     # trial give it another file: --out data/model_comparison_trial.csv
python forecast.py --dry-run         # what the hourly job would write, without writing it
uvicorn app:app --reload             # the API at http://127.0.0.1:8000/docs
python -m pytest -q                  # the tests that need no database
```

The API with a local Postgres in Docker: [docs/docker.md](docs/docker.md). The database tests:
[docs/testing.md](docs/testing.md). The page on this computer, from saved answers: [web/README.md](web/README.md).

## What is where

At the top of the repository lie the Python files that the hourly job or the API loads, and two more:
`conftest.py` and the old page's `build_page.py`. The tests are in `tests/`. All others are in the package
`aqi/`, and the table names the folder. They are started from the top folder, because many of them look for
`data/` and `results/` there: for example `python -m aqi.tools.readme_tables --check`, which changes nothing.

| Part | Files |
|---|---|
| Collect | `openaq_client.py`, `transform.py`, `ingest.py`, `db.py`, `schema.sql`, `healthcheck.py`; by hand, in `aqi/tools/`: `apply_schema.py`, `backfill.py` |
| Know the data | `sql/`; in `aqi/explore/`: `explore_api.py`, `quality_report.py`, `audit_sensors.py`, `runsql.py`, `early_hours.py` (the early-saved hours) |
| Build and judge models | `dataset.py`; in `aqi/modelling/`: `splits.py`, `metrics.py`, `baselines.py`, `evaluate.py`, `train.py`, `error_analysis.py`, `intervals.py`, `tiers.py`, `band_calibration.py`, `band_weekly.py`, `error_direction.py` |
| Freeze what a rule reads | `aqi/frozen.py`, `data/SHA256SUMS`, `data/README.md` |
| The weather test (rule W) | `weather.py`, `weather_live_check.py`; in `aqi/rule_w/`: `weather_quality.py`, `weather_live_compare.py`, `weather_live_field.py`, `rule_w.py` |
| The eight stations (rule S) | in `aqi/rule_s/`: `station_hours.py`, `station_features.py`, `station_weather.py`, `rule_s.py` |
| The report after 14 days (rule L) | in `aqi/rule_l/`: `rule_l.py`; the commands of its day: `docs/runbook_8_jan.md` |
| Ship the model | in `aqi/modelling/`: `fit_model.py`; at the top: `modelfile.py`, `models/` (the model files, and `live.json`: what runs and what is served), `forecast.py`, `live_weather.py` (weather for a live model: tested, not used) |
| Serve | `service.py`, `app.py`, `Dockerfile`, `docker-compose.yml`, `render.yaml`; in `aqi/tools/`: `make_readonly_role.py`, `seed_local.py`, `bench.py` |
| Show | `web/` (the live page: React, TypeScript, Vite; its own tests and a job in CI, which also deploys it) |
| The old page, kept as the way back | `page/` (its template, fonts and saved answers), `build_page.py`, `docs/index.html` (the built file) |
| Check | `tests/`, `conftest.py`, `.github/workflows/ci.yml` |
| Run on a schedule | `.github/workflows/ingest.yml` |
| Record | `docs/`, `results/`, `figures/`; in `aqi/tools/`: `readme_figures.py`, `readme_tables.py` |
| Know where the top folder is | `aqi/paths.py` |

Documents: [decisions](docs/decisions.md) · [runbook](docs/runbook.md) · [API](docs/api.md) ·
[Docker](docs/docker.md) · [deployment](docs/deploy.md) · [testing](docs/testing.md)

---

Built by [Vaibhav Panchal](https://github.com/vaibhavpanchal9), October to December 2026.

**The readings** came through [OpenAQ](https://openaq.org). Its API names the Central Pollution Control Board
(CPCB) as their provider, and the Indian Institute of Tropical Meteorology (IITM) and the Maharashtra Pollution
Control Board (MPCB) as the owners of the stations; for one of the 13, Dhankawadi, it says "OpenAQ admin". It
names no licence for any of them, so the measurement files are not in this repository:
[data/README.md](data/README.md) lists them with their fingerprints.
