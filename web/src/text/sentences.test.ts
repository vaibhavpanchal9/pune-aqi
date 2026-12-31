// The sentences built from numbers, held to the old page's words on the real answers of 24 December 2026.
import { expect, test } from "vitest";
import type { Forecast, ForecastRow, Status } from "../api/types";
import { hoursAhead, withoutForecast } from "../logic/hours";
import { one, whole } from "../logic/numbers";
import { glanceOf } from "../logic/record";
import { madeUpChecked, madeUpPoints, NIGDI, nigdi, PASHAN, pashan } from "../test-answers";
import approved from "./approved.json";
import {
  AIM,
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
  lowestHighestSentence,
  ownLearnedSentence,
  ownRangeSentence,
  ownTestSentence,
  pulseOf,
  RECORD_FROM,
  rangeSentence,
  recordIntro,
  recordOf,
  recordSentence,
  ruleInsideSentence,
  ruleMissSentence,
  savedSentence,
  testLabel,
  titleOf,
  wakingSentence,
  whenOf,
  writtenSentence,
} from "./sentences";

const furthest = pashan.forecast.forecasts.at(-1) as ForecastRow;

test("the title names the station", () => {
  expect(titleOf("Pashan")).toBe("Pashan, Pune: the air a day ahead");
  expect(titleOf("Transport Nagar-Nigdi")).toBe("Transport Nagar-Nigdi, Pune: the air a day ahead");
});

test("the hour furthest ahead, in the old page's words", () => {
  expect(whenOf(furthest)).toBe("Thursday 24 December, 4 in the afternoon");
  expect(levelSentence(furthest)).toBe("That is “Satisfactory” on India's scale.");
  expect(rangeSentence(furthest)).toBe(
    "The range for this hour is 36 to 68, built to hold the real reading eight times in ten.",
  );
  expect(writtenSentence(furthest)).toBe(
    "Written down on Wednesday at 19:31, 20 hours before. It is never changed afterwards.",
  );
});

test("the level is the one of the number the page shows, the rounded one", () => {
  expect(levelSentence({ ...furthest, point: 30.4 })).toBe("That is “Good” on India's scale.");
  expect(levelSentence({ ...furthest, point: 30.6 })).toBe("That is “Satisfactory” on India's scale.");
});

test("a forecast from a smaller model says so, and one hour is 'hour', not 'hours'", () => {
  const smaller = { ...furthest, tier: "day", issued_at: "2026-12-24T09:31:00Z" };
  expect(writtenSentence(smaller)).toBe(
    "Written down on Thursday at 15:01, 1 hour before. It is never changed afterwards. Made by the “day” model, a smaller one, because some older readings were missing.",
  );
  expect(writtenSentence({ ...furthest, tier: "short" })).toContain("Made by the “short” model, a smaller one,");
});

// ---------------------------------------------------------------- the lowest and the highest forecast on file
// New on 31 December 2026 (docs/decisions.md, 2026-12-31 (4)). The saved answers show, hour by hour:
// 84 84 81 85 83 79 79 78 80 88 92 93 84 70 56 48.
const all = pashan.forecast.forecasts;
/** MADE UP: the first hours of the saved forecast with these forecasts. */
const rowsWith = (points: number[]): ForecastRow[] => madeUpPoints(pashan.forecast, points).forecasts;

test("under the number, one sentence gives the lowest and the highest of the forecasts on file", () => {
  expect(lowestHighestSentence(all)).toBe("Of the 16 forecasts on file, the lowest is 48 and the highest is 93.");
  expect(lowestHighestSentence(all.slice(0, 3))).toBe(
    "Of the 3 forecasts on file, the lowest is 81 and the highest is 84.",
  );
  expect(lowestHighestSentence(all.slice(-2))).toBe(
    "Of the 2 forecasts on file, the lowest is 48 and the highest is 56.",
  );
});

test("an hour without a forecast is not counted: the sentence speaks of the forecasts on file", () => {
  // the hours at places 5 and 9 hold 79 and 88: without them the lowest and the highest are as before
  expect(lowestHighestSentence(all.filter((_, at) => ![5, 9].includes(at)))).toBe(
    "Of the 14 forecasts on file, the lowest is 48 and the highest is 93.",
  );
  // the hours at places 11 and 15 hold the highest and the lowest: without them the next ones are named
  expect(lowestHighestSentence(all.filter((_, at) => ![11, 15].includes(at)))).toBe(
    "Of the 14 forecasts on file, the lowest is 56 and the highest is 92.",
  );
});

test("when all the forecasts on file show the same number, the sentence says that they are the same", () => {
  expect(lowestHighestSentence(rowsWith([47.8, 47.8, 47.8]))).toBe("The 3 forecasts on file are the same: 48.");
  // the first two hours of the real answers hold 84.0 and 83.7, and the page shows 84 for both
  expect(lowestHighestSentence(all.slice(0, 2))).toBe("The 2 forecasts on file are the same: 84.");
});

test("the same and the different are decided on the whole numbers that the page shows", () => {
  // 47.6, 48.2 and 48.4 are three different forecasts, and the page shows 48 for each
  expect(lowestHighestSentence(rowsWith([47.6, 48.2, 48.4]))).toBe("The 3 forecasts on file are the same: 48.");
  // 48.4 and 48.6 lie closer together, and the page shows 48 and 49
  expect(lowestHighestSentence(rowsWith([48.6, 48.4]))).toBe(
    "Of the 2 forecasts on file, the lowest is 48 and the highest is 49.",
  );
  // a forecast of less than a half is shown as 0
  expect(lowestHighestSentence(rowsWith([0.4, 1.2]))).toBe(
    "Of the 2 forecasts on file, the lowest is 0 and the highest is 1.",
  );
});

test("with one forecast on file, or none, there is nothing to compare, and no sentence", () => {
  expect(lowestHighestSentence(rowsWith([47.8]))).toBeNull();
  expect(lowestHighestSentence([])).toBeNull();
  expect(lowestHighestSentence(nigdi.forecast.forecasts)).toBeNull(); // Nigdi as it was: no hour ahead
});

test("the status line when the readings are late, as they were that night", () => {
  expect(pulseOf(pashan.status, PASHAN)).toEqual({
    kind: "late",
    words: "Running, but the station's readings are late. Newest reading: Wednesday 16:00.",
  });
});

test("the status line when all is well, when the job has stopped, and when it cannot say", () => {
  const ok: Status = { ...pashan.status, status: "ok" };
  expect(pulseOf(ok, PASHAN)).toEqual({ kind: "ok", words: "Running. Last run at 00:31. Newest reading: 16:00." });
  const broken: Status = { ...pashan.status, status: "broken" };
  expect(pulseOf(broken, PASHAN)).toEqual({
    kind: "stopped",
    words: "The collecting job has stopped. Its last run was on Thursday at 00:31.",
  });
  expect(pulseOf(null, PASHAN)).toBeNull();
  expect(pulseOf({ ...ok, data: { ...ok.data, newest_reading: null } }, PASHAN)).toBeNull();
});

test("an answer about another station's readings can only say that the job runs", () => {
  expect(pulseOf(pashan.status, NIGDI)).toEqual({ kind: "ok", words: "Running. Last run at 00:31." });
});

test("with no hour ahead, the page says when the last forecast was for, if the answer is about this station", () => {
  expect(lastForecastSentence(nigdi.status, NIGDI)).toBe(
    "The last forecast on file was for Wednesday 23 December, 13:00. It was written on Tuesday at 15:31.",
  );
  expect(lastForecastSentence(pashan.status, NIGDI)).toBeNull();
  expect(lastForecastSentence(null, NIGDI)).toBeNull();
});

test("the record's first sentence, for a station with a record and for one with nothing checked yet", () => {
  expect(recordIntro(pashan.stats)).toBe(
    "Since 13 November, 606 forecasts of the main model have been checked against the reading that arrived a day later. None was changed after it was written.",
  );
  expect(recordIntro(nigdi.stats)).toBe(
    "No forecast for this station has been checked yet. A forecast is checked when the reading for its hour arrives. 6 have been written so far, and none is changed after it was written.",
  );
  expect(recordIntro({ ...nigdi.stats, lead_time: { ...nigdi.stats.lead_time, forecasts_issued: 1 } })).toContain(
    "1 has been written so far",
  );
});

test("the record is the main model's, live and in the test, with the old page's labels", () => {
  const { live, test: inTest, checked, since } = recordOf(pashan.stats);
  expect([checked, since, live.mae, live.persistence_mae]).toEqual([606, "13 November", 14.75, 15.72]);
  expect([liveLabel(since), hoursLabel(checked), inHundred(live.coverage_80 ?? 0)]).toEqual([
    "Live, since 13 November",
    "606 hours",
    "75 in 100",
  ]);
  expect(testLabel(inTest?.n_served ?? 0)).toBe("over all 5,532 scored hours");
  expect(recordOf(nigdi.stats).checked).toBe(0);
  expect(testLabel(recordOf(nigdi.stats).test?.n_served ?? 0)).toBe("over all 2,863 scored hours");
});

test("under 24 checked hours the record says only how many are checked, and from 24 on it is the old page's sentence", () => {
  const said = (hours: number) => recordIntro(madeUpChecked(nigdi.stats, hours));
  expect(said(1)).toBe("1 forecast has been checked so far. The record is shown when 24 are checked.");
  expect(said(5)).toBe("5 forecasts have been checked so far. The record is shown when 24 are checked.");
  expect(said(23)).toBe("23 forecasts have been checked so far. The record is shown when 24 are checked.");
  expect(said(24)).toBe(
    "Since 25 December, 24 forecasts have been checked against the reading that arrived a day later. None was changed after it was written.",
  );
  expect([1, 23, 24, 606].map((hours) => recordOf(madeUpChecked(nigdi.stats, hours)).shown)).toEqual([
    false,
    false,
    true,
    true,
  ]);
});

test("for a station with smaller models the few checked forecasts are named as the main model's", () => {
  expect(recordIntro(madeUpChecked(pashan.stats, 5))).toBe(
    "5 forecasts of the main model have been checked so far. The record is shown when 24 are checked.",
  );
  expect(recordIntro(madeUpChecked(pashan.stats, 1))).toBe(
    "1 forecast of the main model has been checked so far. The record is shown when 24 are checked.",
  );
});

test("the number in the new sentence is the rule's own number, and no number of the record is in the sentence", () => {
  expect(RECORD_FROM).toBe(24);
  expect(approved.recordFrom).toBe(`The record is shown when ${RECORD_FROM} are checked.`);
  const said = recordIntro(madeUpChecked(nigdi.stats, 5));
  for (const number of ["12.3", "15.7", "80", "3.2", "40.1", "December"]) expect(said).not.toContain(number);
});

test("one checked hour is 'hour', not 'hours'", () => {
  expect([hoursLabel(1), hoursLabel(2), hoursLabel(606), hoursLabel(1200)]).toEqual([
    "1 hour",
    "2 hours",
    "606 hours",
    "1,200 hours",
  ]);
});

// ---------------------------------------------------------------- what the record's numbers say
// New on 31 December 2026 (docs/decisions.md, 2026-12-31 (4)). Pashan's live record in the saved answers:
// 606 checked hours, 14.75 against 15.72 for "same as now", 0.751 of the readings inside the range.
/** MADE UP: Pashan's 606 checked hours with other numbers. Only what is named is invented. */
const live = (other: { mae?: number; persistence_mae?: number; coverage_80?: number }) =>
  madeUpChecked(pashan.stats, 606, { mae: 14.75, persistence_mae: 15.72, coverage_80: 0.751, ...other });
const NIGDIS_TEST =
  "In the test, over all 2,863 scored hours, the forecasts missed by 11.3 on average, less than “same as now” with 13.1, and 76 readings in 100 fell inside the range, fewer than the aim of 80.";

test("over the bars one sentence says what the record's numbers say: ahead of “same as now”, the range below its aim", () => {
  expect(recordSentence(pashan.stats)).toBe(
    "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same as now” with 15.7, and 75 readings in 100 fell inside the range, fewer than the aim of 80.",
  );
  expect(recordSentence(live({}))).toBe(recordSentence(pashan.stats)); // the made-up record with nothing invented
});

test("MADE UP, a model that is behind “same as now”: the sentence says 'more than', in the same plain words", () => {
  expect(recordSentence(live({ mae: 16.2 }))).toBe(
    "Over 606 checked hours the forecasts missed by 16.2 on average, more than “same as now” with 15.7, and 75 readings in 100 fell inside the range, fewer than the aim of 80.",
  );
});

test("MADE UP, the two equal: 'as much as “same as now”', and the number is said once", () => {
  expect(recordSentence(live({ mae: 15.72 }))).toBe(
    "Over 606 checked hours the forecasts missed by 15.7 on average, as much as “same as now”, and 75 readings in 100 fell inside the range, fewer than the aim of 80.",
  );
});

test("MADE UP, the range above its aim, and at its aim", () => {
  expect(recordSentence(live({ coverage_80: 0.812 }))).toBe(
    "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same as now” with 15.7, and 81 readings in 100 fell inside the range, more than the aim of 80.",
  );
  expect(recordSentence(live({ coverage_80: 0.8 }))).toBe(
    "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same as now” with 15.7, and 80 readings in 100 fell inside the range, which is the aim.",
  );
});

test("MADE UP, every pair of the three comparisons with “same as now” and the three with the aim: nine sentences", () => {
  const against = [
    [14.75, "missed by 14.8 on average, less than “same as now” with 15.7, and"],
    [16.2, "missed by 16.2 on average, more than “same as now” with 15.7, and"],
    [15.72, "missed by 15.7 on average, as much as “same as now”, and"],
  ] as const;
  const aim = [
    [0.751, "75 readings in 100 fell inside the range, fewer than the aim of 80."],
    [0.812, "81 readings in 100 fell inside the range, more than the aim of 80."],
    [0.8, "80 readings in 100 fell inside the range, which is the aim."],
  ] as const;
  const said = new Set<string>();
  for (const [mae, first] of against) {
    for (const [coverage_80, second] of aim) {
      const sentence = recordSentence(live({ mae, coverage_80 }));
      expect(sentence).toBe(`Over 606 checked hours the forecasts ${first} ${second}`);
      said.add(sentence ?? "");
    }
  }
  expect(said.size).toBe(9);
});

test("with nothing checked yet the sentence gives the test's numbers, and says that they are the test's", () => {
  expect(recordSentence(nigdi.stats)).toBe(NIGDIS_TEST);
});

test("MADE UP, under 24 checked hours: the test's numbers again, and from 24 on the live record's", () => {
  expect([1, 5, 23].map((hours) => recordSentence(madeUpChecked(nigdi.stats, hours)))).toEqual([
    NIGDIS_TEST,
    NIGDIS_TEST,
    NIGDIS_TEST,
  ]);
  expect(recordSentence(madeUpChecked(nigdi.stats, 24))).toBe(
    "Over 24 checked hours the forecasts missed by 12.3 on average, less than “same as now” with 15.7, and 80 readings in 100 fell inside the range, which is the aim.",
  );
  // Pashan's test held 81 readings in 100: the test's form with the range above its aim
  expect(recordSentence(madeUpChecked(pashan.stats, 5))).toBe(
    "In the test, over all 5,532 scored hours, the forecasts missed by 8.6 on average, less than “same as now” with 9.3, and 81 readings in 100 fell inside the range, more than the aim of 80.",
  );
});

test("MADE UP: under 24 checked hours no number of the live record is in the sentence", () => {
  // a live record over five hours of 21.9 against 33.3, with 93 readings in 100 inside the range
  const few = madeUpChecked(nigdi.stats, 5, { mae: 21.94, persistence_mae: 33.3, coverage_80: 0.93 });
  const said = recordSentence(few);
  expect(said).toBe(NIGDIS_TEST);
  for (const number of ["21.9", "33.3", "93", " 5 "]) expect(said).not.toContain(number);
});

test("the words are decided on the numbers as the page shows them: one decimal for the miss, whole readings in 100", () => {
  // 15.74 and 15.66 are not equal, and the page shows 15.7 for both
  expect(recordSentence(live({ mae: 15.74, persistence_mae: 15.66 }))).toContain(
    "missed by 15.7 on average, as much as “same as now”, and 75 readings",
  );
  // 15.64 and 15.66 lie closer together, and the page shows 15.6 and 15.7
  expect(recordSentence(live({ mae: 15.64, persistence_mae: 15.66 }))).toContain(
    "missed by 15.6 on average, less than “same as now” with 15.7, and",
  );
  expect(recordSentence(live({ mae: 15.66, persistence_mae: 15.64 }))).toContain(
    "missed by 15.7 on average, more than “same as now” with 15.6, and",
  );
  // 79.6 readings in 100 are shown as 80, which is the aim; 79.4 are shown as 79, and 80.6 as 81
  expect(recordSentence(live({ coverage_80: 0.796 }))).toContain(
    "and 80 readings in 100 fell inside the range, which is the aim.",
  );
  expect(recordSentence(live({ coverage_80: 0.794 }))).toContain(
    "and 79 readings in 100 fell inside the range, fewer than the aim of 80.",
  );
  expect(recordSentence(live({ coverage_80: 0.806 }))).toContain(
    "and 81 readings in 100 fell inside the range, more than the aim of 80.",
  );
});

test("the numbers in the sentence are the ones at the bars: the same record, printed the same way", () => {
  for (const stats of [pashan.stats, nigdi.stats, madeUpChecked(nigdi.stats, 24), madeUpChecked(pashan.stats, 5)]) {
    const glance = glanceOf(stats);
    const said = recordSentence(stats);
    if (!glance || !said) throw new Error("this record has numbers to show");
    expect(said).toContain(`missed by ${one(glance.miss)} on average`);
    expect(said).toContain(`“same as now” with ${one(glance.same)}`);
    expect(said).toContain(`and ${inHundred(glance.inside).replace(" in 100", "")} readings in 100`);
    expect(inHundred(glance.inside)).toBe(`${whole(100 * glance.inside)} in 100`);
  }
});

test("the aim in the sentence is the page's one aim, and the pieces that name it are the approved ones", () => {
  expect(approved.fewerThanAim).toBe(`readings in 100 fell inside the range, fewer than the aim of ${AIM}.`);
  expect(approved.moreThanAim).toBe(`readings in 100 fell inside the range, more than the aim of ${AIM}.`);
  expect(approved.atTheAim).toBe("readings in 100 fell inside the range, which is the aim.");
});

test("a record that has no numbers to show gets no sentence", () => {
  expect(recordSentence({ ...nigdi.stats, tiers: [] })).toBeNull();
  const half = nigdi.stats.tiers.map((tier) => ({
    ...tier,
    walk_forward: tier.walk_forward ? { ...tier.walk_forward, coverage_served: undefined } : null,
  }));
  expect(recordSentence({ ...nigdi.stats, tiers: half })).toBeNull();
});

// ---------------------------------------------------------------- the sentences of the rest of the page
const first = pashan.forecast.forecasts[0] as ForecastRow;
const missingAt = (places: number[]): number[] => {
  const holes: Forecast = {
    ...pashan.forecast,
    forecasts: pashan.forecast.forecasts.filter((_, at) => !places.includes(at)),
  };
  return withoutForecast(hoursAhead(holes));
};

test("while the service wakes, the page counts the seconds; a saved copy says when it was taken", () => {
  expect(wakingSentence(7)).toBe(
    "It sleeps when nobody has asked for a while, and takes about 20 seconds to start. 7 s so far.",
  );
  expect(savedSentence("2026-12-18T06:55:00Z")).toBe(
    "This is a saved copy from Friday 18 December, 12:25. It is not live.",
  );
});

test("the title over the hours says how many of them have a forecast", () => {
  expect([hoursTitle(16, 16), hoursTitle(14, 16), hoursTitle(1, 16)]).toEqual([
    "The next 16 hours",
    "14 of the next 16 hours have a forecast",
    "1 of the next 16 hours has a forecast",
  ]);
});

test("one forecast on file and no hour ahead without one: the title is “The next hour”, not “The next 1 hours”", () => {
  expect(hoursTitle(1, 1)).toBe("The next hour");
  expect(approved.nextHour).toBe("The next hour");
  // two hours and more keep their number, and so does one forecast among hours that have none
  expect([hoursTitle(2, 2), hoursTitle(1, 2), hoursTitle(1, 3), hoursTitle(2, 3)]).toEqual([
    "The next 2 hours",
    "1 of the next 2 hours has a forecast",
    "1 of the next 3 hours has a forecast",
    "2 of the next 3 hours have a forecast",
  ]);
});

test("one hour without a forecast is named, and why it has none", () => {
  expect(gapsSentence(missingAt([5]), false)).toBe(
    "No forecast for 1 of these hours: Thursday 06:00. The chart leaves it empty. For that hour the readings the forecast starts from were missing.",
  );
  expect(gapsSentence(missingAt([5]), true)).toBe(
    "No forecast for 1 of these hours: Thursday 06:00. The chart leaves it empty. For that hour, one of the readings this station's model needs was missing. “This station's forecast”, further down, says which ones.",
  );
  expect(gapsSentence([], false)).toBeNull();
});

test("several hours without a forecast are named as runs, with 'and' before the last", () => {
  expect(gapsSentence(missingAt([3, 7, 8, 9]), false)).toBe(
    "No forecast for 4 of these hours: Thursday 04:00 and Thursday 08:00 to Thursday 10:00. The chart leaves them empty. For them the readings the forecast starts from were missing.",
  );
  expect(gapsSentence(missingAt([3, 7, 8, 9]), true)).toBe(
    "No forecast for 4 of these hours: Thursday 04:00 and Thursday 08:00 to Thursday 10:00. The chart leaves them empty. For each of them, one of the readings this station's model needs was missing. “This station's forecast”, further down, says which ones.",
  );
  expect(gapsSentence(missingAt([1, 2, 4, 9, 10, 11, 14]), false)).toBe(
    "No forecast for 7 of these hours: Thursday 02:00 to Thursday 03:00, Thursday 05:00, Thursday 10:00 to Thursday 12:00 and Thursday 15:00. The chart leaves them empty. For them the readings the forecast starts from were missing.",
  );
});

test("what the chart says to a screen reader, of itself and of the picked hour; and how the table names an hour", () => {
  expect([chartSentence(16, 16), chartSentence(12, 16)]).toEqual([
    "Forecast and range for the next 16 hours. The table under the chart has every value.",
    "Forecast and range for 12 of the next 16 hours. The table under the chart has every value.",
  ]);
  expect(chartValue(first)).toBe("Thursday 01:00: around 84, between 63 and 119");
  expect([hourLabel(first.target_time), hourLabel(first.issued_at)]).toEqual([
    "Thu 24 Dec, 01:00",
    "Wed 23 Dec, 04:31",
  ]);
});

test("with one forecast on file the chart says “Forecast and range for the next hour.” to a screen reader", () => {
  expect(chartSentence(1, 1)).toBe("Forecast and range for the next hour. The table under the chart has every value.");
  expect(approved.chartNextHour).toBe("Forecast and range for the next hour.");
  // two forecasts keep their number, and one forecast among hours that have none reads as it did
  expect([chartSentence(2, 2), chartSentence(1, 2), chartSentence(1, 16)]).toEqual([
    "Forecast and range for the next 2 hours. The table under the chart has every value.",
    "Forecast and range for 1 of the next 2 hours. The table under the chart has every value.",
    "Forecast and range for 1 of the next 16 hours. The table under the chart has every value.",
  ]);
  // the title over the chart and the chart's own words change together: the same count decides both
  for (const [withForecast, inAll] of [
    [1, 1],
    [2, 2],
    [1, 3],
    [16, 16],
  ] as const) {
    const one = withForecast === 1 && inAll === 1;
    expect(hoursTitle(withForecast, inAll) === "The next hour").toBe(one);
    expect(chartSentence(withForecast, inAll).startsWith("Forecast and range for the next hour.")).toBe(one);
    expect(`${hoursTitle(withForecast, inAll)} ${chartSentence(withForecast, inAll)}`).not.toContain(" 1 hours");
  }
});

test("the numbers that rule S judged, named by their kind, for the station that came in by it", () => {
  const nigdis = recordOf(nigdi.stats).test;
  expect(ruleMissSentence(nigdis)).toBe(
    "The rule that let this station in judged the mean of the six test windows: 15.1 against 17.4 for “same as now”.",
  );
  expect(ruleInsideSentence(nigdis)).toBe(
    "As the mean of the six windows the range held 76 in 100. In its worst window: 71 in 100.",
  );
  const pashans = recordOf(pashan.stats).test;
  expect([ruleMissSentence(pashans), ruleInsideSentence(pashans), ruleMissSentence(null)]).toEqual([null, null, null]);
});

test("how many of the last seven days' hours had a forecast", () => {
  expect([availabilitySentence(pashan.stats), availabilitySentence(nigdi.stats)]).toEqual([
    "In the last seven days a forecast was on file for 168 of 168 hours.",
    "In the last seven days a forecast was on file for 6 of 168 hours.",
  ]);
});

test("the sentences of 'This station's forecast', for a station whose model has one size", () => {
  expect(ownLearnedSentence("Transport Nagar-Nigdi", nigdi.stats)).toBe(
    "Transport Nagar-Nigdi has the same recipe as Pashan, fitted to its own readings: 5,462 hours from 1 March 2025 to 11 November 2026.",
  );
  expect(ownLearnedSentence("Transport Nagar-Nigdi", null)).toBe(
    "Transport Nagar-Nigdi has the same recipe as Pashan, fitted to its own readings.",
  );
  expect(ownTestSentence(recordOf(nigdi.stats).test)).toBe(
    "In the test, over all 2,863 scored hours, its average miss was 11.3 against 13.1 for “same as now”, and its range held 76 readings in 100. The rule judged the mean of the six test windows: 15.1 against 17.4, with a range that held 76 in 100 on average and 71 in 100 in its worst window. The two kinds of number differ because the six windows do not hold the same number of hours.",
  );
  expect(ownTestSentence(recordOf(pashan.stats).test)).toBeNull();
  expect(ownRangeSentence(furthest)).toBe("For this hour's forecast of 48 it runs from 36 to 68.");
});

test("the facts under 'How it runs': only those the answers can say", () => {
  expect(factsOf(pashan, PASHAN)).toEqual([
    "The station's official name is Panchawati_Pashan, Pune - IITM.",
    "The job ran 28 times in the last 24 hours.",
    "The newest reading is 8.9 hours old: the station publishes late.",
    "The model learned from 10,225 hours of readings, 25 February 2025 to 11 November 2026.",
  ]);
  // an answer of /status about another station says nothing about this station's newest reading
  expect(factsOf({ ...nigdi, status: pashan.status }, NIGDI)).toEqual([
    "The station's official name is Transport Nagar-Nigdi, Pune - IITM.",
    "The job ran 28 times in the last 24 hours.",
    "The model learned from 5,462 hours of readings, 1 March 2025 to 11 November 2026.",
  ]);
  expect(factsOf({ ...pashan, status: null, stats: null }, PASHAN)).toEqual([
    "The station's official name is Panchawati_Pashan, Pune - IITM.",
  ]);
});

test("a job that ran once ran '1 time', not '1 times'", () => {
  const once = { ...pashan.status, pipeline: { ...pashan.status.pipeline, runs_last_24h: 1 } };
  expect(factsOf({ ...pashan, status: once }, PASHAN)[1]).toBe("The job ran 1 time in the last 24 hours.");
});

test("when the answers are from, how fast they came, and which of them did not come", () => {
  expect(askedSentence({ ...pashan, tookMs: 812.4, serverMs: 3.6 })).toBe(
    "Asked on Thursday 24 December at 00:54. The answers came back in 812 ms; the service itself worked for 3.6 ms.",
  );
  expect(askedSentence({ ...pashan, tookMs: 812.4, serverMs: null })).toBe(
    "Asked on Thursday 24 December at 00:54. The answers came back in 812 ms.",
  );
  expect(askedSentence({ ...pashan, status: null, stats: null, tookMs: 40, serverMs: 1.2 })).toBe(
    "Asked on Thursday 24 December at 00:54. The answers came back in 40 ms; the service itself worked for 1.2 ms. No answer came from /status and /stats. A content blocker in the browser can stop a request like that.",
  );
  expect(askedSentence({ ...pashan, stats: null })).toBe(
    "Asked on Thursday 24 December at 00:54. No answer came from /stats. A content blocker in the browser can stop a request like that.",
  );
  expect(askedSentence({ ...pashan, saved: pashan.forecast.generated_at })).toBe(
    "These answers are from Thursday 24 December at 00:54.",
  );
});
