# The page, as a React project

The page at https://vaibhavpanchal9.github.io/pune-aqi/ as a project of its own: React and TypeScript, built
with Vite. It asks the public service for its answers and draws them. It asks no other address for anything:
the typefaces are files in `src/fonts/`, with their licences in `public/licences/`.

**How it goes live.** The last job of CI deploys the build to GitHub Pages: on main alone, and only when
every other job of that run has passed (`../docs/deploy.md`, last section). The old page (`../page/`, built
into `../docs/index.html`) stays in the repository as the way back until this one is proven. Why the page
moved here, what was given up and the rules it is built by: `../docs/decisions.md`, the entries of 24 and 25
December 2026.

```bash
npm ci              # the packages, exactly as package-lock.json names them; no package runs a script
npm run dev         # the page on this computer, fed with the saved answers in fixtures/: no internet needed
npm run dev:live    # the same, asking the live service through Vite's own proxy
npm run lint        # Biome: style and common mistakes
npm run typecheck   # TypeScript, strict
npm test            # Vitest
npm run build       # the files that are deployed, in dist/
npm run size        # is the build inside its size limits?
npm run check       # the five above, as CI runs them
npm run look        # after a build: pictures of the whole page, taken in a real browser
npm run walk        # after a build: a walk through the page in a real browser
```

Node 26. Every version in `package.json` is exact.

## What is where

| Folder              | What is in it                                                                                          |
| ------------------- | ------------------------------------------------------------------------------------------------------ |
| `src/api/`          | The types of the service's four answers, the code that asks, and the check of an answer's shape        |
| `src/logic/`        | Indian time, India's scale, the hours ahead and their gaps, the record, the chart's arithmetic         |
| `src/text/`         | Every word of the page: fixed, approved, built from numbers (see below)                                |
| `src/parts/`        | The parts of the page, top to bottom: Header, Answer, Hours, Record, Loses, Runs, Credits              |
| `src/explain/`      | The elements that explain: the scale, ten dots, the picture of the air, two bars, the timeline, plain words |
| `src/saved/`        | The saved copy: three real answers, fetched when its button is shown, and shown when a visitor asks    |
| `src/styles/`       | The colours, typefaces and sizes, each checked by a test                                               |
| `src/fonts/`        | The typeface files. Their licences are in `public/licences/`                                           |
| `fixtures/`         | Real answers of the service, saved byte for byte, for the tests and for `npm run dev`                  |
| `browser/`          | The look and the walk in a real browser                                                                |
| `scripts/size.mjs`  | The size limit                                                                                         |

## The page on this computer, and its states

`npm run dev` shows the page from the saved answers: Pashan with 16 hours ahead, and Transport Nagar-Nigdi with
no hour ahead (`?sensor_id=12236457`). `?saved` opens the saved copy. A word in the address opens a state that
the saved answers do not have, for either station:

| Address             | What the page then meets                                             |
| ------------------- | -------------------------------------------------------------------- |
| `?state=no-answer`  | The service does not answer                                          |
| `?state=slow`       | The service takes eight seconds, as when it wakes                    |
| `?state=refused`    | The service does not serve the station                               |
| `?state=holes`      | Three of the hours ahead have no forecast (MADE UP)                  |
| `?state=checked-5`  | A record of five checked hours (MADE UP)                             |

These states exist only in development. The built page asks the live service and knows none of them: there a
word like `?state=holes` changes nothing. `npm run size` holds that in CI (no script of the build has their
words), and the walk holds it in a real browser.

## The page's words

Every sentence of today's page was approved and stays in the same words (`../docs/decisions.md`, 2026-12-24).
So no component writes a sentence of its own. The words are in `src/text/`:

| File            | What is in it                                                                                    | Held by                                                         |
| --------------- | ------------------------------------------------------------------------------------------------ | --------------------------------------------------------------- |
| `fixed.json`    | Sentences of today's page, word for word                                                         | `../tests/test_web.py`: each is in `../page/template.html`      |
| `approved.json` | New sentences that Vaibhav said yes to                                                           | `../tests/test_web.py`: the decisions log quotes each           |
| `drafts.json`   | New sentences that wait for his yes. Empty when nothing waits                                    | `src/text/all-words.test.tsx`: each is shown on the page        |
| `changes.json`  | What is reworded or removed from today's page: today's words, the new words, the day of his yes  | `../tests/test_web.py`: with a yes, the decisions log quotes it |
| `sentences.ts`  | Sentences built from the service's numbers, in today's page's words                              | `src/text/sentences.test.ts`, on the saved answers              |
| `stations.json` | The short names of the stations, as today's page lists them                                      | `../tests/test_web.py`: equal to what `build_page.py` writes    |
| `links.json`    | The addresses the page links to. A visitor follows them; the page itself asks none of them       | `../tests/test_web_text.py`: all lead into the repository on GitHub |

Two sentences in `sentences.ts` are not today's page's: the lowest and the highest forecast on file, under
the main number, and what the record's numbers say, over its bars (`../docs/decisions.md`, 2026-12-31 (4)).
Their fixed pieces are in `approved.json`, and `src/text/sentences.test.ts` writes each of them out for every
state.

Three more checks hold the words. `../tests/test_web_text.py` lists every piece of text of today's page, from
its markup and from its script, and holds that each is in this project in the same words, or on the list in
`changes.json`. `src/text/same-words.test.ts` lets today's page be the judge: it runs today's page on a set of
answers and compares every sentence it writes with this project's sentence for the same answers. And
`src/text/all-words.test.tsx` draws the page in each of its states and holds that every sentence in the text
files is found in one of them.

## In a real browser

```bash
npm run build && npm run look && npm run walk
```

Both scripts use the Chrome that is installed on this computer, with an empty temporary profile and no window,
and download nothing. The page gets its answers from `fixtures/`, and a request to any other address is
refused and reported. They are not in CI.

- **The look** (`browser/look.mjs`) takes pictures of the whole page into `browser/pictures/` (not in git): both
  stations on a desktop and on a phone, the page at 320 pixels with every fold open, and the states: 27
  pictures since the second round of 31 December 2026, among them the page while it asks again. A picture
  whose name starts with `made-up` shows made-up numbers. For every picture it checks: no fault that axe can
  find, nothing sticks out to the side, the picture of the air draws as many specks as its words say, and no
  level's name is shown without the three sentences about 24-hour averages.
- **The walk** (`browser/walk.mjs`) does what a visitor does, and prints one line for each check: the keyboard
  alone (the Tab key reaches every control in the page's order, each shows where the focus is, the keys work);
  nothing moves, for a visitor who asked for less motion and for anyone else; no answer and "Try again"; the
  saved copy and the way back; a slow service; a station the service refuses; a tap on a phone; and `?state=`
  in the address changes nothing on the built page. Since the round of fixes of 31 December 2026
  (`../docs/decisions.md`) it also holds what a test without a browser cannot: after "Try again", "Show a
  saved copy" and "Try the live service" the focus is on the answer's sheet, and the page shows it; `?saved`
  leaves the address; no text is paler while the page asks again; while the service wakes, the saved copy is
  offered from the third second on, and it opens with the connection gone; a mouse that only passes over the
  chart leaves the hour as it was, and a click keeps one; on a phone a real scroll gesture that starts on
  the chart picks no hour; no line of small text is longer than 80 characters, and no paragraph ends with one
  word alone on its last line, at 1280, 390 and 320 pixels; and the picture of the air has no sun at night.
  Since the second round of the same day it reads the two new sentences, the title "The next hour" and the
  chart's own words for a screen reader off the page in each of their states, with made-up answers where the
  saved ones do not have the state. And while
  the page asks again it holds that the line beside "Ask again" says "Asking the service.", that the button
  stays where it was pressed, at desktop width and on a phone, and that the browser hands that line to a
  screen reader as a status with no busy part around it.

## The size

`npm run size` counts what a first visit loads, as a browser receives it. The limits are what the whole page
weighed on 25 December 2026 plus a tenth: JavaScript 92,700 bytes, styles 4,500, typefaces 86,900. A build
that grows past them fails CI. The saved copy is three small scripts of its own, and no script that a first
visit starts with holds a saved answer: the script checks that. The page fetches the three when the button
"Show a saved copy" appears, which is in the third second of a wait, or when no answer came. So a visit that
gets its answers in time never loads them, and the button works when the connection has gone in between.
While the old page is in the repository, the script also prints its size, counted the same way, for comparison.
`npm run size -- --write ../results/page_size_<the day>.txt` writes the same lines into a file: the README's
sizes come from such a file.
