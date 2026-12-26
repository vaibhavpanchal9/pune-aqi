# Data quality — 30 Oct 2026

Produced by `python -m aqi.explore.quality_report` (default station: Panchawati_Pashan, 12238693). Every number
in the policies in `decisions.md` points at a table here. Re-run after any change to the ingest.

## Headline numbers
1. Pashan is missing 1,354 of 14,792 hours (9.2%). 685 of those hours (51%) sit in 8 holes of a day
   or more; 380 (28%) in 33 holes of 6–23 h; 87 in 25 holes of 3–5 h; 202 (15%) in 163 gaps of 1–2 h.
2. Exact zeros: 2,000+ across stations, 83 at Pashan (0.6%). They occur in flat runs of identical
   values (section D), i.e. a stuck instrument, not clean air. Negatives: 8, all at Park Street Wakad.
   Values ≥ 985 (instrument ceiling 1000): 5 in the whole table, none at Pashan.
3. Network-wide outages: 42 days with fewer than half of the possible readings, 15 of them with
   zero readings from any station: 9–10 Apr 2025, 11–19 Jan 2026, 24 Jun 2026, 24–26 Oct 2026.

## A. Gap lengths at Pashan
    bucket             n_gaps  hours_missing
    -----------------  ------  -------------
    1  no gap          13257   0
    2  1-2 h missing   163     202
    3  3-5 h missing   25      87
    4  6-23 h missing  33      380
    5  a day or more   8       685



## B. Missing hours per month at Pashan
month    grid_hours  present  missing  pct_missing
-------  ----------  -------  -------  -----------
2025-02  245         245      0        0.0        
2025-03  744         709      35       4.7        
2025-04  720         517      203      28.2       
2025-05  744         662      82       11.0       
2025-06  720         665      55       7.6        
2025-07  744         713      31       4.2        
2025-08  744         727      17       2.3        
2025-09  720         704      16       2.2        
2025-10  744         712      32       4.3        
2025-11  720         669      51       7.1        
2025-12  744         733      11       1.5        
2026-01  744         498      246      33.1       
2026-02  672         574      98       14.6       
2026-03  744         715      29       3.9        
2026-04  720         686      34       4.7        
2026-05  744         694      50       6.7        
2026-06  720         638      82       11.4       
2026-07  744         713      31       4.2        
2026-08  744         643      101      13.6       
2026-09  720         707      13       1.8        
2026-10  700         563      137      19.6       

Worst months: Jan 2026 33.1%, Apr 2025 28.2%, Oct 2026 19.6%, Feb 2026 14.6%, Aug 2026 13.6%.
All but one are network-wide events (section F); the rest of the months lose 1.5–11%.



## C. Impossible and suspicious values, per station
station                                        sensor_id  n      negative  zero  ceiling_985plus  spike_4x  dropout_4x
---------------------------------------------  ---------  -----  --------  ----  ---------------  --------  ----------
Bhosari, Pune - IITM                           12304615   10414  0         198   0                1         5         
Bhumkar Nagar, Pune - IITM                     12238676   11277  0         99    1                2         11        
Dhankawadi, Pune - IITM                        12238734   9434   0         98    1                0         6         
Gavalinagar, Pimpri Chinchwad - MPCB           12237987   11370  0         29    2                10        17        
Hadapsar, Pune - IITM                          12236449   8588   0         170   0                0         10        
Katraj Dairy, Pune - MPCB                      12248370   11593  0         101   1                6         6         
Mhada Colony, Pune - IITM                      12236443   12933  0         202   0                0         7         
Panchawati_Pashan, Pune - IITM                 12238693   13487  0         83    0                0         5         
Park Street Wakad, Pimpri Chinchwad - MPCB     12237996   12373  8         73    0                1         20        
Revenue Colony-Shivajinagar, Pune - IITM       12236463   12268  0         256   0                0         6         
Savitribai Phule Pune University, Pune - MPCB  12238005   8158   0         55    0                0         5         
Thergaon, Pimpri Chinchwad - MPCB              12243017   12648  0         20    0                16        23        
Transport Nagar-Nigdi, Pune - IITM             12236457   12199  0         527   0                1         11        

- Negative values exist only at Park Street Wakad (8).
- Zeros everywhere; Transport Nagar-Nigdi has 527, Revenue Colony 256, Mhada Colony 202. Pashan 83.
- Ceiling values (≥ 985): Gavalinagar 2, Bhumkar Nagar 1, Dhankawadi 1, Katraj 1.
- Spikes (> 4× both neighbours): Thergaon 16, Gavalinagar 10, Katraj 6; Pashan 0.
- Dropouts (< ¼ of both neighbours): Thergaon 23, Park Street 20, Gavalinagar 17; Pashan 5
  (one is 2026-02-03 07:30: 90.3 → 13.0 → 52.1).



## D. Stuck sensors (runs of 6+ identical consecutive values)

Hadapsar, Pune - IITM                          12236449   13               121          402                 10.6           
Transport Nagar-Nigdi, Pune - IITM             12236457   31               32           376                 0.0            
Dhankawadi, Pune - IITM                        12238734   26               31           338                 21.7           
Revenue Colony-Shivajinagar, Pune - IITM       12236463   9                191          258                 225.1          
Park Street Wakad, Pimpri Chinchwad - MPCB     12237996   20               51           232                 11.6           
Katraj Dairy, Pune - MPCB                      12248370   17               21           171                 12.5           
Mhada Colony, Pune - IITM                      12236443   11               23           149                 0.0            
Bhosari, Pune - IITM                           12304615   7                38           131                 0.0            
Panchawati_Pashan, Pune - IITM                 12238693   6                16           72                  0.0            
Bhumkar Nagar, Pune - IITM                     12238676   2                65           72                  0.0            
Thergaon, Pimpri Chinchwad - MPCB              12243017   2                23           29                  131.0          
Savitribai Phule Pune University, Pune - MPCB  12238005   2                17           23                  0.0            


- Revenue Colony-Shivajinagar: one run of 191 hours at 225.1 µg/m³ — eight days of a frozen high
  reading. Its station average (57.5, the highest) is partly this.
- Hadapsar: 402 hours in flat runs, longest 121 h at ~10.6. Nigdi: 376 hours, all at 0.0.
- Pashan: 6 runs, 72 hours, all at 0.0 — covered by the zero rule.

## E. Timestamp alignment

minute  n     
------  ------
30      146742

 — all 146,742 rows on minute 30 UTC (CPCB's IST hours). No off-grid readings.




## F. Network-wide outage days

day         readings  stations
----------  --------  --------
2025-04-09  0         0       
2025-04-10  0         0       
2025-04-11  110       10      
2025-04-14  103       11      
2025-04-15  151       13      
2025-05-25  125       11      
2025-05-26  121       10      
2025-05-28  143       11      
2025-06-03  147       11      
2025-06-29  149       10      
2025-07-21  146       7       
2025-09-08  155       9       
2025-10-26  79        11      
2025-11-03  122       10      
2026-01-10  92        10      
2026-01-11  0         0       
2026-01-12  0         0       
2026-01-13  0         0       
2026-01-14  0         0       
2026-01-15  0         0       
2026-01-16  0         0       
2026-01-17  0         0       
2026-01-18  0         0       
2026-01-19  0         0       
2026-01-20  100       11      
2026-02-03  89        12      
2026-02-08  82        10      
2026-02-16  42        11      
2026-02-17  105       11      
2026-02-18  154       11      
2026-05-05  143       13      
2026-06-23  62        13      
2026-06-24  0         0       
2026-06-25  104       12      
2026-08-27  99        11      
2026-08-28  77        11      
2026-08-29  11        11      
2026-10-18  141       11      
2026-10-24  0         0       
2026-10-25  0         0       
2026-10-26  0         0       
2026-10-30  43        12      

Episodes with zero readings from every station: 9–10 Apr 2025 · 11–19 Jan 2026 · 24 Jun 2026 ·
24–26 Oct 2026. Partial days (10–12 stations, under half the readings) cluster around each episode.
These cannot be fixed on our side; they are listed so the README's "where it loses" is honest.

## What Step 6 does with this
See `decisions.md`, entries dated 2026-10-30: the value policy (what becomes NULL) and the gap
policy (what gets filled, what gets excluded). Expected effect at Pashan: ~88 readings (0.65%)
become NULL; ~250 missing hours get forward-filled; ~1,100 hours stay missing and are excluded.

## After this report: gaps at the source, noted as they happen

The report above was made on 30 October 2026. From then on, a gap at the source that lasts more than a day is
noted here, as `healthcheck.py` asks.

### 23 to 24 December 2026: no reading from any of the 13 stations for 28 hours

- **Start.** The last hour before the gap is Wednesday 23 December, 16:00 Indian time (10:30 UTC).
- **The gap.** No station has a reading for any hour from 17:00 on 23 December to 20:00 on 24 December: 28
  hours.
- **End.** The readings came back with the hour 21:00 on Thursday 24 December. Our job saved it on Friday 25
  December at 01:31, for 10 of the 13 stations, Pashan and Transport Nagar-Nigdi among them. Since then 10 or
  11 stations have a reading for each hour.
- **Not delivered later.** On 25 December at 08:52 the 28 hours were still missing at every station.

It was at the source, not in our job. Asked on 24 December at 22:57 Indian time, OpenAQ answered without an
error for both served stations, and its newest hour was the same as ours: 23 December, 16:00. In the 24 hours
before that question our job ran 28 times, each time without an error and with no new row.

What it did to the forecasts, read from the tables on 25 December at 08:52:

- 24 forecasts for Pashan are for hours inside the gap (23 December 17:00 to 24 December 16:00). They cannot
  be checked unless the source still delivers those hours.
- Pashan has no forecast for 31 hours, from 24 December 17:00 to 25 December 23:00: a forecast starts from the
  reading 24 hours before its hour, and those readings do not exist.
- Transport Nagar-Nigdi got no new forecast. Its model has one size alone, and it needs readings that are
  inside the gap (`docs/decisions.md`, 2026-12-24 (5)).

**What the gap still does to the forecasts: worked out, not seen** (noted on 25 December). A model's inputs
reach back. The full size reads the readings of 1, 2, 3, 6, 12, 24 and 48 hours before, and of 6 and 7 days
before. So the gap is felt again each time one of those hours falls into it. The table says, for each hour of
the 14 days of the report of rule L (24 December 00:00 to 6 January 23:00, 336 hours), which size of a
station's model has all its inputs.

This is worked out, not seen. It comes from made-up readings: one for every hour, except the 28 hours of the
gap, put through the project's own feature code. So it shows what the gap alone does. The real readings have
other missing hours, so a station can have fewer forecasts than this, and never more. The script is a trial
script and is kept outside the repository, with its printout.

| The hours a forecast is for (Indian time) | Hours | Pashan (three sizes) | Transport Nagar-Nigdi (the full size alone) |
| ----------------------------------------- | ----- | -------------------- | ------------------------------------------- |
| 24 December 00:00 to 24 December 16:00    | 17    | full                 | full                                        |
| 24 December 17:00 to 25 December 23:00    | 31    | no forecast          | no forecast                                 |
| 26 December 00:00 to 26 December 20:00    | 21    | short                | no forecast                                 |
| 26 December 21:00 to 27 December 20:00    | 24    | day                  | no forecast                                 |
| 27 December 21:00 to 30 December 16:00    | 68    | full                 | full                                        |
| 30 December 17:00 to 1 January 20:00      | 52    | day                  | no forecast                                 |
| 1 January 21:00 to 6 January 23:00        | 123   | full                 | full                                        |

In all, of the 336 hours: Pashan has the full size for 208, the day size for 76, the short size for 21 and no
forecast for 31. Nigdi has the full size for 208 and no forecast for 128.

Seen so far, read from the table of forecasts on 25 December at 15:38:

- Pashan has 17 forecasts of the full size for 24 December 00:00 to 16:00, and 11 of the short size for 26
  December 00:00 to 10:00. Both are as worked out, as far as the hours have come.
- Nigdi has six forecasts in all, for 23 December 08:00 to 13:00. That is before the 14 days. It has none for
  any hour of the 14 days yet: also none for 24 December 00:00 to 16:00, where the gap alone would have
  allowed 17. So Nigdi's own readings had other missing hours, and Nigdi can have a forecast for at most 191 of
  the 336 hours.

The window of the report stays as it is (`docs/decisions.md`, 2026-12-25 (3)). On 8 January the report
compares this table with what happened.

### From 25 December 2026: no reading from any station again, and still going on

Noted on Saturday 26 December 2026. The gap has not ended, so this note has a start and no end yet.

- **Start.** The last hour before the gap is Friday 25 December, 10:00 Indian time (04:30 UTC). Our job saved
  it at 13:31 on the same day, for 10 stations, Pashan and Transport Nagar-Nigdi among them.
- **The gap.** No station has a reading for any hour from 11:00 on 25 December on.
- **Still going on** on 26 December at 14:11, when the tables were read. The readings had come back from the
  first gap for 14 hours only: 21:00 on 24 December to 10:00 on 25 December.

It is at the source, not in our job. Asked on 26 December at 14:03 Indian time, OpenAQ answered without an
error for both served stations, and its newest hour was the same as ours: 25 December, 10:00. That hour had
begun 28.1 hours before. From 14:31 on 25 December to 13:31 on 26 December our job ran 28 times, each time
without an error and with no new row.

What it did to the forecasts, read from the tables on 26 December at 14:11:

- Pashan's last forecast is for 26 December, 10:00. It was written on 25 December at 13:31, from the last
  reading. From 11:00 on 26 December on, Pashan has no forecast: no hour ahead is on file.
- 11 forecasts for Pashan are for hours inside this gap (26 December 00:00 to 10:00, all of the short size).
  They cannot be checked unless the source still delivers those hours.
- Transport Nagar-Nigdi still has no forecast for any hour of the 14 days of the report of rule L.

The table of the first gap, above, was worked out for that gap alone. For Pashan it held as far as it could
be seen: full for 24 December 00:00 to 16:00, short from 26 December 00:00. From 26 December 11:00 on it is
only an upper limit. Both stations will have fewer forecasts than it says, and how many fewer cannot be
worked out before this gap ends.
