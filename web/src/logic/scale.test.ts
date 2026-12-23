import { expect, test } from "vitest";
import { category, levelOf, placeOnMeter, SCALE } from "./scale";

test("India's scale has six levels, and each one ends where the old page said it ends", () => {
  expect(SCALE.map((level) => [level.top, level.name])).toEqual([
    [30, "Good"],
    [60, "Satisfactory"],
    [90, "Moderate"],
    [120, "Poor"],
    [250, "Very poor"],
    [Number.POSITIVE_INFINITY, "Severe"],
  ]);
});

test.each([
  [0, "Good"],
  [30, "Good"],
  [31, "Satisfactory"],
  [60, "Satisfactory"],
  [61, "Moderate"],
  [90, "Moderate"],
  [91, "Poor"],
  [120, "Poor"],
  [121, "Very poor"],
  [250, "Very poor"],
  [251, "Severe"],
  [900, "Severe"],
])("a value of %i is “%s”: a level's last value still belongs to it", (value, name) => {
  expect(category(value)).toBe(name);
  expect(SCALE[levelOf(value)]?.name).toBe(name);
});

test("on the meter every level has the same width, and a value sits inside its level by its share of it", () => {
  expect(placeOnMeter(0)).toBe(0);
  expect(placeOnMeter(30)).toBeCloseTo(1 / 6);
  expect(placeOnMeter(45)).toBeCloseTo(1.5 / 6);
  expect(placeOnMeter(120)).toBeCloseTo(4 / 6);
  expect(placeOnMeter(185)).toBeCloseTo(4.5 / 6);
  expect(placeOnMeter(250)).toBeCloseTo(5 / 6);
});

test("the last level has no end, so the meter stops at 500 and nothing is drawn outside it", () => {
  expect(placeOnMeter(375)).toBeCloseTo(5.5 / 6);
  expect(placeOnMeter(500)).toBe(1);
  expect(placeOnMeter(985)).toBe(1);
  expect(placeOnMeter(-3)).toBe(0);
});
