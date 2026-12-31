// The look in a real browser: pictures of the built page.
//
//   npm run build && node browser/look.mjs
//
// It serves dist/ on this computer, opens it in the Chrome that is installed here, with an empty temporary
// profile and no window, and answers the page's questions from the saved answers in fixtures/. The page can
// reach nothing else: a request to any other address is refused and reported. Nothing is downloaded.
// For every picture it also checks: no fault that axe can find, nothing sticks out to the side, the
// picture of the air draws as many specks as its words say, none of them cut off, and no level's name is
// shown without the three sentences about 24-hour averages.
// The browser's clock is set to Berlin on purpose: the page must show Indian time all the same.
import { spawn } from "node:child_process";
import { mkdirSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import { chromium } from "@playwright/test";

const WEB = fileURLToPath(new URL("../", import.meta.url));
const PICTURES = fileURLToPath(new URL("./pictures/", import.meta.url));
const PAGE = "http://127.0.0.1:4173";
const SERVICE = "https://pune-aqi-api.onrender.com";
const NIGDI = 12236457;

const saved = (name) => readFileSync(`${WEB}fixtures/2026-12-24/${name}.json`, "utf8");
const WORDS = JSON.parse(readFileSync(`${WEB}src/text/fixed.json`, "utf8"));
const LEVELS = ["Good", "Satisfactory", "Moderate", "Poor", "Very poor", "Severe"];
const ANSWERS = {
  "/stations": saved("stations"),
  "/status": saved("pashan-status"),
  "/stats": saved("pashan-stats"),
  "/forecast": saved("pashan-forecast"),
  [`/status?sensor_id=${NIGDI}`]: saved("nigdi-status"),
  [`/stats?sensor_id=${NIGDI}`]: saved("nigdi-stats"),
  [`/forecast?sensor_id=${NIGDI}`]: saved("nigdi-forecast"),
};
const ASKED_AT = JSON.parse(ANSWERS["/forecast"]).generated_at;

/** The real forecast with the hour furthest ahead changed to made-up numbers. Only for pictures whose name says "made-up". */
function madeUp(point, lower, upper) {
  const forecast = JSON.parse(ANSWERS["/forecast"]);
  Object.assign(forecast.forecasts.at(-1), { point, lower, upper });
  return { ...ANSWERS, "/forecast": JSON.stringify(forecast) };
}

/** Nigdi's real answers with a made-up record of the main model over this many checked hours (invented numbers). */
function madeUpChecked(hours) {
  const stats = JSON.parse(ANSWERS[`/stats?sensor_id=${NIGDI}`]);
  const score = {
    scored_hours: hours,
    mae: 12.34,
    bias: -3.21,
    coverage_80: 0.8,
    mean_width: 40.1,
    persistence_mae: 15.67,
    first_scored: "2026-12-24T21:30:00Z",
    last_scored: "2026-12-26T03:30:00Z",
  };
  Object.assign(stats.live, score);
  stats.live_by_tier = [{ tier: "full", ...score }];
  stats.lead_time.forecasts_issued = hours + 20;
  return { ...ANSWERS, [`/stats?sensor_id=${NIGDI}`]: JSON.stringify(stats) };
}

/** MADE UP: the real forecast cut down to its first hours, one for each of these invented forecasts. */
function madeUpPoints(points) {
  const forecast = JSON.parse(ANSWERS["/forecast"]);
  forecast.forecasts = forecast.forecasts
    .slice(0, points.length)
    .map((row, at) => ({ ...row, point: points[at], lower: points[at] * 0.75, upper: points[at] * 1.4 }));
  return { ...ANSWERS, "/forecast": JSON.stringify(forecast) };
}

/** MADE UP: Pashan's live record of 606 checked hours with these invented numbers in place of the real ones. */
function madeUpRecord(numbers) {
  const stats = JSON.parse(ANSWERS["/stats"]);
  for (const record of [stats.live, ...stats.live_by_tier.filter((tier) => tier.tier === "full")]) {
    Object.assign(record, numbers);
  }
  return { ...ANSWERS, "/stats": JSON.stringify(stats) };
}

/** MADE UP: Pashan's hours ahead handed out as Nigdi's, with the hours at `places` taken out. */
function madeUpNigdiHours(places) {
  const forecast = JSON.parse(ANSWERS["/forecast"]);
  const theirs = JSON.parse(ANSWERS[`/forecast?sensor_id=${NIGDI}`]);
  Object.assign(forecast, { sensor_id: NIGDI, station: theirs.station });
  forecast.forecasts = forecast.forecasts.filter((_, at) => !places.includes(at));
  return { ...ANSWERS, [`/forecast?sensor_id=${NIGDI}`]: JSON.stringify(forecast) };
}

const HOUR = "Thursday 24 December, 4 in the afternoon";
const FIRST = "Thursday 24 December, 1 at night";
const THIRD = "Thursday 24 December, 3 at night";
const NOTHING = "No forecast is on file for the hours ahead.";
const DESKTOP = { width: 1280, height: 900 };
const PHONE = { width: 360, height: 780 };
const NIGDIS = `/?sensor_id=${NIGDI}`;

// Each picture is of the whole page, from its title to its credits.
const SHOTS = [
  { name: "pashan-desktop", path: "/", ...DESKTOP, waitFor: HOUR },
  { name: "pashan-phone", path: "/", ...PHONE, waitFor: HOUR },
  // the narrowest phone the page is made for
  { name: "pashan-narrowest-phone", path: "/", width: 320, height: 700, waitFor: HOUR, open: true },
  { name: "nigdi-nothing-ahead-desktop", path: NIGDIS, ...DESKTOP, waitFor: NOTHING },
  { name: "nigdi-nothing-ahead-phone", path: NIGDIS, ...PHONE, waitFor: NOTHING },
  // every part that folds away, opened: what a visitor finds behind the titles
  { name: "pashan-all-open-desktop", path: "/", ...DESKTOP, waitFor: HOUR, open: true },
  // a station with one model size, with hours ahead and three of them without a forecast
  {
    name: "made-up-nigdi-hours-desktop",
    path: NIGDIS,
    ...DESKTOP,
    waitFor: HOUR,
    answers: madeUpNigdiHours([5, 9, 10]),
    open: true,
  },
  { name: "made-up-nigdi-hours-phone", path: NIGDIS, ...PHONE, waitFor: HOUR, answers: madeUpNigdiHours([5, 9, 10]) },
  // the service does not answer
  {
    name: "no-answer-desktop",
    path: "/",
    ...DESKTOP,
    waitFor: "The service did not answer.",
    answers: {},
    refuses: 503,
  },
  { name: "no-answer-phone", path: "/", ...PHONE, waitFor: "The service did not answer.", answers: {}, refuses: 503 },
  // the saved copy, opened by ?saved in the address
  {
    name: "saved-copy-desktop",
    path: "/?saved",
    ...DESKTOP,
    waitFor: "This is a saved copy from Thursday 24 December, 00:54. It is not live.",
  },
  {
    name: "saved-copy-phone",
    path: "/?saved",
    ...PHONE,
    waitFor: "This is a saved copy from Thursday 24 December, 00:54. It is not live.",
  },
  // a new station's first day of checks: the page says how many are checked and shows no number of the live record
  {
    name: "made-up-five-checked-desktop",
    path: NIGDIS,
    ...DESKTOP,
    waitFor: "5 forecasts have been checked so far. The record is shown when 24 are checked.",
    answers: madeUpChecked(5),
  },
  { name: "made-up-severe-desktop", path: "/", ...DESKTOP, waitFor: HOUR, answers: madeUp(285.2, 190.4, 431.7) },
  { name: "made-up-good-phone", path: "/", ...PHONE, waitFor: HOUR, answers: madeUp(17.6, 11.9, 26.2) },
  // far above anything Pune has had: every speck is drawn all the same, and a number of three digits must fit
  { name: "made-up-900-desktop", path: "/", ...DESKTOP, waitFor: HOUR, answers: madeUp(900.3, 672.5, 1273.0) },
  { name: "made-up-900-phone", path: "/", ...PHONE, waitFor: HOUR, answers: madeUp(900.3, 672.5, 1273.0) },
  // the two forecasts for which the words under the picture differ: one speck, and none
  { name: "made-up-one-phone", path: "/", ...PHONE, waitFor: HOUR, answers: madeUp(1.2, 0.9, 1.7) },
  { name: "made-up-zero-phone", path: "/", ...PHONE, waitFor: HOUR, answers: madeUp(0, 0, 0.4) },
  // The sentences of the second round (31 December 2026), in the states that the saved answers do not have.
  // Three forecasts that show the same number: the sentence under the number says that they are the same
  { name: "made-up-same-desktop", path: "/", ...DESKTOP, waitFor: THIRD, answers: madeUpPoints([47.6, 48.2, 48.4]) },
  { name: "made-up-same-phone", path: "/", ...PHONE, waitFor: THIRD, answers: madeUpPoints([47.6, 48.2, 48.4]) },
  // one forecast on file, for the hour that comes next: "The next hour" over the chart, nothing under the number
  { name: "made-up-one-hour-desktop", path: "/", ...DESKTOP, waitFor: FIRST, answers: madeUpPoints([47.8]) },
  { name: "made-up-one-hour-phone", path: "/", ...PHONE, waitFor: FIRST, answers: madeUpPoints([47.8]) },
  // a record that is behind "same as now", with a range above its aim
  {
    name: "made-up-behind-desktop",
    path: "/",
    ...DESKTOP,
    waitFor: HOUR,
    answers: madeUpRecord({ mae: 16.2, coverage_80: 0.812 }),
  },
  // a record that is equal to "same as now", with a range at its aim
  {
    name: "made-up-equal-phone",
    path: "/",
    ...PHONE,
    waitFor: HOUR,
    answers: madeUpRecord({ mae: 15.72, coverage_80: 0.8 }),
  },
  // while the page asks again: the line beside "Ask again" says so, and the button stays where it was
  { name: "asking-again-desktop", path: "/", ...DESKTOP, waitFor: HOUR, again: true },
  { name: "asking-again-phone", path: "/", ...PHONE, waitFor: HOUR, again: true },
];

async function served() {
  for (let tries = 0; tries < 50; tries += 1) {
    try {
      if ((await fetch(PAGE)).ok) return;
    } catch {}
    await new Promise((done) => setTimeout(done, 200));
  }
  throw new Error(`the built page did not come up at ${PAGE}. Run: npm run build`);
}

mkdirSync(PICTURES, { recursive: true });
// the folder holds the pictures of this run and no older ones
for (const old of readdirSync(PICTURES)) {
  if (old.endsWith(".png")) rmSync(`${PICTURES}${old}`);
}
const server = spawn("npx", ["vite", "preview", "--port", "4173", "--strictPort", "--host", "127.0.0.1"], {
  cwd: WEB,
  stdio: "ignore",
});
const problems = [];
let browser;
try {
  await served();
  browser = await chromium.launch({ channel: "chrome", headless: true });
  for (const shot of SHOTS) {
    const context = await browser.newContext({
      viewport: { width: shot.width, height: shot.height },
      deviceScaleFactor: 2,
      timezoneId: "Europe/Berlin",
    });
    let asksAgain = false; // after the press of "Ask again" no answer comes: the picture is of the page while it asks
    await context.route("**/*", (route) => {
      const address = new URL(route.request().url());
      if (address.origin === PAGE) return route.continue();
      if (address.origin === SERVICE) {
        if (asksAgain) return undefined; // the question stays open until the picture is taken and the page is closed
        const body = (shot.answers ?? ANSWERS)[address.pathname + address.search];
        return route.fulfill({
          status: body ? 200 : (shot.refuses ?? 404),
          contentType: "application/json",
          headers: { "access-control-allow-origin": "*" },
          body: body ?? '{"detail":"no model for that sensor"}',
        });
      }
      problems.push(`${shot.name}: the page asked another address: ${address.href}`);
      return route.abort();
    });
    const page = await context.newPage();
    page.on("console", (message) => {
      // a picture of "no answer" is made by refusing the page's questions: the browser notes each refusal itself
      const expected = shot.refuses && message.text().includes(`status of ${shot.refuses}`);
      if (!expected) problems.push(`${shot.name}: console ${message.type()}: ${message.text()}`);
    });
    page.on("pageerror", (error) => problems.push(`${shot.name}: error on the page: ${error.message}`));
    await page.clock.setFixedTime(new Date(ASKED_AT));
    await page.goto(PAGE + shot.path);
    await page.getByText(shot.waitFor, { exact: true }).first().waitFor();
    if (shot.open) {
      await page.evaluate(() => {
        for (const fold of document.querySelectorAll("details")) fold.open = true;
      });
    }
    if (shot.again) {
      asksAgain = true;
      await page.getByRole("button", { name: "Ask again" }).click();
      await page.getByText("Asking the service.", { exact: true }).waitFor();
    }
    await page.evaluate(() => document.fonts.ready);
    const fonts = await page.evaluate(() =>
      [...document.fonts].filter((f) => f.status === "loaded").map((f) => `${f.family} ${f.weight}`),
    );
    await page.screenshot({ path: `${PICTURES}${shot.name}.png`, fullPage: true });
    // axe looks for faults a screen reader or a reader with weak sight would meet: contrast, names, structure
    const found = await new AxeBuilder({ page }).analyze();
    for (const fault of found.violations) {
      problems.push(`${shot.name}: axe: ${fault.id} (${fault.nodes.length}): ${fault.help}`);
    }
    // nothing may stick out to the side: a phone would then scroll sideways
    const wider = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (wider > 0) problems.push(`${shot.name}: the page is ${wider} px wider than the screen`);
    // the picture of the air must show what its words say: that many specks, and each of them whole
    const picture = await page.evaluate(() => {
      const drawing = document.querySelector("figure svg");
      if (!drawing) return null;
      const edge = drawing.getBoundingClientRect();
      const specks = [...drawing.querySelectorAll("g[data-specks] circle")].map((s) => s.getBoundingClientRect());
      const cut = specks.filter(
        (s) =>
          s.left < edge.left - 0.5 ||
          s.right > edge.right + 0.5 ||
          s.top < edge.top - 0.5 ||
          s.bottom > edge.bottom + 0.5,
      );
      return { drawn: specks.length, cut: cut.length, words: document.querySelector("figcaption")?.textContent ?? "" };
    });
    if (picture) {
      const said = picture.words.startsWith("No specks") ? 0 : Number.parseInt(picture.words, 10);
      if (said !== picture.drawn) {
        problems.push(`${shot.name}: the picture draws ${picture.drawn} specks and its words say "${picture.words}"`);
      }
      if (picture.cut) problems.push(`${shot.name}: ${picture.cut} of ${picture.drawn} specks are cut off at the edge`);
    }
    // the rule for every state: a level's name is never shown without the three sentences about 24-hour averages
    const alone = await page.evaluate(
      ([names, note]) => {
        const found = [];
        const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        for (let node = texts.nextNode(); node; node = texts.nextNode()) {
          const text = node.textContent ?? "";
          if (text === note) continue;
          for (const name of names) {
            if (new RegExp(`(^|[^A-Za-z])${name}(?![A-Za-z])`).test(text) && !found.includes(name)) found.push(name);
          }
        }
        return document.body.textContent.includes(note) ? [] : found;
      },
      [LEVELS, WORDS.scaleNote],
    );
    if (alone.length) {
      problems.push(`${shot.name}: the page names ${alone.join(", ")} without the sentences about 24-hour averages`);
    }
    const specks = picture ? `  specks: ${picture.drawn} drawn, ${picture.cut} cut off` : "";
    console.log(`${shot.name}.png  ${shot.width} px wide  fonts: ${fonts.sort().join(", ")}${specks}`);
    await context.close();
  }
} finally {
  if (browser) await browser.close();
  server.kill();
}
console.log(problems.length ? problems.join("\n") : "console messages, errors and requests to other addresses: none");
process.exit(problems.length ? 1 : 0);
