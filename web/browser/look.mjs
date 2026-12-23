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
import { mkdirSync, readFileSync } from "node:fs";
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

const SHOTS = [
  { name: "pashan-desktop", path: "/", width: 1280, height: 900, waitFor: "Thursday 24 December, 4 in the afternoon" },
  { name: "pashan-phone", path: "/", width: 360, height: 780, waitFor: "Thursday 24 December, 4 in the afternoon" },
  {
    name: "nigdi-nothing-ahead-desktop",
    path: `/?sensor_id=${NIGDI}`,
    width: 1280,
    height: 900,
    waitFor: "No forecast is on file for the hours ahead.",
  },
  {
    name: "nigdi-nothing-ahead-phone",
    path: `/?sensor_id=${NIGDI}`,
    width: 360,
    height: 780,
    waitFor: "No forecast is on file for the hours ahead.",
  },
  {
    name: "made-up-severe-desktop",
    path: "/",
    width: 1280,
    height: 900,
    waitFor: "Thursday 24 December, 4 in the afternoon",
    answers: madeUp(285.2, 190.4, 431.7),
  },
  {
    name: "made-up-good-phone",
    path: "/",
    width: 360,
    height: 780,
    waitFor: "Thursday 24 December, 4 in the afternoon",
    answers: madeUp(17.6, 11.9, 26.2),
  },
  // a new station's first day of checks: the page says how many are checked and shows no number of the live record
  {
    name: "made-up-five-checked-desktop",
    path: `/?sensor_id=${NIGDI}`,
    width: 1280,
    height: 900,
    waitFor: "5 forecasts have been checked so far. The record is shown when 24 are checked.",
    answers: madeUpChecked(5),
  },
  {
    name: "made-up-five-checked-phone",
    path: `/?sensor_id=${NIGDI}`,
    width: 360,
    height: 780,
    waitFor: "5 forecasts have been checked so far. The record is shown when 24 are checked.",
    answers: madeUpChecked(5),
  },
  // far above anything Pune has had: every speck is drawn all the same, and a number of three digits must fit
  {
    name: "made-up-900-desktop",
    path: "/",
    width: 1280,
    height: 900,
    waitFor: "Thursday 24 December, 4 in the afternoon",
    answers: madeUp(900.3, 672.5, 1273.0),
  },
  {
    name: "made-up-900-phone",
    path: "/",
    width: 360,
    height: 780,
    waitFor: "Thursday 24 December, 4 in the afternoon",
    answers: madeUp(900.3, 672.5, 1273.0),
  },
  // the two forecasts for which the words under the picture differ: one speck, and none
  {
    name: "made-up-one-phone",
    path: "/",
    width: 360,
    height: 780,
    waitFor: "Thursday 24 December, 4 in the afternoon",
    answers: madeUp(1.2, 0.9, 1.7),
  },
  {
    name: "made-up-zero-phone",
    path: "/",
    width: 360,
    height: 780,
    waitFor: "Thursday 24 December, 4 in the afternoon",
    answers: madeUp(0, 0, 0.4),
  },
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
    await context.route("**/*", (route) => {
      const address = new URL(route.request().url());
      if (address.origin === PAGE) return route.continue();
      if (address.origin === SERVICE) {
        const body = (shot.answers ?? ANSWERS)[address.pathname + address.search];
        return route.fulfill({
          status: body ? 200 : 404,
          contentType: "application/json",
          headers: { "access-control-allow-origin": "*" },
          body: body ?? '{"detail":"no model for that sensor"}',
        });
      }
      problems.push(`${shot.name}: the page asked another address: ${address.href}`);
      return route.abort();
    });
    const page = await context.newPage();
    page.on("console", (message) => problems.push(`${shot.name}: console ${message.type()}: ${message.text()}`));
    page.on("pageerror", (error) => problems.push(`${shot.name}: error on the page: ${error.message}`));
    await page.clock.setFixedTime(new Date(ASKED_AT));
    await page.goto(PAGE + shot.path);
    await page.getByText(shot.waitFor).waitFor();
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
