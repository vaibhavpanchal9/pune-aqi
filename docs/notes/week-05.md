# Week 5 — 23 to 29 November 2026

## What got built

- **Mon 23:** a crashed run can no longer stay `running`. `record_crash` rolls back, closes the row as
  `failed` with the error, and raises it again. Tests first: three of the four failed on the old code.
  Six tests for `healthcheck.py` (coverage 12% → 98%). Latency measured again with the corrected p95:
  about 125 ms from Pune, p95 under 290 ms. 167 tests.
- **Tue 24:** why the ridge loses in bad air and in winter (`error_direction.py`). Sorted by what was
  known when the forecast was made, the ridge wins in all four bands. It loses when a bad spell goes on
  and when one arrives; nobody sees an arriving spell from the station's own past.
- **Wed 25:** a wrong number in the README. The band holds 74% of the bad-air hours, not 46%.
  `intervals.py` now prints the share over all hours. Winter: the offset accounts for the loss, and why
  it is there is not settled. 178 tests.
- **Thu 26:** a page for the demo, designed and checked in a browser in every state: live, waking,
  no answer, a saved copy, no forecast on file, dark, phone width.
- **Sat 28:** the live page, https://vaibhavpanchal9.github.io/pune-aqi/ (`docs/index.html` on GitHub
  Pages). The API lets a web page read it (CORS, GET only). Within minutes it failed in Brave: a
  content blocker stopped `/health`. Fixed the same day with `/status` and a page that draws what
  arrives. 182 tests.
- **Sun 29:** Gate 2's formal check and the live checkpoint: 0.727 (253 of 348), inside what the test
  showed. Tagged v1.0.
- **Live:** band coverage of v2's full tier went 0.725 (24 Nov), 0.741 (25 Nov), 0.715 (26 Nov),
  0.724 (28 Nov) and 0.727 (29 Nov). On 29 Nov the MAE was 15.77 against 16.91 for persistence.

## What I learned

- A crash has to close its own record, and the rollback comes first: after a failed statement
  Postgres refuses everything else in that transaction.
- How the hours are picked decides the answer. Picking them by how they turned out makes every
  forecaster look too low on the high ones, because nobody knows in advance which hours will be extreme.
- An average of shares is not a share. Three hours in one window weighed as much as 226 in another.
- A browser lets a page read an answer from another address only if the answer says so (CORS).
  Opening it to every site gives nothing away when the data is public and nobody logs in.
- A real visitor's browser is not my test browser. Content blockers stop requests by their address,
  and one rule, `||onrender.com/health`, emptied the page.
- A page should need as little as it can. The forecast is the one answer it cannot do without; the
  status and the record are drawn when they arrive.
- A rule written before the number makes the number easy to report. 0.727 went into the README the
  way the rule of 20 Nov said it would.

## What went wrong

- The README said the band holds 46% of the bad-air hours. It holds 74%. I read an average of six
  windows as a share of all 253 hours.
- On 24 Nov I called "its first winter" the likely reason the ridge runs low in winter. The next day's
  table did not support "likely".
- The live page did not work in my own browser on its first day. I had checked it only in a browser
  without a content blocker.
- The station's readings paused on 28 Nov. Our job ran every hour and had nothing to fetch, so part
  of 29 Nov has no forecast.

## What I couldn't explain yet (draft - rewrite in my own words)

- **Why a content blocker cares about /health.** Lists like EasyPrivacy stop requests that look like
  tracking or monitoring. `/health` on a hosting company's domain looks like a monitoring call, so the
  rule stops any page from asking it. `curl` has no blocker, which is why the terminal showed the
  service answering while the page said it did not.
- **What `Promise.allSettled` changes.** `Promise.all` fails as soon as one request fails, so one
  blocked answer emptied the page. `allSettled` waits for all three and reports each one, so the page
  can draw what arrived.
- **Why the live error is almost twice the test's.** Persistence's error is a day-to-day change, and
  it is almost twice the test's too. So these weeks change more from one day to the next than the
  test's average week, and mid to late November was never in a test window.

## Carried into week 6

- Nothing changes until my last exam (15 Dec). The service runs by itself.
- After the exam: revise the project part by part with a quiz, then one mock interview with the demo.
- Still owed: a test for the page; a job killed from outside still leaves its run at `running`;
  rewrite the "couldn't explain" paragraphs of weeks 2 to 5 in my own words.
- Do not run `python dataset.py` until the write-up is finished.
