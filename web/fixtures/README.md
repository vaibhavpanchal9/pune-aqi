# Saved answers

Answers of the public service, kept as they came, byte for byte. The tests feed them to the page, and the look
in a real browser uses them in place of the service. They hold what the service publishes anyway: our
forecasts, and the record as averages. No measured PM2.5 value is in them, and `../../tests/test_web.py` holds
that: an answer has only fields that were looked at, the newest reading is in it as a time and never as a
number, and every record is over no checked hour or over at least 24. A record over one hour would give that
hour's reading away. Before a new answer is saved here, that test must pass with it.

They are also what the service really builds. A database test (`../../tests/test_db_integration.py`) asks the
API itself, on a local database of made-up rows in the same state, and compares every part of each saved
answer and its kind of value with the API's. If the service's answers change, that test fails: then new
answers are saved here, and the page's types in `../src/api/types.ts` follow.

`npm run dev` feeds the page with these answers in place of the service.

Pashan's three are also the page's saved copy: what a visitor can ask for while the service wakes, and when
it does not answer. The page then says at its top that they are not live, and when they were taken. No script
that a first visit starts with carries them, and `npm run size` checks that: they are fetched when the button
for the copy is shown.

## 2026-12-24

Asked on 24 December 2026 at 00:53 Indian time, the night after Nigdi's first live day.

| File                                                              | What it is                                                               |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------ |
| `stations.json`                                                   | `/stations`: Pashan first, then Transport Nagar-Nigdi                    |
| `pashan-status.json`, `pashan-stats.json`, `pashan-forecast.json` | Pashan: 16 hours ahead, late readings, a record of 820 checked hours     |
| `nigdi-status.json`, `nigdi-stats.json`, `nigdi-forecast.json`    | Transport Nagar-Nigdi: no hour ahead, nothing checked yet, late readings |
| `refused-404.json`                                                | What the service says for a station it does not serve (HTTP 404)         |

A made-up answer, when one is needed for a state that cannot be asked for, goes into a folder named
`made-up`, and says so in its name.
