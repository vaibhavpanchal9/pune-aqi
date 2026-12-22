# The live page's sources

`docs/index.html`, the page at https://vaibhavpanchal9.github.io/pune-aqi/, is built from this folder.
It is one file with no libraries; the fonts and a saved copy of three real answers are packed into it.

| File | What it is |
|---|---|
| `template.html` | The page: styles, markup and script. This is the file to edit. |
| `saved_answers.json` | Three real answers of the service (`/health`, `/stats`, `/forecast`) from 28 November 2026, 12:56 IST. The page shows them only when the service cannot be reached and the reader asks, and marks them as saved. |
| `fonts/` | Khand 600 and Hind 400 and 600 (Indian Type Foundry, latin subset) with their licences (SIL Open Font License 1.1). |
| `check.js` | A look at the page in a real browser, in every state it can be in, for Pashan and for the second station. Optional: needs Node and Playwright. |

```bash
python build_page.py            # writes docs/index.html
python build_page.py --check    # changes nothing; says whether docs/index.html is up to date
python -m pytest tests/test_page.py -q
```

Never edit `docs/index.html` by hand. A push that changes it changes the live page a few minutes later.
