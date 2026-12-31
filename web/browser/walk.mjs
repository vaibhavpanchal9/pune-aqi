// The walk through the built page in a real browser: what a picture cannot show.
//
//   npm run build && node browser/walk.mjs
//
// It serves dist/ on this computer and opens it in the Chrome that is installed here, with an empty temporary
// profile and no window, as look.mjs does. The page's questions are answered from the saved answers in
// fixtures/, and a request to any other address is refused and reported. Then it does what a visitor does:
//   - the keyboard alone: every control is reached by the Tab key, shows where the focus is, and works by keys
//   - a visitor who asked their device for less motion: nothing on the page moves
//   - the states: no answer and "Try again", the saved copy and the way back, a slow service, a station the
//     service refuses, asking again with no answer
//   - asking again: the line beside "Ask again" says so, the button stays where it was pressed, and a screen
//     reader is handed that line as a status that no busy part holds back
//   - the sentences of the second round, each read off the page in each of its states: the lowest and the
//     highest forecast on file, what the record's numbers say, and the title "The next hour". The states
//     that the saved answers do not have are MADE UP here, and each check says so
//   - the wait: from the third second on the saved copy is offered, and it opens with the connection gone
//   - a pointer on the chart: a mouse that only passes leaves the hour as it was, and a click keeps one
//   - a phone: a tap on the chart picks an hour, and a scroll that starts on the chart picks none
//   - the lines of text: no line of small text is longer than 80 characters, and no paragraph ends with
//     one word alone on its last line
//   - the states of development: a word like ?state=holes in the address, which shows made-up numbers on a
//     developer's computer, changes nothing on the built page
// It prints one line for each check and ends with an error if one failed. Nothing is downloaded.
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const WEB = fileURLToPath(new URL("../", import.meta.url));
const PAGE = "http://127.0.0.1:4175";
const SERVICE = "https://pune-aqi-api.onrender.com";
const NIGDI = 12236457;
const HOUR = "Thursday 24 December, 4 in the afternoon";

const saved = (name) => readFileSync(`${WEB}fixtures/2026-12-24/${name}.json`, "utf8");
const ANSWERS = {
  "/stations": saved("stations"),
  "/status": saved("pashan-status"),
  "/stats": saved("pashan-stats"),
  "/forecast": saved("pashan-forecast"),
  [`/status?sensor_id=${NIGDI}`]: saved("nigdi-status"),
  [`/stats?sensor_id=${NIGDI}`]: saved("nigdi-stats"),
  [`/forecast?sensor_id=${NIGDI}`]: saved("nigdi-forecast"),
};

/** MADE UP: the saved forecast cut down to its first hours, one for each of these invented forecasts. */
function madeUpPoints(points) {
  const forecast = JSON.parse(ANSWERS["/forecast"]);
  forecast.forecasts = forecast.forecasts
    .slice(0, points.length)
    .map((row, at) => ({ ...row, point: points[at], lower: points[at] * 0.75, upper: points[at] * 1.4 }));
  return { ...ANSWERS, "/forecast": JSON.stringify(forecast) };
}

/** The saved forecast without the hours at these places: real numbers, and hours that have no forecast. */
function withoutHours(places) {
  const forecast = JSON.parse(ANSWERS["/forecast"]);
  forecast.forecasts = forecast.forecasts.filter((_, at) => !places.includes(at));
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

/** MADE UP: Nigdi with a live record of the main model over this many checked hours, in invented numbers. */
function madeUpChecked(hours, numbers) {
  const stats = JSON.parse(ANSWERS[`/stats?sensor_id=${NIGDI}`]);
  const score = {
    scored_hours: hours,
    bias: -3.21,
    mean_width: 40.1,
    first_scored: "2026-12-24T21:30:00Z",
    last_scored: "2026-12-26T03:30:00Z",
    ...numbers,
  };
  Object.assign(stats.live, score);
  stats.live_by_tier = [{ tier: "full", ...score }];
  stats.lead_time.forecasts_issued = hours + 20;
  return { ...ANSWERS, [`/stats?sensor_id=${NIGDI}`]: JSON.stringify(stats) };
}

const checks = [];
const check = (what, ok, note = "") => checks.push({ what, ok: Boolean(ok), note });
const outside = [];
const noises = [];

/** A page in a fresh browser context. `service` says how the service behaves, and can be changed on the way.
    `answers` are what the service says: the saved answers, or made-up ones for a state they do not have. */
async function open(
  browser,
  { width = 1280, height = 900, path = "/", options = {}, service = {}, answers = ANSWERS } = {},
) {
  const context = await browser.newContext({ viewport: { width, height }, timezoneId: "Europe/Berlin", ...options });
  const how = { status: null, delay: 0, only: null, ...service };
  const questions = []; // what this page asked the service, in order
  await context.route("**/*", async (route) => {
    const address = new URL(route.request().url());
    if (address.origin === PAGE) return route.continue();
    if (address.origin !== SERVICE) {
      outside.push(address.href);
      return route.abort();
    }
    const asked = address.pathname + address.search;
    questions.push(asked);
    const body = answers[asked];
    const refused = how.status && (!how.only || how.only.test(asked));
    if (how.delay) await new Promise((done) => setTimeout(done, how.delay));
    return route
      .fulfill({
        status: refused ? how.status : body ? 200 : 404,
        contentType: "application/json",
        headers: { "access-control-allow-origin": "*" },
        body: refused || !body ? '{"detail":"refused"}' : body,
      })
      .catch(() => {}); // the page has given this question up, or is closed: there is nobody to answer
  });
  await context.addInitScript(MARK);
  const page = await context.newPage();
  page.on("console", (message) => {
    // a refusal that this script makes on purpose is noted by the browser itself
    if (!/status of (404|503)/.test(message.text())) noises.push(`${message.type()}: ${message.text()}`);
  });
  page.on("pageerror", (error) => noises.push(`error on the page: ${error.message}`));
  await page.goto(PAGE + path);
  return { page, how, questions, close: () => context.close() };
}

/** One part of the walk. A step that throws is one failed check, and the other parts still run. */
async function part(name, steps) {
  try {
    await steps();
  } catch (problem) {
    check(`${name}: every step could be taken`, false, String(problem).split("\n")[0]);
  }
}

const shows = (page, words, timeout = 8000) =>
  page
    .getByText(words, { exact: true })
    .first()
    .waitFor({ timeout })
    .then(
      () => true,
      () => false,
    );
const when = (page) => page.locator("section[aria-label='The forecast'] p").first().innerText();

/** What stands in the block with the number, line by line, and whether the last line stands under the number
    and above the sentence about India's scale. */
const underTheNumber = (page) =>
  page.evaluate(() => {
    const flat = (part) => part.textContent.replace(/\s+/g, " ").trim();
    const sheet = document.querySelector("section[aria-label='The forecast']");
    const number = [...sheet.querySelectorAll("p")].find((p) => flat(p).startsWith("around "));
    if (!number) return { lines: [], placed: false };
    const lines = [...number.parentElement.querySelectorAll(":scope > p")];
    const scale = [...sheet.querySelectorAll("p")].find((p) => flat(p).endsWith("on India's scale."));
    const last = lines[lines.length - 1].getBoundingClientRect();
    return {
      lines: lines.map(flat),
      placed:
        lines[lines.length - 1] !== number &&
        last.top >= number.getBoundingClientRect().bottom - 1 &&
        Boolean(scale) &&
        last.bottom <= scale.getBoundingClientRect().top + 1 &&
        last.height > 0,
    };
  });

/** The record's glance in the answer's sheet: the sentences between its title and its bars, and what the bars say. */
const glance = (page) =>
  page.evaluate(() => {
    const flat = (part) => part.textContent.replace(/\s+/g, " ").trim();
    const sheet = document.querySelector("section[aria-label='The forecast']");
    const title = [...sheet.querySelectorAll("p")].find((p) => flat(p) === "How it has done so far");
    if (!title) return { lines: [], bars: "" };
    const lines = [];
    let at = title.nextElementSibling;
    for (; at && at.tagName === "P"; at = at.nextElementSibling) lines.push(flat(at));
    return { lines, bars: at ? flat(at) : "" };
  });
const same = (one, other) => JSON.stringify(one) === JSON.stringify(other);
/** The three numbers that the bars draw: this model's miss, the miss of "same as now", the readings in 100. */
const drawn = (bars) =>
  /this model ?([\d.]+) ?same as now ?([\d.]+).*out of 100 ?(\d+) in 100 ?The upright mark/
    .exec(bars)
    ?.slice(1)
    .join(" ") ?? "";

/** What has the focus now: its name as a visitor meets it, and whether the page shows where it is.
    The control is tagged, so that the same controls can be looked at again when they do not have the focus. */
const focused = (page) =>
  page.evaluate(() => {
    const at = document.activeElement;
    if (!at || at === document.body) return null;
    at.setAttribute("data-walk-stop", "");
    const name =
      at.getAttribute("aria-label") ||
      (at.matches("input[type=radio]") ? at.parentElement.textContent : at.textContent) ||
      "";
    return { name: name.replace(/\s+/g, " ").trim(), marked: window.walkMarked(at) };
  });

/** The page's own way to say where the focus is: an outline on the control itself, on the label beside a
    hidden radio button, or around the chart. */
const MARK = () => {
  window.walkMarked = (at) =>
    [at, at.nextElementSibling, at.parentElement].filter(Boolean).some((part) => {
      const style = getComputedStyle(part);
      return style.outlineStyle !== "none" && Number.parseFloat(style.outlineWidth) > 0;
    });
};

async function served() {
  for (let tries = 0; tries < 50; tries += 1) {
    try {
      if ((await fetch(PAGE)).ok) return;
    } catch {}
    await new Promise((done) => setTimeout(done, 200));
  }
  throw new Error(`the built page did not come up at ${PAGE}. Run: npm run build`);
}

const server = spawn("npx", ["vite", "preview", "--port", "4175", "--strictPort", "--host", "127.0.0.1"], {
  cwd: WEB,
  stdio: "ignore",
});
let browser;
try {
  await served();
  browser = await chromium.launch({ channel: "chrome", headless: true });

  // ---------------------------------------------------------------- the keyboard alone
  await part("the keyboard alone", async () => {
    {
      const { page, close } = await open(browser);
      await shows(page, HOUR);
      const stops = [];
      for (let presses = 0; presses < 60; presses += 1) {
        await page.keyboard.press("Tab");
        const at = await focused(page);
        if (!at) break;
        stops.push(at);
      }
      const expected = [
        "Pashan",
        "What is PM2.5?",
        "What is µg/m³?",
        "What is the range?",
        "Hour of the forecast",
        "Show these hours as a table",
        "What is the average miss?",
        "What is “same as now”?",
        "The same record for each size of the model",
        "The README shows where, with the numbers.",
        "So the weather is not used.",
        "One passed: Transport Nagar-Nigdi.",
        "The code on GitHub",
        "The service's own documentation",
        "/forecast",
        "/stats",
        "/status",
        "The log of decisions",
        "The service, described",
        "The runbook",
        "Ask again",
        "Hind's licence",
        "Newsreader's licence",
      ];
      const names = stops.map((stop) => stop.name);
      check(
        `the Tab key reaches every control, in the page's order: ${expected.length} stops`,
        JSON.stringify(names) === JSON.stringify(expected),
        `reached: ${names.join(" | ")}`,
      );
      const unmarked = stops.filter((stop) => !stop.marked).map((stop) => stop.name);
      check("each of them shows where the focus is", unmarked.length === 0, `no mark on: ${unmarked.join(" | ")}`);
      // the same controls without the focus: none may show the mark, or the check above would prove nothing
      const always = await page.evaluate(() => {
        document.activeElement?.blur();
        const stops = [...document.querySelectorAll("[data-walk-stop]")];
        return { stops: stops.length, marked: stops.filter((stop) => window.walkMarked(stop)).length };
      });
      check(
        "and none of them shows that mark when it does not have the focus",
        always.stops === expected.length && always.marked === 0,
        `${always.marked} of ${always.stops} controls show it without the focus`,
      );

      // the stations: the arrow keys move between them, as between any radio buttons
      await page.getByRole("radio", { name: "Pashan" }).focus();
      await page.keyboard.press("ArrowRight");
      check("the arrow keys change the station", await shows(page, "Transport Nagar-Nigdi, Pune: the air a day ahead"));
      await page.keyboard.press("ArrowLeft");
      check(
        "and change it back",
        (await shows(page, "Pashan, Pune: the air a day ahead")) && (await shows(page, HOUR)),
      );

      // the chart: the arrow keys, Home and End pick an hour, and the answer above changes with it
      const chart = page.getByRole("slider", { name: "Hour of the forecast" });
      await chart.focus();
      const picked = [];
      for (const key of ["ArrowLeft", "Home", "ArrowRight", "End"]) {
        await page.keyboard.press(key);
        picked.push((await when(page)).replace("Thursday 24 December, ", ""));
      }
      check(
        "on the chart the keys pick an hour, and the answer above changes",
        picked.join(" | ") === "3 in the afternoon | 1 at night | 2 at night | 4 in the afternoon",
        picked.join(" | "),
      );
      check(
        "the chart says the picked hour to a screen reader",
        (await chart.getAttribute("aria-valuetext")) === "Thursday 16:00: around 48, between 36 and 68",
        await chart.getAttribute("aria-valuetext"),
      );
      // the picture of the air: a sun at 4 in the afternoon, none at 1 at night
      const suns = () => page.locator("section[aria-label='The forecast'] figure svg > circle").count();
      const byDay = await suns();
      await page.keyboard.press("Home");
      const atNight = await suns();
      await page.keyboard.press("End");
      check(
        "the picture of the air has a sun for an hour of the day, and none for an hour of the night",
        byDay === 1 && atNight === 0,
        `${byDay} by day, ${atNight} at night`,
      );

      // a part that folds away opens by Enter
      await page.getByText("Show these hours as a table").focus();
      await page.keyboard.press("Enter");
      check("Enter opens a part that folds away", await page.getByRole("table").first().isVisible());
      await page.getByText("What is PM2.5?").focus();
      await page.keyboard.press("Enter");
      check(
        "Enter opens plain words",
        await page.getByText("It is far too fine to see.", { exact: false }).isVisible(),
      );

      await page.getByRole("button", { name: "Ask again" }).focus();
      await page.keyboard.press("Enter");
      // while the page asks, the line beside the button says so: when the answers are back, it says "Asked on" again
      const back = await page
        .getByText(/^Asked on /)
        .waitFor({ timeout: 8000 })
        .then(
          () => true,
          () => false,
        );
      check("Enter on “Ask again” asks again, and the page stays", (await shows(page, HOUR)) && back);
      await close();
    }
  });

  // ---------------------------------------------------------------- less motion
  await part("less motion", async () => {
    for (const motion of ["reduce", "no-preference"]) {
      const { page, close } = await open(browser, { options: { reducedMotion: motion } });
      await shows(page, HOUR);
      await page.getByRole("slider").focus();
      await page.keyboard.press("Home");
      const moving = await page.evaluate(
        () =>
          [...document.querySelectorAll("*")].filter((part) => {
            const style = getComputedStyle(part);
            return (
              style.animationName !== "none" ||
              style.transitionDuration.split(",").some((time) => Number.parseFloat(time) > 0)
            );
          }).length,
      );
      check(
        motion === "reduce"
          ? "for a visitor who asked for less motion, nothing on the page moves"
          : "and nothing moves for anyone else either: the page has no motion",
        moving === 0,
        `${moving} parts with a motion`,
      );
      await close();
    }
  });

  // ---------------------------------------------------------------- the states
  await part("the states", async () => {
    {
      const { page, how, close } = await open(browser, { service: { status: 503 } });
      check(
        "no answer: the page says so, with its two buttons",
        (await shows(page, "The service did not answer.")) &&
          (await page.getByRole("button", { name: "Show a saved copy" }).isVisible()),
      );
      // by the keyboard: the pressed button leaves the page, and the focus goes to the answer's sheet
      await page.getByRole("button", { name: "Try again" }).focus();
      await page.keyboard.press("Enter");
      const after = await focused(page);
      check(
        "after “Try again” the keyboard's focus is on the answer's sheet, and the page shows it",
        after?.name === "The forecast" && after.marked,
        JSON.stringify(after),
      );
      await shows(page, "The service did not answer.");
      how.status = null;
      await page.getByRole("button", { name: "Try again" }).click();
      check("“Try again” asks again, and the forecast comes", await shows(page, HOUR));
      await close();
    }
    {
      const { page, how, close } = await open(browser, { service: { status: 503 } });
      await shows(page, "The service did not answer.");
      await page.getByRole("button", { name: "Show a saved copy" }).focus();
      await page.keyboard.press("Enter");
      check(
        "the saved copy says at the top that it is not live",
        await shows(page, "This is a saved copy from Thursday 24 December, 00:54. It is not live."),
      );
      const onSheet = await focused(page);
      check(
        "after “Show a saved copy” the focus is on the answer's sheet",
        onSheet?.name === "The forecast" && onSheet.marked,
        JSON.stringify(onSheet),
      );
      check(
        "it says when its answers are from",
        await shows(page, "These answers are from Thursday 24 December at 00:54."),
      );
      how.status = null;
      await page.getByRole("button", { name: "Try the live service" }).first().focus();
      await page.keyboard.press("Enter");
      const backOnSheet = await focused(page);
      check(
        "and after “Try the live service” too",
        backOnSheet?.name === "The forecast" && backOnSheet.marked,
        JSON.stringify(backOnSheet),
      );
      // the saved copy shows the same hour as the live answers: the sign of being live again is the button "Ask again"
      const live = await page
        .getByRole("button", { name: "Ask again" })
        .waitFor({ timeout: 8000 })
        .then(
          () => true,
          () => false,
        );
      check(
        "“Try the live service” leads back",
        live && (await shows(page, HOUR)) && (await page.getByText(/This is a saved copy/).count()) === 0,
      );
      await close();
    }
    {
      const { page, how, close } = await open(browser, { path: "/?saved", service: { status: 503 } });
      check(
        "?saved in the address opens the saved copy straight away",
        await shows(page, "This is a saved copy from Thursday 24 December, 00:54. It is not live."),
      );
      how.status = null;
      await page.getByRole("button", { name: "Try the live service" }).first().click();
      await page.getByRole("button", { name: "Ask again" }).waitFor({ timeout: 8000 });
      check(
        "after “Try the live service” the word ?saved has left the address",
        !new URL(page.url()).searchParams.has("saved"),
        page.url(),
      );
      await close();
    }
    {
      const { page, close } = await open(browser, { service: { delay: 4500 } });
      const asking = await shows(page, "Asking the service.", 2000);
      const waking = await shows(page, "Waking the service.", 4000);
      const counted = await page.getByText(/ s so far\.$/).count();
      check(
        "a slow service: first “Asking the service.”, after three seconds “Waking the service.” with its count",
        asking && waking && counted === 1,
      );
      check("and then the forecast", await shows(page, HOUR, 10000));
      await close();
    }
    {
      const only = new RegExp(`stations|sensor_id=${NIGDI}`);
      const { page, how, close } = await open(browser, {
        path: `/?sensor_id=${NIGDI}`,
        service: { status: 503, only: /stations/ },
      });
      how.status = 404;
      how.only = only;
      await page.reload();
      check(
        "a station that the service refuses is told apart from no answer",
        (await shows(page, "The service has no forecast for this station.")) &&
          !(await page.getByRole("button", { name: "Try again" }).count()),
      );
      await close();
    }
    {
      // asking again: the answers stay on the page at full strength until the new ones come
      const { page, how, close } = await open(browser);
      await shows(page, HOUR);
      how.delay = 1500;
      await page.getByRole("button", { name: "Ask again" }).click();
      // the mark is on the part of main that holds what the new answers replace, and not on the line that says so
      const marked = await page
        .waitForFunction(
          () => document.querySelector("main > [aria-busy]")?.getAttribute("aria-busy") === "true",
          null,
          { timeout: 1200 },
        )
        .then(
          () => true,
          () => false,
        );
      const during = await page.evaluate(() => {
        const main = document.querySelector("main");
        const paler = [main, ...main.querySelectorAll("*")].filter(
          (part) =>
            Number(getComputedStyle(part).opacity) < 1 &&
            part.textContent.trim() !== "" &&
            !part.closest("svg") &&
            part.tagName !== "INPUT",
        );
        const part = document.querySelector("main > [aria-busy]");
        return { busy: part?.getAttribute("aria-busy"), holds: part?.children.length, paler: paler.length };
      });
      check(
        "while the page asks again, a screen reader is told that it is busy, and no text is shown paler",
        marked && during.busy === "true" && during.holds === 4 && during.paler === 0,
        JSON.stringify({ marked, ...during }),
      );
      await page.waitForFunction(
        () => document.querySelector("main > [aria-busy]")?.getAttribute("aria-busy") === "false",
      );
      await close();
    }
    {
      const { page, how, close } = await open(browser);
      await shows(page, HOUR);
      how.status = 503;
      await page.getByRole("button", { name: "Ask again" }).click();
      check(
        "asking again with no answer: the page keeps what it shows and says so",
        (await shows(page, "The service did not answer this time. The page still shows the last answers.")) &&
          (await shows(page, HOUR)),
      );
      await close();
    }
  });

  // ---------------------------------------------------------------- asking again
  await part("asking again", async () => {
    for (const [where, width, height] of [
      ["at desktop width", 1280, 900],
      ["on a phone", 360, 780],
    ]) {
      const { page, how, close } = await open(browser, { width, height });
      await shows(page, HOUR);
      const button = page.getByRole("button", { name: "Ask again" });
      await button.scrollIntoViewIfNeeded();
      const line = page.locator("main [role=status]");
      // where the button stands on the page, and how long the page is
      const place = async () => {
        const box = await button.boundingBox();
        const [scrolled, long] = await page.evaluate(() => [window.scrollY, document.documentElement.scrollHeight]);
        return [box.x, box.y + scrolled, long].map((at) => Math.round(at * 2) / 2).join(" ");
      };
      const before = { says: await line.innerText(), place: await place() };
      how.delay = 2500;
      await button.click();
      const asking = await shows(page, "Asking the service.", 2000);
      const during = {
        says: await line.innerText(),
        place: await place(),
        times: await page.getByText("Asking the service.", { exact: true }).count(),
        hour: await when(page),
      };
      if (width === 1280) {
        check(
          "while the page asks again, the line beside “Ask again” says “Asking the service.”, and the answer stays",
          asking &&
            before.says.startsWith("Asked on Thursday 24 December at 00:54.") &&
            during.says === "Asking the service." &&
            during.times === 1 &&
            during.hour === HOUR,
          JSON.stringify({ before: before.says, ...during }),
        );
        // What Chrome hands to a screen reader. A screen reader may hold back what a busy part says until the
        // part is no longer busy (WAI-ARIA 1.2, aria-busy): so the line must be in no part that is marked.
        const hand = await page.context().newCDPSession(page);
        await hand.send("Accessibility.enable");
        const { nodes } = await hand.send("Accessibility.getFullAXTree");
        const byId = new Map(nodes.map((node) => [node.nodeId, node]));
        const busy = (node) => (node.properties ?? []).some((one) => one.name === "busy" && one.value?.value);
        const says = (node) => (node.childIds ?? []).map((id) => byId.get(id)?.name?.value ?? "").join("");
        const status = nodes.find((node) => node.role?.value === "status" && says(node) === "Asking the service.");
        const around = [];
        for (let at = status && byId.get(status.parentId); at; at = byId.get(at.parentId)) around.push(at);
        const live = status?.properties?.find((one) => one.name === "live")?.value?.value;
        check(
          "a screen reader is handed that line as a polite status, and no part around it is marked as busy",
          status &&
            live === "polite" &&
            !busy(status) &&
            around.some((node) => node.role?.value === "main") &&
            !around.some(busy) &&
            nodes.filter(busy).length === 1,
          `live: ${live}; busy parts around the line: ${around.filter(busy).length}; busy parts on the page: ${nodes.filter(busy).length}`,
        );
      }
      check(
        `${where} the button stays where it was pressed, and the page keeps its length`,
        asking && during.place === before.place,
        `before the press: ${before.place} | while the page asks: ${during.place}`,
      );
      const answered = await page
        .getByText(/^Asked on Thursday 24 December at 00:54\./)
        .waitFor({ timeout: 8000 })
        .then(
          () => true,
          () => false,
        );
      if (width === 1280) {
        check(
          "when the answers come, the line says again when they are from, and the button is still in its place",
          answered &&
            (await page.getByText("Asking the service.", { exact: true }).count()) === 0 &&
            (await place()) === before.place,
          `${await line.innerText()} | ${await place()}`,
        );
      }
      await close();
    }
  });

  // ---------------------------------------------------------------- the sentences of the second round
  await part("the sentences of the second round", async () => {
    const ACROSS = "Of the 16 forecasts on file, the lowest is 48 and the highest is 93.";
    const RECORD =
      "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same as now” with 15.7, and 75 readings in 100 fell inside the range, fewer than the aim of 80.";
    const NIGDIS_TEST =
      "In the test, over all 2,863 scored hours, the forecasts missed by 11.3 on average, less than “same as now” with 13.1, and 76 readings in 100 fell inside the range, fewer than the aim of 80.";
    const NOTHING = "No forecast is on file for the hours ahead.";
    const NUMBER = "around 48µg/m³";
    const TABLE = "The table under the chart has every value.";
    /** One state of the page: what it says under the number, over the chart, in the chart's own words for a
        screen reader, and in the record's glance. */
    const state = async ({ path = "/", answers = ANSWERS, waitFor = HOUR, service = {} } = {}) => {
      const { page, close } = await open(browser, { path, answers, service });
      const there = await shows(page, waitFor);
      const title = page.locator("#hours-title");
      const drawing = page.locator("svg[role=img][aria-label^='Forecast and range']");
      const seen = {
        there,
        number: await underTheNumber(page),
        title: (await title.count()) ? await title.innerText() : null,
        chart: (await drawing.count()) === 1 ? await drawing.getAttribute("aria-label") : null,
        glance: await glance(page),
        all: (await page.locator("body").innerText()).replace(/\s+/g, " "),
      };
      return { page, close, seen };
    };

    {
      const { page, close, seen } = await state();
      check(
        `Pashan, under the number and above the sentence about the scale: “${ACROSS}”`,
        seen.there && same(seen.number.lines, [HOUR, NUMBER, ACROSS]) && seen.number.placed,
        JSON.stringify(seen.number),
      );
      check(
        `Pashan, in the record's glance, between its title and its bars: “${RECORD}”`,
        same(seen.glance.lines, [RECORD]) &&
          /Live, since 13 November ?606 hours/.test(seen.glance.bars) &&
          drawn(seen.glance.bars) === "14.8 15.7 75",
        JSON.stringify(seen.glance),
      );
      // the sentence under the number speaks of all the forecasts on file: another hour, and it is as it was
      await page.getByRole("slider").focus();
      await page.keyboard.press("Home");
      const other = await underTheNumber(page);
      check(
        "the sentence under the number stays as it is when another hour is picked",
        same(other.lines, ["Thursday 24 December, 1 at night", "around 84µg/m³", ACROSS]) && other.placed,
        JSON.stringify(other),
      );
      await close();
    }
    {
      const said = "Of the 13 forecasts on file, the lowest is 48 and the highest is 93.";
      const { close, seen } = await state({ answers: withoutHours([5, 9, 10]) });
      check(
        `three hours without a forecast are not counted: “${said}”`,
        seen.there &&
          same(seen.number.lines, [HOUR, NUMBER, said]) &&
          seen.title === "13 of the next 16 hours have a forecast" &&
          seen.chart === `Forecast and range for 13 of the next 16 hours. ${TABLE}`,
        JSON.stringify([seen.number.lines, seen.title, seen.chart]),
      );
      await close();
    }
    {
      const said = "The 3 forecasts on file are the same: 48.";
      const hour = "Thursday 24 December, 3 at night";
      const { close, seen } = await state({ answers: madeUpPoints([47.6, 48.2, 48.4]), waitFor: hour });
      check(
        `MADE UP, three forecasts that show the same number: “${said}”`,
        seen.there &&
          same(seen.number.lines, [hour, NUMBER, said]) &&
          seen.number.placed &&
          seen.title === "The next 3 hours",
        JSON.stringify([seen.number, seen.title]),
      );
      await close();
    }
    {
      const hour = "Thursday 24 December, 1 at night";
      const { close, seen } = await state({ answers: madeUpPoints([47.8]), waitFor: hour });
      check(
        "MADE UP, one forecast on file: the title over the chart reads “The next hour”, and no sentence stands under the number",
        seen.there &&
          seen.title === "The next hour" &&
          same(seen.number.lines, [hour, NUMBER]) &&
          !seen.all.includes("forecasts on file") &&
          !seen.all.includes("The next 1 hours"),
        JSON.stringify([seen.title, seen.number.lines]),
      );
      check(
        "MADE UP, one forecast on file: the chart tells a screen reader “Forecast and range for the next hour.”",
        seen.chart === `Forecast and range for the next hour. ${TABLE}`,
        seen.chart,
      );
      await close();
    }
    {
      const said = "Of the 2 forecasts on file, the lowest is 48 and the highest is 56.";
      const hour = "Thursday 24 December, 2 at night";
      const { close, seen } = await state({ answers: madeUpPoints([47.8, 55.7]), waitFor: hour });
      check(
        `MADE UP, two forecasts on file: the title keeps its number, “The next 2 hours”, and so do the chart's words; under the number: “${said}”`,
        seen.there &&
          seen.title === "The next 2 hours" &&
          seen.chart === `Forecast and range for the next 2 hours. ${TABLE}` &&
          same(seen.number.lines, [hour, "around 56µg/m³", said]),
        JSON.stringify([seen.title, seen.chart, seen.number.lines]),
      );
      await close();
    }
    {
      const { close, seen } = await state({ path: `/?sensor_id=${NIGDI}`, waitFor: NOTHING });
      check(
        `Nigdi, no hour ahead and nothing checked: no number, so no sentence under one; in the record, after the sentence that nothing is checked yet: “${NIGDIS_TEST}”`,
        seen.there &&
          seen.number.lines.length === 0 &&
          seen.title === null &&
          !seen.all.includes("forecasts on file") &&
          seen.glance.lines.length === 2 &&
          seen.glance.lines[0].startsWith("No forecast for this station has been checked yet.") &&
          seen.glance.lines[1] === NIGDIS_TEST &&
          /In the test ?over all 2,863 scored hours/.test(seen.glance.bars) &&
          drawn(seen.glance.bars) === "11.3 13.1 76",
        JSON.stringify(seen.glance),
      );
      await close();
    }
    const AHEAD = "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same as now” with 15.7,";
    const BELOW = "and 75 readings in 100 fell inside the range, fewer than the aim of 80.";
    for (const [name, numbers, said, bars] of [
      [
        "a record that is behind “same as now”",
        { mae: 16.2 },
        `Over 606 checked hours the forecasts missed by 16.2 on average, more than “same as now” with 15.7, ${BELOW}`,
        "16.2 15.7 75",
      ],
      [
        "a record that is equal to “same as now”",
        { mae: 15.72 },
        `Over 606 checked hours the forecasts missed by 15.7 on average, as much as “same as now”, ${BELOW}`,
        "15.7 15.7 75",
      ],
      [
        "a range above its aim",
        { coverage_80: 0.812 },
        `${AHEAD} and 81 readings in 100 fell inside the range, more than the aim of 80.`,
        "14.8 15.7 81",
      ],
      [
        "a range at its aim",
        { coverage_80: 0.8 },
        `${AHEAD} and 80 readings in 100 fell inside the range, which is the aim.`,
        "14.8 15.7 80",
      ],
    ]) {
      const { close, seen } = await state({ answers: madeUpRecord(numbers) });
      check(
        `MADE UP, ${name}: “${said}”`,
        // the bars under the sentence draw the numbers that the sentence says
        seen.there && same(seen.glance.lines, [said]) && drawn(seen.glance.bars) === bars,
        JSON.stringify(seen.glance),
      );
      await close();
    }
    {
      // a live record over five hours of 21.9 against 33.3, with 93 readings in 100 inside the range
      const few = madeUpChecked(5, { mae: 21.94, persistence_mae: 33.3, coverage_80: 0.93 });
      const count = "5 forecasts have been checked so far. The record is shown when 24 are checked.";
      const { close, seen } = await state({ path: `/?sensor_id=${NIGDI}`, answers: few, waitFor: NOTHING });
      check(
        "MADE UP, five hours checked: after the sentence about the count, the test's sentence; no number of the live record is anywhere on the page",
        seen.there &&
          same(seen.glance.lines, [count, NIGDIS_TEST]) &&
          !["21.9", "33.3", "93 in 100", "93 readings"].some((number) => seen.all.includes(number)),
        JSON.stringify(seen.glance.lines),
      );
      await close();
    }
    {
      const enough = madeUpChecked(24, { mae: 21.94, persistence_mae: 33.3, coverage_80: 0.93 });
      const said =
        "Over 24 checked hours the forecasts missed by 21.9 on average, less than “same as now” with 33.3, and 93 readings in 100 fell inside the range, more than the aim of 80.";
      const { close, seen } = await state({ path: `/?sensor_id=${NIGDI}`, answers: enough, waitFor: NOTHING });
      check(
        `MADE UP, 24 hours checked: the sentence is the live record's, and the test's is gone: “${said}”`,
        seen.there &&
          same(seen.glance.lines, [said]) &&
          /Live, since 25 December ?24 hours/.test(seen.glance.bars) &&
          drawn(seen.glance.bars) === "21.9 33.3 93",
        JSON.stringify(seen.glance),
      );
      await close();
    }
    {
      const copy = "This is a saved copy from Thursday 24 December, 00:54. It is not live.";
      const { close, seen } = await state({ path: "/?saved", service: { status: 503 }, waitFor: copy });
      check(
        "the saved copy has both sentences, from its own forecasts and its own record",
        seen.there && same(seen.number.lines, [HOUR, NUMBER, ACROSS]) && same(seen.glance.lines, [RECORD]),
        JSON.stringify([seen.number.lines, seen.glance.lines]),
      );
      await close();
    }
  });

  // ---------------------------------------------------------------- the wait
  await part("the wait", async () => {
    {
      const { page, close } = await open(browser, { service: { delay: 9000 } });
      const saved = page.getByRole("button", { name: "Show a saved copy" });
      const early = (await shows(page, "Asking the service.", 2000)) && (await saved.count()) === 0;
      const waking = await shows(page, "Waking the service.", 5000);
      check(
        "while the service wakes, the saved copy is offered from the third second on, and not before",
        early &&
          waking &&
          (await saved.isVisible()) &&
          (await page.getByRole("button", { name: "Try again" }).count()) === 0,
      );
      const silent = await page.evaluate(() => {
        const counts = [...document.querySelectorAll("[role=status] [aria-live=off]")];
        return counts.length === 1 && /^\d+ s so far\.$/.test(counts[0].textContent);
      });
      check("the count of seconds is in the sentence, and marked as not to be read out", silent);
      // the connection goes. The saved copy's files were fetched when its button appeared.
      await page.context().setOffline(true);
      await saved.focus();
      await page.keyboard.press("Enter");
      check(
        "with the connection gone the saved copy still opens: its files were fetched with its button",
        await shows(page, "This is a saved copy from Thursday 24 December, 00:54. It is not live."),
      );
      const at = await focused(page);
      check(
        "and the keyboard's focus is on the answer's sheet",
        at?.name === "The forecast" && at.marked,
        JSON.stringify(at),
      );
      await page.context().setOffline(false);
      await page.waitForTimeout(7000); // the answers that were on their way come to nobody: no noise may follow
      await close();
    }
  });

  // ---------------------------------------------------------------- a pointer on the chart
  await part("a pointer on the chart", async () => {
    {
      const { page, close } = await open(browser);
      await shows(page, HOUR);
      const chart = page.getByRole("slider");
      await chart.scrollIntoViewIfNeeded();
      const edge = await chart.boundingBox();
      const on = { x: edge.x + edge.width * 0.3, y: edge.y + edge.height * 0.5 };
      const off = { x: on.x, y: edge.y - 60 };
      await page.mouse.move(off.x, off.y);
      await page.mouse.move(on.x, on.y, { steps: 4 });
      const over = await when(page);
      await page.mouse.move(off.x, off.y, { steps: 4 });
      const left = await when(page);
      check(
        "a mouse that only passes over the chart reads another hour, and leaves the hour as it was",
        over !== HOUR && left === HOUR,
        `over the chart: ${over} | after it left: ${left}`,
      );
      await page.mouse.move(on.x, on.y, { steps: 4 });
      await page.mouse.down();
      await page.mouse.up();
      await page.mouse.move(off.x, off.y, { steps: 4 });
      const kept = await when(page);
      check("a click on the chart keeps the hour under it, also after the mouse has left", kept === over, kept);
      await close();
    }
  });

  // ---------------------------------------------------------------- a phone
  await part("a phone", async () => {
    {
      const { page, close } = await open(browser, {
        width: 360,
        height: 780,
        options: { hasTouch: true, isMobile: true },
      });
      await shows(page, HOUR);
      // on a phone the chart is far down the page: the tap goes to a place on the chart itself, scrolled into view
      const chart = page.getByRole("slider");
      await chart.scrollIntoViewIfNeeded();
      {
        // a thumb that lands on the chart to scroll the page: the browser takes the touch for the scroll
        await chart.evaluate((slider) => {
          window.walkTouches = [];
          for (const kind of ["pointerdown", "pointercancel", "pointerup"])
            slider.addEventListener(kind, (event) => window.walkTouches.push(`${kind}:${event.pointerType}`));
        });
        const box = await chart.boundingBox();
        const from = await page.evaluate(() => window.scrollY);
        const hand = await page.context().newCDPSession(page);
        await hand.send("Input.synthesizeScrollGesture", {
          x: Math.round(box.x + box.width * 0.3),
          y: Math.round(box.y + box.height * 0.5),
          yDistance: 220,
          gestureSourceType: "touch",
          speed: 600,
        });
        const to = await page.evaluate(() => window.scrollY);
        const touches = await page.evaluate(() => window.walkTouches.join(" "));
        check(
          "on a phone a scroll that starts on the chart moves the page, and picks no hour",
          to !== from &&
            touches.includes("pointerdown:touch") &&
            touches.includes("pointercancel:touch") &&
            (await when(page)) === HOUR,
          `the page moved from ${from} to ${to}; the chart was told: ${touches}; the hour: ${await when(page)}`,
        );
        await chart.scrollIntoViewIfNeeded();
      }
      const edge = await chart.boundingBox();
      await chart.tap({ position: { x: edge.width * 0.3, y: edge.height * 0.5 } });
      const tapped = await when(page);
      check(
        "on a phone a tap on the chart picks an hour",
        tapped !== HOUR && tapped.startsWith("Thursday 24 December, "),
        tapped,
      );
      await page.getByRole("radio", { name: "Transport Nagar-Nigdi" }).tap();
      check(
        "and a tap on a station changes the station",
        await shows(page, "No forecast is on file for the hours ahead."),
      );
      const wider = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      check("nothing sticks out to the side", wider <= 0, `${wider} px`);
      await close();
    }
  });

  // ---------------------------------------------------------------- the lines of text
  await part("the lines of text", async () => {
    // Every paragraph, list item and caption that is plain running text, with every fold open: its lines as a
    // browser breaks them, counted word by word from where each word is drawn.
    const lines = () =>
      page_lines.evaluate(() => {
        for (const fold of document.querySelectorAll("details")) fold.open = true;
        const found = [];
        for (const part of document.querySelectorAll("p, li, figcaption")) {
          const style = getComputedStyle(part);
          if (!["block", "list-item"].includes(style.display)) continue;
          if ([...part.children].some((child) => getComputedStyle(child).display !== "inline")) continue;
          const rows = [];
          const texts = document.createTreeWalker(part, NodeFilter.SHOW_TEXT);
          for (let text = texts.nextNode(); text; text = texts.nextNode()) {
            for (const word of text.data.matchAll(/\S+/g)) {
              const range = document.createRange();
              range.setStart(text, word.index);
              range.setEnd(text, word.index + word[0].length);
              const box = range.getClientRects()[0];
              if (!box) continue;
              // words of one line overlap in height, however large or small their letters are
              const row = rows.find(
                (one) =>
                  Math.min(one.bottom, box.bottom) - Math.max(one.top, box.top) >
                  Math.min(one.bottom - one.top, box.height) / 2,
              );
              if (row) {
                row.words.push(word[0]);
                row.top = Math.min(row.top, box.top);
                row.bottom = Math.max(row.bottom, box.bottom);
              } else rows.push({ top: box.top, bottom: box.bottom, words: [word[0]] });
            }
          }
          if (rows.length === 0) continue;
          const said = rows.map((row) => row.words.join(" "));
          found.push({
            small: Number.parseFloat(style.fontSize) < 16,
            longest: Math.max(...said.map((line) => line.length)),
            alone: rows.length > 1 && rows[rows.length - 1].words.length === 1,
            starts: said[0].slice(0, 40),
            last: said[said.length - 1],
          });
        }
        return found;
      });
    let page_lines;
    const lonely = [];
    for (const width of [1280, 390, 320]) {
      const { page, close } = await open(browser, { width, height: 900 });
      await shows(page, HOUR);
      page_lines = page;
      const found = await lines();
      if (width === 1280) {
        const small = found.filter((one) => one.small);
        const long = small.filter((one) => one.longest > 80);
        check(
          `on a desktop no line of small text is longer than 80 characters: ${small.length} pieces of small text`,
          small.length > 10 && long.length === 0,
          long.map((one) => `${one.longest} in “${one.starts}…”`).join(" | "),
        );
      }
      lonely.push(...found.filter((one) => one.alone).map((one) => `at ${width}: “${one.last}” ends “${one.starts}…”`));
      check(`at ${width} pixels the page has running text to look at`, found.length > 30, `${found.length} pieces`);
      await close();
    }
    check(
      "no paragraph ends with one word alone on its last line: at 1280, 390 and 320 pixels",
      lonely.length === 0,
      lonely.join(" | "),
    );
  });

  // ---------------------------------------------------------------- the states of development
  await part("the states of development", async () => {
    // On a developer's computer a word in the address opens a state, two of them with made-up numbers
    // (src/api/saved-dev.ts). The built page must not know these words: with each of them it must be the same
    // page as without, with the same words on it, asking the service the same questions, and as fast.
    const seen = async (path) => {
      const started = Date.now();
      const { page, questions, close } = await open(browser, { path });
      const there = await shows(
        page,
        path.includes(String(NIGDI)) ? "No forecast is on file for the hours ahead." : HOUR,
      );
      const took = Date.now() - started;
      const lines = (await page.locator("body").innerText()).split("\n").filter((line) => !line.startsWith("Asked on"));
      await close();
      return { there, took, lines, questions: [...questions].sort().join(" ") };
    };
    const differs = (one, plain) => {
      if (!one.there) return "the forecast did not come";
      if (one.took >= 3000) return `it took ${one.took} ms`;
      if (one.questions !== plain.questions) return `it asked ${one.questions}`;
      const at = one.lines.findIndex((line, index) => line !== plain.lines[index]);
      if (at >= 0 || one.lines.length !== plain.lines.length)
        return `other words on the page: ${one.lines[at] ?? "fewer lines"}`;
      return "";
    };
    const pashan = await seen("/");
    const nigdi = await seen(`/?sensor_id=${NIGDI}`);
    check(
      "the page without a word in its address shows words and asks the service its four questions",
      pashan.there &&
        nigdi.there &&
        pashan.lines.length > 30 &&
        pashan.questions === "/forecast /stations /stats /status",
      `${pashan.lines.length} lines; asked ${pashan.questions}`,
    );
    for (const word of ["no-answer", "slow", "refused", "holes", "checked-5"]) {
      const notes = [
        differs(await seen(`/?state=${word}`), pashan),
        differs(await seen(`/?state=${word}&sensor_id=${NIGDI}`), nigdi),
      ].filter(Boolean);
      check(
        `?state=${word} in the address changes nothing on the built page, for either station`,
        notes.length === 0,
        notes.join(" | "),
      );
    }
  });

  check("the page asked no address but its own and the service's", outside.length === 0, outside.join(", "));
  check("no message and no error in the browser's console", noises.length === 0, noises.join(" | "));
} finally {
  if (browser) await browser.close();
  server.kill();
}
for (const { what, ok, note } of checks)
  console.log(`${ok ? "ok     " : "FAILED "} ${what}${ok || !note ? "" : `\n         ${note}`}`);
const failed = checks.filter((one) => !one.ok).length;
console.log(`${checks.length} checks, ${failed} failed`);
process.exit(failed ? 1 : 0);
