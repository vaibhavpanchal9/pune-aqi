import { expect, test } from "vitest";
import { clock, dayMonth, hourOf, isNight, shortDay, spokenHour, utcDay, weekday } from "./time";

// The service speaks UTC, and the station's hours are on the half hour there: 10:30 UTC is 16:00 in India.
const at = (utc: string) => new Date(utc);

test("a time is shown in Indian time, whatever clock the reader's device has", () => {
  const d = at("2026-12-24T10:30:00Z");
  expect([weekday(d), dayMonth(d), clock(d), shortDay(d), hourOf(d)]).toEqual([
    "Thursday",
    "24 December",
    "16:00",
    "Thu 24 Dec",
    16,
  ]);
});

test("an evening in UTC is already the next day in India", () => {
  const d = at("2026-12-23T19:30:00Z");
  expect([weekday(d), dayMonth(d), clock(d)]).toEqual(["Thursday", "24 December", "01:00"]);
});

test.each([
  ["2026-12-23T18:30:00Z", "midnight"],
  ["2026-12-23T19:30:00Z", "1 at night"],
  ["2026-12-23T22:30:00Z", "4 at night"],
  ["2026-12-23T23:30:00Z", "5 in the morning"],
  ["2026-12-24T05:30:00Z", "11 in the morning"],
  ["2026-12-24T06:30:00Z", "noon"],
  ["2026-12-24T07:30:00Z", "1 in the afternoon"],
  ["2026-12-24T10:30:00Z", "4 in the afternoon"],
  ["2026-12-24T11:30:00Z", "5 in the evening"],
  ["2026-12-24T14:30:00Z", "8 in the evening"],
  ["2026-12-24T15:30:00Z", "9 at night"],
  ["2026-12-24T17:30:00Z", "11 at night"],
])("the hour %s is spoken as %s", (utc, spoken) => {
  expect(spokenHour(at(utc))).toBe(spoken);
});

test.each([
  ["2026-12-23T18:30:00Z", "midnight", true],
  ["2026-12-23T23:30:00Z", "05:00", true],
  ["2026-12-24T00:30:00Z", "06:00", false],
  ["2026-12-24T06:30:00Z", "noon", false],
  ["2026-12-24T11:30:00Z", "17:00", false],
  ["2026-12-24T12:30:00Z", "18:00", true],
  ["2026-12-24T17:30:00Z", "23:00", true],
])("night is 18:00 to 06:00 in India: %s, which is %s there, is night: %s", (utc, _there, night) => {
  expect(isNight(at(utc))).toBe(night);
});

test("the model's dates are written by their UTC day, as the README writes them", () => {
  expect(utcDay("2026-11-11T23:30:00+00:00")).toBe("11 November 2026");
  expect(utcDay("2025-02-25T19:30:00+00:00")).toBe("25 February 2025");
});
