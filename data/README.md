# The data files

Every file that a rule in [docs/decisions.md](../docs/decisions.md) reads is frozen before the rule runs:
it is not changed any more, and its sha256 is written down in three places: in the tables below, in the
decisions log and in `SHA256SUMS`. Below is one row for every line of `SHA256SUMS`. To check the files you
have, in the repository's folder: `shasum -a 256 -c data/SHA256SUMS`, or `python -m aqi.frozen`.

## In this repository

### The weather tables: `weather_gfs_pashan.csv`, and one for each new station

- **What they are.** Weather forecasts for one place each, one row per hour, 25 Feb 2025 00:00 to
  13 Nov 2026 23:00 UTC, 15,048 hours. Seven variables, each as it was forecast one day earlier
  (`_previous_day1`) and two days earlier (`_previous_day2`). It is not the weather that was measured.
- **Where they came from.** [Open-Meteo](https://open-meteo.com/)'s
  [Previous Runs API](https://open-meteo.com/en/docs/previous-runs-api), model GFS (`gfs_global`) of the US
  weather service NOAA, asked on 18 Dec 2026 at each station's coordinates as OpenAQ's API gives them:
  Pashan's by [`weather.py`](../weather.py), the eight others by [`station_weather.py`](../aqi/rule_s/station_weather.py).
  Open-Meteo answers from the model's grid point next to the place; it is named in the table.
- **Credit and licence.** [Weather data by Open-Meteo.com](https://open-meteo.com/), licence
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The underlying forecasts are from NOAA
  ([its terms](https://www.weather.gov/disclaimer)). Neither of them has checked or approved this project.
- **What we changed.** Each table is its 22 monthly answers put into one. No value was changed, removed or
  filled in. In Pashan's table, 13 cloud-cover values are outside 0 to 100% by one point; they are listed in
  [results/weather_quality.txt](../results/weather_quality.txt). The station tables got the same checks: in
  each, 1 to 8 cloud-cover values per field are one point outside 0 to 100%, and nothing else is odd
  ([results/station_weather_quality.txt](../results/station_weather_quality.txt)).

| File in `data/` | Place | Asked at | Grid point | sha256 |
|---|---|---|---|---|
| `weather_gfs_pashan.csv` | Pashan | 18.536457, 73.805454 | 18.568176, 73.828125 | `8753502dbca4faeb26e5698dbe7983c2f0c69dca9ce2c5b5a16383c8836e0815` |
| `weather_gfs_12236443.csv` | Mhada Colony | 18.57304, 73.927715 | 18.568176, 73.94531 | `192c16e480b266d365b69fb54c62ca8e993f54b22ca6229a159c63e289074f6e` |
| `weather_gfs_12243017.csv` | Thergaon | 18.616318, 73.765797 | 18.568176, 73.71094 | `d8a426e78398b425ae7b1b6423d20d03f0a250dafd4dc1e4cb75a6ff754b463c` |
| `weather_gfs_12237996.csv` | Park Street Wakad | 18.59051, 73.77946 | 18.568176, 73.828125 | `3835f445c7df08bed9dce894ed3bfaa340058e673d5facd10578b1df86f94bcc` |
| `weather_gfs_12236463.csv` | Revenue Colony-Shivajinagar | 18.530085, 73.849598 | 18.568176, 73.828125 | `30eb86dd3c1deac9b1379db20be1c964167e3d1c89f5d8c628ef809d7bcd5997` |
| `weather_gfs_12236457.csv` | Transport Nagar-Nigdi | 18.664282, 73.763966 | 18.685326, 73.71094 | `3001e75ca5c585bda25aa708d5128f986c030c14379519214c1ccce7204acd58` |
| `weather_gfs_12248370.csv` | Katraj Dairy | 18.45445, 73.854155 | 18.451027, 73.828125 | `2e5a6c11463191c6c9cf6cab26b1142599a756c737c4c0fe6a30682847637a99` |
| `weather_gfs_12237987.csv` | Gavalinagar | 18.63673, 73.82487 | 18.685326, 73.828125 | `d2962b84d4bb738ff52560dc1c10c0786a83114f3c1efbaabd6edcc198a8ea6f` |
| `weather_gfs_12238676.csv` | Bhumkar Nagar | 18.60577, 73.749976 | 18.568176, 73.71094 | `a56fbd6124c9b92319412365820360172ea44e4f834d1decdb8c821d3ee28c25` |

### The list of early rows

| File | What it is | sha256 |
|---|---|---|
| `results/rule_w_early_rows.csv` | The 99 usable rows of Pashan's frozen file that use an hour saved before it was complete. Hours and True or False only, no measured value ([decisions](../docs/decisions.md), 2026-12-18 (8)) | `fc91df703c1cd98f7c1c531f507db0671231306d993d526cbdca33bb06e5465b` |
| `results/rule_w.txt` | Rule W's result, written once by `rule_w.py --run`: the weather does not go in. Rule S reads from it whether the stations are tested with weather ([decisions](../docs/decisions.md), 2026-12-21 (3)) | `182d1f6c7e5921a400c752ffe82e08c13d18e095057314d13680a3ee37cae6ef` |
| `results/rule_s.txt` | Rule S's result, written once by `rule_s.py --run`: of the eight new stations, one is served, Transport Nagar-Nigdi; every station's numbers and the reason ([decisions](../docs/decisions.md), 2026-12-21 (4)) | `59732d71b4ce116a4a5947144a7648290ef7f475185a059f5cca749ba4b476ec` |
| `results/rule_s_folds.csv` | Rule S's windows with every digit, one row per station and window: errors and coverage only. `fit_model.py --station` reads a served station's test numbers from it ([decisions](../docs/decisions.md), 2026-12-21 (6)) | `336d0bc0debf9c74cce921a02e8f4d7a667bcad6d8b0bbac3f1b2f4cb0ab8642` |

### The report of rule L

The report of rule L freezes two files on the day it is run ([decisions](../docs/decisions.md), 2027-01-01):
Nigdi's own forecasts for the report's 336 hours, in the table here, and OpenAQ's final values for those days,
in the table of [the PM2.5 measurements](#not-in-this-repository-the-pm25-measurements) further down.
[`rule_l.py`](../aqi/rule_l/rule_l.py) writes both rows, and the row here is written on that day.

| File in `data/` | What it is | sha256 |
|---|---|---|

### The weather live check: `weather_live_check/`

- **What it is.** 63 answers of Open-Meteo's Previous Runs API (`gfs_global`, Pashan), asked by
  [`weather_live_check.py`](../weather_live_check.py) from 16 Dec 2026 10:54 to 19 Dec 2026 12:02 UTC, one file
  each, named by the time it was asked. They are the weather the live service would have seen at that moment.
  Same credit and licence as the weather tables above.
- **What we changed.** Nothing. The five answers asked after the set closed (19 Dec, 13:00 UTC) were moved out of
  the folder before the freeze and are not in this repository; [`weather_live_compare.py`](../aqi/rule_w/weather_live_compare.py)
  would not use them anyway ([decisions](../docs/decisions.md), 2026-12-19 (1)).
- The folder has its own list, `weather_live_check/SHA256SUMS`, one line per file; that list is frozen like a file.

| File | What it is | sha256 |
|---|---|---|
| `weather_live_check/SHA256SUMS` | The sha256 of each of the 63 snapshots | `700d47095b68d2fb9e893dbf3a0cd5aeabba90bb6ea873940d57948970612c1d` |
| `weather_live_check_archive.json` | The archive's values for the same hours: one answer of the Previous Runs API (`gfs_global`, Pashan), 17 Dec 00:00 to 20 Dec 2026 23:00 UTC, asked once on 19 Dec 2026 at 17:57 UTC by `weather_live_compare.py --archive`. Nothing changed ([decisions](../docs/decisions.md), 2026-12-19 (2)) | `7a91bad5f12b11c0c33a0fa3430bde0a5cf6462c986a480013a6c3e01dcbe000` |
| `results/weather_live_check.txt` | The live check's result, written once by `weather_live_compare.py --compare`: the latest forecast in the snapshots against the archive's final `previous_day1`, as eight ratios. Rule W reads from it which field to use ([decisions](../docs/decisions.md), 2026-12-19 (3)) | `7a669fa2de19c22d33d41862bdb6cf53692166992d84a0b0579ffa409b583a40` |
| `results/weather_live_field.txt` | The same measurement for the field the hourly job reads, written once by `weather_live_field.py --run`: `previous_day1` as it was in each snapshot against the archive's final `previous_day1`, with the live check's limits ([decisions](../docs/decisions.md), 2026-12-21 (1) and (2)) | `404be19fd266c06b28af59d920074123a99f80adef74b037a9868dd1ce2f0e61` |

## Not in this repository: the PM2.5 measurements

OpenAQ's API names no licence for these stations (looked up on 18 Dec 2026), so the files are not published
here. Their sha256 is, so that a copy can be checked. A private copy of each is kept outside this repository.

| File in `data/` | What it is | sha256 |
|---|---|---|
| `features_12238693_frozen_2026-11-11.csv` | Pashan: the feature file behind every number of v1.0 | `4511c99e0868bc1e81e196d90ebbfc5e0035c6036fa2013d90b03002ef691f64` |
| `early_hours/openaq_12238693.csv` | Pashan: OpenAQ's values as given on 16 Dec 2026. The list of early rows and the check of `station_features.py` are made from it | `dd0e5657cb57aa820df35f1facfd2a00f4eaa6a5b96bf97d142225e2de4efe7a` |
| `early_hours/openaq_12236443.csv` | Mhada Colony: OpenAQ's values as given on 16 Dec 2026, read for [results/early_hours.txt](../results/early_hours.txt) | `a84d97dcb5f64b5b46636bd5c781ea698c82894b126a9885bbcbb1010c7d89a5` |
| `early_hours/openaq_12243017.csv` | Thergaon: OpenAQ's values as given on 16 Dec 2026, read for [results/early_hours.txt](../results/early_hours.txt) | `a80856e893a84f9c4d9ef7117aba1bc58969779c1bb6e89adee482dca70ba46b` |
| `stations/openaq_12236443.csv` | Mhada Colony: OpenAQ's final values, asked on 18 Dec 2026 | `3d058d2a3d0727e1ab48c413b06da98e1bc9d574ebe9bd674ae5dee751c11264` |
| `stations/openaq_12243017.csv` | Thergaon: OpenAQ's final values, asked on 18 Dec 2026 | `56547df05cb318901bf0f6c84eae1241a806269abc783cfa996456d067efe9bc` |
| `stations/openaq_12237996.csv` | Park Street Wakad: OpenAQ's final values, asked on 18 Dec 2026 | `ed068d2c62a2b99c2ad78d261c22c78b90b10f3c9a1179a41e0936d680bdcd5e` |
| `stations/openaq_12236463.csv` | Revenue Colony-Shivajinagar: OpenAQ's final values, asked on 18 Dec 2026 | `0820bd74ed3fc0ca79c06e5c46e7c8fb309a9f2ae38068a7baf6aa0985427f6b` |
| `stations/openaq_12236457.csv` | Transport Nagar-Nigdi: OpenAQ's final values, asked on 18 Dec 2026 | `5a960659ea287de54c1238b2fbb631a90579d19f3a0e884ab208c730d8c3f8e2` |
| `stations/openaq_12248370.csv` | Katraj Dairy: OpenAQ's final values, asked on 18 Dec 2026 | `826cda27411bb37cad205835823ed3e36a5710513bddbb33f57a63100893b3ef` |
| `stations/openaq_12237987.csv` | Gavalinagar: OpenAQ's final values, asked on 18 Dec 2026 | `21dbeabac72de8da48acd20fe8612e8ef3f48584fe69133e91f60899c16973c0` |
| `stations/openaq_12238676.csv` | Bhumkar Nagar: OpenAQ's final values, asked on 18 Dec 2026 | `d9051ef173014468e53e3ad7ee48b841f55c8b7cbf32c966e2a8c073811347fb` |
| `stations/features_12236443_frozen_2026-12-18.csv` | Mhada Colony: rule S's feature file, built by `station_features.py` from `stations/openaq_12236443.csv` | `209fac759eec06ff2816797ca90490d611c64ff643521349ee90cb70a2ce2420` |
| `stations/features_12243017_frozen_2026-12-18.csv` | Thergaon: rule S's feature file, built by `station_features.py` from `stations/openaq_12243017.csv` | `0af3561a00de63adbedd824111e4b6d32982544897ae2d2185679a07b5bedb2f` |
| `stations/features_12237996_frozen_2026-12-18.csv` | Park Street Wakad: rule S's feature file, built by `station_features.py` from `stations/openaq_12237996.csv` | `af466706f0b32ff8202d3cc51f887108d37e2d13ff138491ac30f9341c86cb39` |
| `stations/features_12236463_frozen_2026-12-18.csv` | Revenue Colony-Shivajinagar: rule S's feature file, built by `station_features.py` from `stations/openaq_12236463.csv` | `0a6bd432bbc3a6adb94249cc8db500e27f9df1bc954e93e698cb751e71b9d28b` |
| `stations/features_12236457_frozen_2026-12-18.csv` | Transport Nagar-Nigdi: rule S's feature file, built by `station_features.py` from `stations/openaq_12236457.csv` | `b1508ccd844537128f30d0a42805e347e63aadfd6e476433316998c86f41eecf` |
| `stations/features_12248370_frozen_2026-12-18.csv` | Katraj Dairy: rule S's feature file, built by `station_features.py` from `stations/openaq_12248370.csv` | `7d2b7b5c4f58ae5b9daefed368f492536660d917d35e43cec6f0f4b7cb279bc8` |
| `stations/features_12237987_frozen_2026-12-18.csv` | Gavalinagar: rule S's feature file, built by `station_features.py` from `stations/openaq_12237987.csv` | `ab20e9eb7c2865ee518fd4c6b66d91288f961e1dca656e94117c83a93003bd18` |
| `stations/features_12238676_frozen_2026-12-18.csv` | Bhumkar Nagar: rule S's feature file, built by `station_features.py` from `stations/openaq_12238676.csv` | `dfee73b5bc535c69e1f0946878718db0292e104ff3fad5a05637813b6c257d00` |

- The station files can be asked for again with a free OpenAQ key: [`station_hours.py`](../aqi/rule_s/station_hours.py).
  If OpenAQ has not changed a value since, the fingerprints are the same. The feature files were built from them
  once, by `station_features.py`. It also needs two private files of Pashan, and it stops when
  `results/station_features.txt` is there, so that nothing is written twice.
- The Pashan file cannot be rebuilt exactly. 99 of its 10,225 usable rows use an hour that our job had saved
  before it was complete, and OpenAQ has corrected those hours since
  ([results/early_hours.txt](../results/early_hours.txt)). Built from OpenAQ's values of 16 Dec 2026, every
  other row comes out the same, to the last character ([results/station_features.txt](../results/station_features.txt)).
- `features_12238693.csv` is the file that `python dataset.py` writes from our own table. It is not frozen:
  running that script again changes it. On 18 Dec 2026 it was the same file as the frozen one, byte for byte.
