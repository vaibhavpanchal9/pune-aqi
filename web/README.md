# The live page

The page at https://vaibhavpanchal9.github.io/pune-aqi/ as a project of its own: React and TypeScript, built
with Vite. It asks the public service for its answers and draws them. It asks no other address for anything:
the typefaces are files in `src/fonts/`, with their licences in `public/licences/`.

Until the switch, the live page is still the old one (`../page/`, built into `../docs/index.html`).
Why the page moved here, what was given up and the rules it is built by: `../docs/decisions.md`, 2026-12-24.

```bash
npm ci              # the packages, exactly as package-lock.json names them; no package runs a script
npm run dev         # the page on this computer, fed with the saved answers in fixtures/: no internet needed
npm run dev:live    # the same, asking the live service through Vite's own proxy
npm run lint        # Biome: style and common mistakes
npm run typecheck   # TypeScript, strict
npm test            # Vitest
npm run build       # the files that are deployed, in dist/
npm run size        # is the build inside its size limits?
npm run check       # all of the above, as CI runs them
```

Node 26. Every version in `package.json` is exact.

## The page's words

Every sentence of today's page was approved and stays in the same words (`../docs/decisions.md`, 2026-12-24).
So no component writes a sentence of its own. The words are in `src/text/`:

| File            | What is in it                                                                                    | Held by                                                         |
| --------------- | ------------------------------------------------------------------------------------------------ | --------------------------------------------------------------- |
| `fixed.json`    | Sentences of today's page, word for word                                                         | `../tests/test_web.py`: each is in `../page/template.html`      |
| `approved.json` | New sentences that Vaibhav said yes to                                                           | `../tests/test_web.py`: the decisions log quotes each           |
| `drafts.json`   | New sentences that wait for his yes                                                              | Nothing: they come to him on a list before the switch           |
| `changes.json`  | What is reworded or removed from today's page: today's words, the new words, the day of his yes  | `../tests/test_web.py`: with a yes, the decisions log quotes it |
| `sentences.ts`  | Sentences built from the service's numbers, in today's page's words                              | `src/text/sentences.test.ts`, on the saved answers              |
| `stations.json` | The short names of the stations, as today's page lists them                                      | `../tests/test_web.py`: equal to what `build_page.py` writes    |
| `links.json`    | The addresses the page links to. A visitor follows them; the page itself asks none of them       | `../tests/test_web_text.py`: they are today's page's links      |

Two more checks hold the words. `../tests/test_web_text.py` lists every piece of text of today's page, from its
markup and from its script, and holds that each is in this project in the same words, or on the list in
`changes.json`. And `src/text/same-words.test.ts` lets today's page be the judge: it runs today's page on a set
of answers and compares every sentence it writes with this project's sentence for the same answers.

## The look in a real browser

```bash
npm run build && node browser/look.mjs
```

Pictures of the whole built page, on a desktop and on a phone, in `browser/pictures/` (not in git). The script uses
the Chrome that is installed on this computer, with an empty temporary profile and no window, and downloads
nothing. The page gets its answers from `fixtures/`, and a request to any other address is refused and
reported. A picture whose name starts with `made-up` shows made-up numbers, for a state the real answers do
not have. For every picture the script checks: no fault that axe can find, nothing sticks out to the side,
the picture of the air draws as many specks as its words say, and no level's name is shown without the three
sentences about 24-hour averages.
