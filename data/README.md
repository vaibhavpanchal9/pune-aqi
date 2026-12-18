# The data files

Every file that a rule in [docs/decisions.md](../docs/decisions.md) reads is frozen before the rule runs:
it is not changed any more, and its sha256 is written down, here and in `SHA256SUMS`. To check the files you have,
in the repository's folder: `shasum -a 256 -c data/SHA256SUMS`, or `python frozen.py`.

## In this repository

### `weather_gfs_pashan.csv`

- **What it is.** Weather forecasts for the Pashan station in Pune, one row per hour, 25 Feb 2025 00:00 to
  13 Nov 2026 23:00 UTC, 15,048 hours. Seven variables, each as it was forecast one day earlier
  (`_previous_day1`) and two days earlier (`_previous_day2`). It is not the weather that was measured.
- **Where it came from.** [Open-Meteo](https://open-meteo.com/)'s
  [Previous Runs API](https://open-meteo.com/en/docs/previous-runs-api), model GFS (`gfs_global`) of the US
  weather service NOAA, asked on 18 Dec 2026 by [`weather.py`](../weather.py).
- **Credit and licence.** [Weather data by Open-Meteo.com](https://open-meteo.com/), licence
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The underlying forecasts are from NOAA
  ([its terms](https://www.weather.gov/disclaimer)). Neither of them has checked or approved this project.
- **What we changed.** The 22 monthly answers were put into one table. No value was changed, removed or
  filled in. 13 cloud-cover values are outside 0 to 100% by one point; they are listed in
  [results/weather_quality.txt](../results/weather_quality.txt).
- **sha256** `8753502dbca4faeb26e5698dbe7983c2f0c69dca9ce2c5b5a16383c8836e0815`

## Not in this repository: the PM2.5 measurements

OpenAQ's API names no licence for these stations (looked up on 18 Dec 2026), so the files are not published
here. Their sha256 is, so that a copy can be checked.

| File in `data/` | What it is | sha256 |
|---|---|---|
| `features_12238693_frozen_2026-11-11.csv` | Pashan: the feature file behind every number of v1.0 | `4511c99e0868bc1e81e196d90ebbfc5e0035c6036fa2013d90b03002ef691f64` |
| `stations/openaq_12236443.csv` | Mhada Colony | `3d058d2a3d0727e1ab48c413b06da98e1bc9d574ebe9bd674ae5dee751c11264` |
| `stations/openaq_12243017.csv` | Thergaon | `56547df05cb318901bf0f6c84eae1241a806269abc783cfa996456d067efe9bc` |
| `stations/openaq_12237996.csv` | Park Street Wakad | `ed068d2c62a2b99c2ad78d261c22c78b90b10f3c9a1179a41e0936d680bdcd5e` |
| `stations/openaq_12236463.csv` | Revenue Colony-Shivajinagar | `0820bd74ed3fc0ca79c06e5c46e7c8fb309a9f2ae38068a7baf6aa0985427f6b` |
| `stations/openaq_12236457.csv` | Transport Nagar-Nigdi | `5a960659ea287de54c1238b2fbb631a90579d19f3a0e884ab208c730d8c3f8e2` |
| `stations/openaq_12248370.csv` | Katraj Dairy | `826cda27411bb37cad205835823ed3e36a5710513bddbb33f57a63100893b3ef` |
| `stations/openaq_12237987.csv` | Gavalinagar | `21dbeabac72de8da48acd20fe8612e8ef3f48584fe69133e91f60899c16973c0` |
| `stations/openaq_12238676.csv` | Bhumkar Nagar | `d9051ef173014468e53e3ad7ee48b841f55c8b7cbf32c966e2a8c073811347fb` |

- The station files can be asked for again with a free OpenAQ key: [`station_hours.py`](../station_hours.py).
  If OpenAQ has not changed a value since, the fingerprints are the same.
- The Pashan file cannot be rebuilt exactly. 99 of its 10,225 usable rows use an hour that our job had saved
  before it was complete, and OpenAQ has corrected those hours since
  ([results/early_hours.txt](../results/early_hours.txt)).
