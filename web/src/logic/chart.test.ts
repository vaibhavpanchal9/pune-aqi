// The chart's arithmetic, on the real forecast of 24 December 2026: 16 hours, 01:00 to 16:00 Indian time.
import { expect, test } from "vitest";
import type { Forecast } from "../api/types";
import { pashan } from "../test-answers";
import { chartPlan, nearest } from "./chart";
import { hoursAhead } from "./hours";

const real = pashan.forecast;
const without = (places: number[]): Forecast => ({
  ...real,
  forecasts: real.forecasts.filter((_, at) => !places.includes(at)),
});
const plan = (forecast: Forecast, width = 720) => chartPlan(hoursAhead(forecast), forecast.forecasts, width);

test("the lines are the ends of India's levels in sight, each band named by its level", () => {
  const drawn = plan(real);
  // the highest range of that night ends at 131: the scale goes on to 150, a part of "Very poor"
  expect(Math.round(Math.max(...real.forecasts.map((row) => row.upper)))).toBe(131);
  expect(drawn.lines.map((line) => line.value)).toEqual([0, 30, 60, 90, 120, 150]);
  expect(drawn.lines.map((line) => line.level)).toEqual([
    null,
    "Good",
    "Satisfactory",
    "Moderate",
    "Poor",
    "Very poor",
  ]);
});

test("the scale never stops below 120, and reaches a level's end above the highest range", () => {
  const high = { ...real, forecasts: real.forecasts.map((row) => ({ ...row, point: 280, lower: 210, upper: 396 })) };
  expect(plan(high).lines.map((line) => line.value)).toEqual([0, 30, 60, 90, 120, 250, 420]);
  expect(plan(high).lines.at(-1)?.level).toBe("Severe");
  const low = { ...real, forecasts: real.forecasts.map((row) => ({ ...row, point: 10, lower: 7, upper: 14 })) };
  expect(plan(low).lines.at(-1)?.value).toBe(120);
});

test("the night is shaded from 18:00 to 06:00 Indian time: here the first five hours", () => {
  const drawn = plan(real);
  expect(drawn.nights).toHaveLength(1);
  const [night] = drawn.nights;
  expect(night?.from).toBe(drawn.left);
  expect(night?.to).toBeCloseTo(
    (drawn.x(hoursAhead(real)[4]?.time ?? 0) + drawn.x(hoursAhead(real)[5]?.time ?? 0)) / 2,
    5,
  );
  expect(night?.named).toBe(true);
});

test("every third hour is written along the bottom, every sixth on a narrow screen, and the day once", () => {
  expect(plan(real).ticks.map((tick) => tick.clock)).toEqual(["03:00", "06:00", "09:00", "12:00", "15:00"]);
  expect(plan(real).ticks.map((tick) => tick.day)).toEqual(["Thu 24 Dec", null, null, null, null]);
  expect(plan(real, 340).ticks.map((tick) => tick.clock)).toEqual(["06:00", "12:00"]);
});

test("the line and the range are drawn in pieces: nothing crosses an hour without a forecast", () => {
  expect(plan(real).pieces).toHaveLength(1);
  const holes = plan(without([3, 7, 8, 9]));
  expect(holes.pieces).toHaveLength(3);
  expect(holes.pieces.every((piece) => piece.alone === null)).toBe(true);
  const single = plan(without([1]));
  expect(single.pieces[0]?.alone).not.toBeNull(); // one hour alone is drawn as an upright stroke over its range
  expect(single.pieces[1]?.line.split(" ")).toHaveLength(14);
});

test("an hour of a smaller model gets a hollow mark, an hour of the main model none", () => {
  expect(plan(real).hollow).toEqual([]);
  const mixed = { ...real, forecasts: real.forecasts.map((row, at) => ({ ...row, tier: at === 2 ? "day" : "full" })) };
  expect(plan(mixed).hollow).toHaveLength(1);
});

test("everything stays inside the drawing, also on a phone", () => {
  for (const width of [300, 360, 720, 1000]) {
    const drawn = plan(real, width);
    expect(Math.min(...drawn.at)).toBeGreaterThanOrEqual(drawn.left);
    expect(Math.max(...drawn.at)).toBeLessThanOrEqual(drawn.right);
    for (const row of real.forecasts) {
      expect(drawn.y(row.upper)).toBeGreaterThanOrEqual(drawn.top);
      expect(drawn.y(row.lower)).toBeLessThanOrEqual(drawn.bottom);
    }
  }
});

test("the pointer picks the forecast that stands nearest to it", () => {
  const drawn = plan(real);
  expect(nearest(drawn.at, drawn.left - 50)).toBe(0);
  expect(nearest(drawn.at, drawn.right + 50)).toBe(15);
  expect(nearest(drawn.at, (drawn.at[6] ?? 0) + 2)).toBe(6);
  expect(nearest(drawn.at, ((drawn.at[6] ?? 0) + (drawn.at[7] ?? 0)) / 2 + 1)).toBe(7);
});
