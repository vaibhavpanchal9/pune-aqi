# Deployment

**Live:** https://pune-aqi-api.onrender.com (interactive documentation at `/docs`)

## What runs where

| piece | where | started by |
|---|---|---|
| ingestion and forecasts | GitHub Actions (`.github/workflows/ingest.yml`) | cron-job.org, every hour |
| database | Neon Postgres, Singapore, free plan | always there; sleeps when idle |
| API | Render free web service, Singapore, Docker | `render.yaml` in this repository |

## The API on Render

- Built from the Dockerfile whenever a push changes a file that is inside the image (`buildFilter` in
  `render.yaml`). Docs and notes do not trigger a build. The API tests run inside the build.
- One setting lives only in Render's dashboard: `DATABASE_URL`, the read-only connection string.
- Health check path is `/` (a static answer), so the health check does not wake the database.
- Free plan: 0.1 CPU, 512 MB; sleeps after 15 minutes without traffic; the first request after that
  takes about a minute; 750 hours a month.

## The database user the API uses

`aqi_api`, made by `make_readonly_role.py`: SELECT on five tables, a 5 second statement timeout, at most
10 connections. Verified at creation on 18 Nov: it read 151,949 readings and a DELETE was refused.

To change its password: `python -m aqi.tools.make_readonly_role --rotate`, then copy without displaying it
(`grep '^API_DATABASE_URL=' .env | cut -d= -f2- | tr -d '\n' | pbcopy`), paste into Render >
pune-aqi-api > Environment > DATABASE_URL, and save. Render redeploys with the new value.

## Latency

Two clocks. *End to end* is what a visitor waits: server plus network. *Server only* is the API's own
time, reported in the `Server-Timing` header on every answer; it does not depend on the visitor.
`python -m aqi.tools.bench --url <address>` measures both.

| measured from Pune | end to end p50 | end to end p95 | server only |
|---|---|---|---|
| 17 Nov 18:59 UTC, good connection (`results/latency_2026-11-17.csv`) | 176-181 ms | 251-320 ms | not yet measured |
| 18 Nov 04:51 UTC, slow connection (`results/latency_cold_2026-11-18.csv`) | 1.8-2.5 s | 2.3-3.6 s | not yet measured |
| 18 Nov 15:48 UTC (`results/latency_2026-11-18.csv`) | 259-285 ms | 361-487 ms | about 1 ms from memory |

Server time for an answer that is not in memory (the first request after the cache expires):
`/forecast` 44 ms, `/stats` 81 ms, and `/health` 617 ms on a call that also had to wake the database.

On the slow connection a single round trip to the server took 1.4 s (`curl -w`: connect 1.4 s, TLS 2.8 s,
first byte 4.1 s), so 2 seconds per request was three round trips of network and no server time at all.
That measurement is why the header exists.

**Cold start.** The free host sleeps after 15 minutes without traffic. The first request then took
25 s, 18 s and 14 s on three occasions on 18 Nov. Open the address a minute before a demo.

## The old page on GitHub Pages (28 Nov to 25 Dec 2026)

This is how the old page was served until the switch of 25 December 2026. It holds again if the way back is
taken (the end of the next section).

https://vaibhavpanchal9.github.io/pune-aqi/ was the file `docs/index.html`. GitHub Pages served the `docs/`
folder of the `main` branch (repository Settings > Pages > Deploy from a branch > `main`, `/docs`).

- **Nothing is built.** The empty file `docs/.nojekyll` tells GitHub to serve the folder as it is. A push
  that changes `docs/` is live a minute or two later ("pages build and deployment" under Actions).
- **The page has no server.** The reader's browser asks the API on Render directly. That is why the API
  allows other sites to read it ([api.md](api.md)).
- **Page and API are apart on purpose.** The API sleeps when nobody uses it and can take up to a minute
  to wake. The page is there at once, and says that the service is waking.
- **Everything in `docs/` has a web address now.** These documents were public on GitHub already.
- **Render ignores the page.** `docs/` is not in the build filter of `render.yaml`, so a change to the
  page does not rebuild the API.

## The live page: a React project, deployed by CI (since 25 Dec 2026)

https://vaibhavpanchal9.github.io/pune-aqi/ is the page that `web/` builds. The switch to it was two things on
the same day, in this order: Vaibhav set the Source of Pages to "GitHub Actions" (repository Settings > Pages >
Build and deployment), and after that the commit with the deploy job reached main (`decisions.md`, 2026-12-25
(4) and (7)).

- **Who deploys.** The last job of `.github/workflows/ci.yml`, named `deploy`. No other workflow can.
- **When.** On main alone, and only when every other job of the same run has passed: the Python tests on
  both versions, with the database and with no test skipped; the build of the API's image; and the
  frontend's lint, type check, tests, build and size limit. The job names all of them under `needs`, and
  GitHub skips a job when a job it needs has failed or was skipped. One run is one commit, so the tests
  passed on the commit that is deployed.
- **What.** The build that the `web` job checked and measured. Its last step keeps `web/dist` as the run's
  Pages artifact, and the deploy job hands that artifact to Pages. Nothing is built a second time.
- **With which rights.** Every job may read the repository, and nothing else. The deploy job alone has
  `pages: write` and `id-token: write`: the two rights that GitHub's documentation names as the least a
  deploy needs. It checks out nothing and runs no command.
- **With which actions.** GitHub's own, each with its version: `actions/upload-pages-artifact@v5` and
  `actions/deploy-pages@v5` (on 25 December 2026 both stood at v5.0.1), next to `actions/checkout@v5`,
  `actions/setup-python@v6` and `actions/setup-node@v7`, which CI used before.
- **Held by tests.** A deploy can only be tried by deploying. So `tests/test_deploy_page.py` reads the workflow
  file and holds every point above.
- **A push that CI skips deploys nothing.** CI skips a push that only changes documents, results or figures.
  The page is built from `web/` alone, so such a push changes nothing on it.
- **To deploy again without a change:** in the repository's Actions tab, run the newest `ci` run of main
  again. It tests again, and then deploys.
- **On main a newer run waits.** CI keeps one run per branch at a time. On main a newer run never cancels a
  run that is going: that run could be in the middle of a deploy, so it runs to its end, and the newer run
  starts after it. If a still newer run arrives while one waits, the waiting one is dropped before it starts
  and the newest takes its place. It holds the dropped commit's changes too. On a pull request a newer run
  still cancels the older one: nothing is deployed there.
- **`docs/` is no longer served.** With the Source "GitHub Actions", Pages serves what the deploy job hands
  it: the built page. The documents stay in the repository, and the page's links to them lead to GitHub.
  `docs/index.html`, the old page, stays in the repository as the way back.
- **The way back.** Vaibhav sets the Source back: "Deploy from a branch", `main`, `/docs`, Save. Then a new
  commit takes the deploy job out of `ci.yml` and puts the README's words back, so that a later run does
  not deploy over the old page. GitHub's documentation does not say what Pages serves between a change of
  the Source and the next deploy, so a gap of a few minutes is possible each way.
