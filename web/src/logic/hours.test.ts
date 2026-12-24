// The hours ahead, on the real forecast of 24 December 2026: 16 hours, asked at 00:54 Indian time.
import { expect, test } from "vitest";
import type { Forecast } from "../api/types";
import { pashan } from "../test-answers";
import { HOUR, hoursAhead, piecesOf, runsOf, withoutForecast } from "./hours";

const real = pashan.forecast;
const without = (places: number[]): Forecast => ({
  ...real,
  forecasts: real.forecasts.filter((_, at) => !places.includes(at)),
});
const drawn = (forecast: Forecast) =>
  hoursAhead(forecast)
    .map((slot) => (slot.forecast ? "x" : "-"))
    .join("");

test("with no hour missing, the hours ahead are the forecasts, hour for hour", () => {
  const slots = hoursAhead(real);
  expect(slots).toHaveLength(16);
  expect(slots.map((slot) => slot.forecast)).toEqual(real.forecasts);
  expect(new Date(slots[0]?.time ?? 0).toISOString()).toBe("2026-12-23T19:30:00.000Z");
  expect(withoutForecast(slots)).toEqual([]);
});

test("the hours start at the first one after the moment of asking, also when that one has no forecast", () => {
  expect(drawn(without([0, 1]))).toBe("--xxxxxxxxxxxxxx");
  expect(drawn(without([0, 1, 5]))).toBe("--xxx-xxxxxxxxxx");
  // asked a little later, the first hour is no longer ahead
  const later = { ...without([0, 1]), generated_at: "2026-12-23T19:31:00Z" };
  expect(drawn(later)).toBe("-xxxxxxxxxxxxxx");
});

test("the hours end at the last one that has a forecast: nothing is listed beyond it", () => {
  expect(drawn(without([14, 15]))).toBe("xxxxxxxxxxxxxx");
  expect(drawn(without([13, 15]))).toBe("xxxxxxxxxxxxx-x");
});

test("with no forecast at all there is no hour to list", () => {
  expect(hoursAhead({ ...real, forecasts: [] })).toEqual([]);
});

test("hours without a forecast that follow each other are one run", () => {
  const missing = withoutForecast(hoursAhead(without([3, 7, 8, 9, 12])));
  expect(missing).toHaveLength(5);
  const runs = runsOf(missing);
  expect(runs.map(([first, last]) => (last - first) / HOUR + 1)).toEqual([1, 3, 1]);
  expect(runs.map(([first]) => new Date(first).toISOString().slice(11, 16))).toEqual(["22:30", "02:30", "07:30"]);
  expect(runsOf([])).toEqual([]);
});

test("a chart draws the forecasts in pieces, and nothing across a missing hour", () => {
  expect(piecesOf(real.forecasts)).toEqual([[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]]);
  expect(piecesOf(without([3, 7, 8, 9]).forecasts)).toEqual([
    [0, 1, 2],
    [3, 4, 5],
    [6, 7, 8, 9, 10, 11],
  ]);
  expect(piecesOf(without([1]).forecasts)).toEqual([[0], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]]);
  expect(piecesOf([])).toEqual([]);
});
