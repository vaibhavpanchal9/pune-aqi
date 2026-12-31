// The same words: today's page and the new project are given the same answers, and what today's page writes
// is compared with the new project's sentences, letter for letter. Today's page is docs/index.html, the file
// that is live; old-page.ts runs its own script. Where the new page is meant to differ, the difference is on
// the list (changes.json, approved.json) and has a test of its own in sentences.test.ts.
import { afterEach, expect, test } from "vitest";
import type { Answers, Forecast, Station } from "../api/types";
import { hoursAhead, withoutForecast } from "../logic/hours";
import { one, thousands, whole } from "../logic/numbers";
import { recordOf, tierRows } from "../logic/record";
import { type OldPage, oldPage, type Says } from "../old-page";
import { NIGDI, nigdi, pashan } from "../test-answers";
import approved from "./approved.json";
import changes from "./changes.json";
import fixed from "./fixed.json";
import {
  askedSentence,
  availabilitySentence,
  chartSentence,
  chartValue,
  factsOf,
  gapsSentence,
  hourLabel,
  hoursLabel,
  hoursTitle,
  inHundred,
  lastForecastSentence,
  levelSentence,
  liveLabel,
  modelName,
  ownLearnedSentence,
  ownRangeSentence,
  ownTestSentence,
  pulseOf,
  rangeSentence,
  recordIntro,
  ruleInsideSentence,
  ruleMissSentence,
  savedSentence,
  testLabel,
  titleOf,
  whenOf,
  writtenSentence,
} from "./sentences";
import known from "./stations.json";

const [PASHAN_STATION, NIGDI_STATION] = known as [Station, Station];

let open: OldPage[] = [];
afterEach(() => {
  for (const page of open) page.close();
  open = [];
});

/** What the service says, by address: Pashan's answers at the plain addresses, another station's with its number. */
function says(answers: Answers, station: Station = PASHAN_STATION): Says {
  const at = (path: string) => (station === PASHAN_STATION ? path : `${path}?sensor_id=${station.sensor_id}`);
  return { [at("/status")]: answers.status, [at("/stats")]: answers.stats, [at("/forecast")]: answers.forecast };
}

/** Today's page with these answers on it, for this station. */
async function todays(answers: Answers, station: Station = PASHAN_STATION): Promise<OldPage> {
  const page = await oldPage({ ...says(pashan), ...says(answers, station) });
  open.push(page);
  if (station !== PASHAN_STATION) await page.choose(1);
  return page;
}

/** Everything today's page has written, read off the page. */
function theirs(page: OldPage) {
  const reading = page.shown("reading");
  return {
    title: page.title(),
    pulse: page.shown("pulse") ? page.text("pulse-text") : null,
    saved: page.shown("saved") ? page.text("saved-text") : null,
    waiting: page.shown("waiting")
      ? [page.text("wait-1"), page.text("wait-2"), page.shown("wait-3") ? page.text("wait-3") : null]
      : null,
    hour: reading
      ? {
          when: page.text("f-when"),
          point: page.text("f-point"),
          range: page.text("f-range"),
          written: page.text("f-written"),
          spoken: page.attribute("#chart", "aria-valuetext"),
        }
      : null,
    hours: reading
      ? {
          title: page.text("plot-title"),
          gaps: page.shown("gaps") ? page.text("gaps") : null,
          chart: page.attribute("#chart svg", "aria-label"),
          table: page.texts("#hours tr"),
        }
      : null,
    record: page.shown("rec-body")
      ? {
          intro: page.text("rec-intro"),
          short: page.shown("rec-short"),
          miss: page.texts("#miss .pair"),
          inside: page.texts("#inside .pair"),
          ruleMiss: page.shown("rule-miss") ? page.text("rule-miss") : null,
          ruleInside: page.shown("rule-inside") ? page.text("rule-inside") : null,
          availability: page.text("avail"),
          tiers: page.texts("#by-tier tr"),
        }
      : page.text("rec-missing"),
    facts: page.text("facts"),
    asked: page.text("asked").replace(/in \d+ ms/, "in N ms"),
    again: page.text("again"),
    own: page.shown("own")
      ? {
          learned: page.text("own-learned"),
          test: page.shown("own-test") ? page.text("own-test") : null,
          range: page.text("own-range"),
        }
      : null,
  };
}

/** The same, in the new project's words, for the hour at place `picked` (the last one, if none is named). */
function ours(answers: Answers, station: Station = PASHAN_STATION, picked = -1) {
  const { status, stats, forecast } = answers;
  const sensor = station.sensor_id;
  const oneTier = station.tiers === 1;
  const hours = forecast.forecasts;
  const slots = hoursAhead(forecast);
  const row = hours.at(picked) ?? null;
  const record = stats ? recordOf(stats) : null;
  const arrived = 1 + (status ? 1 : 0) + (stats ? 1 : 0);
  const timed = answers.saved ? answers : { ...answers, tookMs: 0, serverMs: 1.2 * arrived };
  const pair = (label: string, small: string, model: number, same: number) =>
    `${label}${small}${fixed.thisModel}: ${one(model)}${fixed.sameAsNow}: ${one(same)}`;
  return {
    title: titleOf(station.name),
    pulse: pulseOf(status, sensor)?.words ?? null,
    saved: answers.saved ? savedSentence(answers.saved) : null,
    waiting: row
      ? null
      : [
          fixed.nothingAhead,
          oneTier ? fixed.nothingAheadOneTier : fixed.nothingAheadSeveralTiers,
          lastForecastSentence(status, sensor),
        ],
    hour: row
      ? {
          when: whenOf(row),
          point: whole(row.point),
          range: `${levelSentence(row)} ${rangeSentence(row)}`,
          written: writtenSentence(row),
          spoken: chartValue(row),
        }
      : null,
    hours: row
      ? {
          title: hoursTitle(hours.length, slots.length),
          gaps: gapsSentence(withoutForecast(slots), oneTier),
          chart: chartSentence(hours.length, slots.length),
          table: slots.map((slot) =>
            slot.forecast
              ? [
                  hourLabel(slot.time),
                  whole(slot.forecast.point),
                  whole(slot.forecast.lower),
                  whole(slot.forecast.upper),
                  hourLabel(slot.forecast.issued_at),
                  modelName(slot.forecast.tier),
                ].join("")
              : hourLabel(slot.time) + fixed.noForecast,
          ),
        }
      : null,
    record:
      stats && record
        ? {
            intro: recordIntro(stats),
            short: record.short,
            miss: [
              ...(record.shown
                ? [
                    pair(
                      liveLabel(record.since),
                      hoursLabel(record.checked),
                      record.live.mae as number,
                      record.live.persistence_mae as number,
                    ),
                  ]
                : []),
              ...(record.test
                ? [
                    pair(
                      fixed.inTheTest,
                      testLabel(record.test.n_served),
                      record.test.mae_served,
                      record.test.persistence_served,
                    ),
                  ]
                : []),
            ],
            inside: [
              ...(record.shown
                ? [
                    `${liveLabel(record.since)}${hoursLabel(record.checked)}${inHundred(record.live.coverage_80 as number)}`,
                  ]
                : []),
              ...(record.test
                ? [
                    `${fixed.inTheTest}${testLabel(record.test.n_served)}${inHundred(record.test.coverage_served as number)}`,
                  ]
                : []),
            ],
            ruleMiss: ruleMissSentence(record.test),
            ruleInside: ruleInsideSentence(record.test),
            availability: availabilitySentence(stats),
            tiers: tierRows(stats).map((tier) =>
              tier.numbers
                ? `${modelName(tier.tier)}${thousands(tier.checked)}${one(tier.numbers.miss)}${one(tier.numbers.same)}${inHundred(tier.numbers.inside)}`
                : null,
            ),
          }
        : fixed.recordMissing,
    facts: factsOf(answers, sensor).join(" "),
    asked: askedSentence(timed).replace(/in \d+ ms/, "in N ms"),
    again: answers.saved ? fixed.tryLive : fixed.askAgain,
    own: oneTier
      ? {
          learned: ownLearnedSentence(station.name, stats),
          test: ownTestSentence(record?.test ?? null),
          range: row ? ownRangeSentence(row) : "",
        }
      : null,
  };
}

type Theirs = ReturnType<typeof theirs>;

/** The one place where the new page is meant to differ from today's (docs/decisions.md, 2026-12-24 (6)):
    a record over fewer than 24 checked hours shows no numbers. Where the new project gives none for a model
    size, today's row for it is set aside before the two are compared. */
function exceptTheRuleOf24(their: Theirs, our: ReturnType<typeof ours>): Theirs {
  if (typeof their.record === "string" || typeof our.record === "string") return their;
  const kept = their.record.tiers.map((row, at) =>
    (our.record as { tiers: (string | null)[] }).tiers[at] === null ? null : row,
  );
  return { ...their, record: { ...their.record, tiers: kept as string[] } };
}

/** The second place where the new page is meant to differ from today's (docs/decisions.md, 2026-12-31 (4)
    and (6)): with one forecast on file and no hour ahead without one, today's page writes “The next 1 hours”
    over the chart, and its chart tells a screen reader “Forecast and range for the next 1 hours.” The new
    page writes “The next hour” and says “Forecast and range for the next hour.” Where the new page says
    that, today's title and today's words of the chart must be exactly their wrong plurals, and are set aside
    before the two pages are compared. Everything else must still be the same. */
function exceptTheNextHour(their: Theirs, our: ReturnType<typeof ours>): Theirs {
  if (!their.hours || our.hours?.title !== approved.nextHour) return their;
  expect(their.hours.title).toBe("The next 1 hours");
  expect(their.hours.chart).toBe(`Forecast and range for the next 1 hours. ${fixed.chartTable}`);
  const chart = `${approved.chartNextHour} ${fixed.chartTable}`;
  return { ...their, hours: { ...their.hours, title: approved.nextHour, chart } };
}

/** The same forecast with the hours at these places taken out. */
const withoutHours = (forecast: Forecast, places: number[]): Forecast => ({
  ...forecast,
  forecasts: forecast.forecasts.filter((_, at) => !places.includes(at)),
});

/** MADE UP: Pashan's hours ahead, handed out as if they were Nigdi's. Nigdi had no hour ahead that night. */
const nigdiWithHours = (places: number[] = []): Answers => ({
  ...nigdi,
  forecast: { ...withoutHours(pashan.forecast, places), sensor_id: NIGDI, station: nigdi.forecast.station },
});

test("Pashan, as it was: every sentence of today's page is the new project's sentence", async () => {
  const page = await todays(pashan);
  expect(ours(pashan)).toEqual(theirs(page));
});

test("Pashan, hour by hour: for each of the 16 hours the four sentences and the chart's words are the same", async () => {
  const page = await todays(pashan);
  page.key("Home");
  for (let picked = 0; picked < pashan.forecast.forecasts.length; picked += 1) {
    expect(ours(pashan, PASHAN_STATION, picked).hour).toEqual(theirs(page).hour);
    page.key("ArrowRight");
  }
});

test("Nigdi, as it was: no hour ahead, nothing checked, the test's numbers by their names", async () => {
  const page = await todays(nigdi, NIGDI_STATION);
  expect(ours(nigdi, NIGDI_STATION)).toEqual(theirs(page));
});

test("hours without a forecast: one alone, then a run and two more, for a station with smaller models", async () => {
  for (const places of [[5], [3, 7, 8, 9], [1, 2, 4, 9, 10, 11, 14]]) {
    const holes = { ...pashan, forecast: withoutHours(pashan.forecast, places) };
    const page = await todays(holes);
    expect(ours(holes)).toEqual(theirs(page));
    expect(theirs(page).hours?.gaps).toContain(`No forecast for ${places.length} of these hours: `);
  }
});

test("hours without a forecast for a station with one model size, which gets the other reason", async () => {
  for (const places of [[], [5], [3, 7, 8, 9]]) {
    const made = nigdiWithHours(places);
    const page = await todays(made, NIGDI_STATION);
    expect(ours(made, NIGDI_STATION)).toEqual(theirs(page));
  }
});

test("one hour ahead alone, and one hour left of many: 'has a forecast', and the chart's own words", async () => {
  const all = pashan.forecast.forecasts.map((_, at) => at);
  for (const keep of [0, 9, 15]) {
    const one = {
      ...pashan,
      forecast: withoutHours(
        pashan.forecast,
        all.filter((at) => at !== keep),
      ),
    };
    const page = await todays(one);
    const [their, our] = [theirs(page), ours(one)];
    expect(our).toEqual(exceptTheNextHour(their, our));
    // The first hour alone is the hour that comes next: no hour ahead is without a forecast. There today's
    // page writes its wrong plural, over the chart and in the chart's own words for a screen reader, and the
    // new page “The next hour”. One hour left of many reads the same on both pages, in both places.
    const among = `1 of the next ${keep + 1} hours has a forecast`;
    expect([their.hours?.title, our.hours?.title]).toEqual(
      keep === 0 ? ["The next 1 hours", "The next hour"] : [among, among],
    );
    const table = "The table under the chart has every value.";
    const amongSaid = `Forecast and range for 1 of the next ${keep + 1} hours. ${table}`;
    expect([their.hours?.chart, our.hours?.chart]).toEqual(
      keep === 0
        ? [`Forecast and range for the next 1 hours. ${table}`, `Forecast and range for the next hour. ${table}`]
        : [amongSaid, amongSaid],
    );
  }
});

test("the one title that differs from today's page is on the list of what is reworded, with its yes", () => {
  const listed = changes.reworded.find((entry) => entry.new === approved.nextHour);
  expect(listed).toEqual({
    today: "The next 1 hours",
    new: "The next hour",
    where: "the title over the chart, when one forecast is on file and no hour ahead is without one",
    yes: "2026-12-31",
  });
});

test("and so are the chart's own words for a screen reader, where they differ from today's page", () => {
  const listed = changes.reworded.find((entry) => entry.new === approved.chartNextHour);
  expect(listed).toEqual({
    today: "Forecast and range for the next 1 hours.",
    new: "Forecast and range for the next hour.",
    where:
      "what the chart says of itself to a screen reader, when one forecast is on file and no hour ahead is without one",
    yes: "2026-12-31",
  });
});

test("an hour made by a smaller model says so, under the number and in the table", async () => {
  const tiers = ["full", "day", "short"] as const;
  const mixed = {
    ...pashan,
    forecast: {
      ...pashan.forecast,
      forecasts: pashan.forecast.forecasts.map((row, at) => ({ ...row, tier: tiers[at % 3] as string })),
    },
  };
  const page = await todays(mixed);
  page.key("Home");
  for (let picked = 0; picked < 3; picked += 1) {
    expect(ours(mixed, PASHAN_STATION, picked)).toEqual(theirs(page));
    page.key("ArrowRight");
  }
});

test("the status line and the facts in every state of the job: running, stopped, and when it did not say", async () => {
  for (const state of ["ok", "upstream_lag", "broken"]) {
    const answers = { ...pashan, status: { ...pashan.status, status: state } };
    const page = await todays(answers);
    expect(ours(answers)).toEqual(theirs(page));
  }
  const older = { ...pashan.status, data: { ...pashan.status.data, sensor_id: undefined } }; // an older service
  for (const station of [PASHAN_STATION, NIGDI_STATION]) {
    const answers = { ...(station === PASHAN_STATION ? pashan : nigdi), status: { ...pashan.status } };
    const page = await todays(answers, station);
    expect(ours(answers, station)).toEqual(theirs(page));
  }
  const page = await todays({ ...pashan, status: older });
  expect(ours({ ...pashan, status: older })).toEqual(theirs(page));
});

test("when /status or /stats did not arrive, the page goes on without it and says which one is missing", async () => {
  for (const missing of [{ status: null }, { stats: null }, { status: null, stats: null }]) {
    const answers: Answers = { ...pashan, ...missing };
    const page = await todays(answers);
    expect(ours(answers)).toEqual(theirs(page));
  }
  const page = await todays({ ...nigdi, stats: null }, NIGDI_STATION);
  expect(ours({ ...nigdi, stats: null }, NIGDI_STATION)).toEqual(theirs(page));
});

test("the saved copy inside today's page: its banner, 'These answers are from', and the other button", async () => {
  const page = await oldPage({}, "/?saved");
  open.push(page);
  const copy = page.savedCopy();
  const answers = { status: copy.health, stats: copy.stats, forecast: copy.forecast, saved: copy.saved_at } as Answers;
  const their = theirs(page);
  const our = ours(answers);
  expect(our).toEqual(exceptTheRuleOf24(their, our));
  expect(their.saved).toMatch(/^This is a saved copy from \w+ \d+ \w+, \d\d:\d\d\. It is not live\.$/);
  // In that copy, of 28 November, the “day” model had 18 checked hours. Today's page shows its numbers.
  // The new page shows none for it: that is the rule of 24 hours, and the only difference.
  const tiers = typeof their.record === "string" ? [] : their.record.tiers;
  expect(tiers[0]).toBe("the “day” model188.78.494 in 100");
  expect(typeof our.record === "string" ? [] : our.record.tiers).toEqual([null, tiers[1]]);
});

test("no answer at all: the two lines, for Pashan and for another station", async () => {
  const page = await oldPage({ "/status": null, "/stats": null, "/forecast": null });
  open.push(page);
  expect([page.text("wait-1"), page.text("wait-2")]).toEqual([fixed.noAnswer, fixed.noAnswerWhy]);
  expect([page.text("retry"), page.text("show-saved"), page.shown("show-saved")]).toEqual([
    fixed.tryAgain,
    fixed.showSaved,
    true,
  ]);
  await page.choose(1);
  expect([page.text("wait-1"), page.text("wait-2")]).toEqual([fixed.noAnswer, fixed.noAnswerWhyOther]);
  expect(page.shown("show-saved")).toBe(false);
});

test("no answer when asked again: the page keeps what it shows and says so", async () => {
  const page = await todays(pashan);
  page.says({ "/status": null, "/stats": null, "/forecast": null });
  await page.click("again");
  expect(page.text("asked")).toBe(fixed.noAnswerThisTime);
  expect(theirs(page).hour).toEqual(ours(pashan).hour);
});
