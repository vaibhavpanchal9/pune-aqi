// The sentences built from numbers, held to the old page's words on the real answers of 24 December 2026.
import { expect, test } from "vitest";
import type { ForecastRow, Status } from "../api/types";
import { NIGDI, nigdi, PASHAN, pashan } from "../test-answers";
import {
  hoursLabel,
  inHundred,
  lastForecastSentence,
  levelSentence,
  liveLabel,
  pulseOf,
  rangeSentence,
  recordIntro,
  recordOf,
  testLabel,
  titleOf,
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
