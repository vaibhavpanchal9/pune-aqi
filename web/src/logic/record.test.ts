// The record as the page reads it out of /stats, on the real answers of 24 December 2026.
import { expect, test } from "vitest";
import bars from "../explain/TwoBars.module.css?raw";
import { madeUpChecked, nigdi, pashan } from "../test-answers";
import fixed from "../text/fixed.json";
import { AIM, glanceOf, judged, RECORD_FROM, recordOf, SHORT_BELOW, tierRows } from "./record";

test("Pashan's record is the main model's: 606 hours since 13 November, of 920 forecasts written", () => {
  const { live: _live, test: inTest, ...record } = recordOf(pashan.stats);
  expect(record).toEqual({
    checked: 606,
    shown: true,
    short: false,
    since: "13 November",
    written: 920,
    severalTiers: true,
    judged: false,
  });
  expect([inTest?.n_served, inTest?.mae_served, inTest?.persistence_served]).toEqual([5532, 8.601, 9.312]);
});

test("Nigdi has nothing checked, one model size, and the numbers that rule S judged", () => {
  const { live: _live, test: inTest, ...record } = recordOf(nigdi.stats);
  expect(record).toEqual({
    checked: 0,
    shown: false,
    short: false,
    since: "",
    written: 6,
    severalTiers: false,
    judged: true,
  });
  expect([inTest?.mae_folds, inTest?.persistence_folds, judged(inTest), judged(null)]).toEqual([
    15.092,
    17.382,
    true,
    false,
  ]);
});

test("a record's numbers are shown from 24 checked hours on, and it is called short below seven days of hours", () => {
  expect([RECORD_FROM, SHORT_BELOW]).toEqual([24, 168]);
  const at = (hours: number) => {
    const { shown, short } = recordOf(madeUpChecked(nigdi.stats, hours));
    return [shown, short];
  };
  expect([0, 1, 23, 24, 167, 168, 606].map(at)).toEqual([
    [false, false],
    [false, false],
    [false, false],
    [true, true],
    [true, true],
    [true, false],
    [true, false],
  ]);
});

test("at a glance the page shows the live record from 24 checked hours on, and the test's record before that", () => {
  expect(glanceOf(pashan.stats)).toEqual({ from: "live", hours: 606, miss: 14.75, same: 15.72, inside: 0.751 });
  expect(glanceOf(nigdi.stats)).toEqual({ from: "test", hours: 2863, miss: 11.333, same: 13.098, inside: 0.757 });
  // MADE UP: a live record of 12.34 against 15.67 with 80 in 100. Under 24 checked hours none of it is shown
  const nigdisTest = glanceOf(nigdi.stats);
  expect([1, 5, 23].map((hours) => glanceOf(madeUpChecked(nigdi.stats, hours)))).toEqual([
    nigdisTest,
    nigdisTest,
    nigdisTest,
  ]);
  expect(glanceOf(madeUpChecked(nigdi.stats, 24))).toEqual({
    from: "live",
    hours: 24,
    miss: 12.34,
    same: 15.67,
    inside: 0.8,
  });
  expect(glanceOf(madeUpChecked(pashan.stats, 5))).toEqual({
    from: "test",
    hours: 5532,
    miss: 8.601,
    same: 9.312,
    inside: 0.812,
  });
});

test("a record without numbers gives nothing to show at a glance", () => {
  expect(glanceOf({ ...nigdi.stats, tiers: [] })).toBeNull(); // nothing checked, and no record of the test
  const half = nigdi.stats.tiers.map((tier) => ({
    ...tier,
    walk_forward: tier.walk_forward ? { ...tier.walk_forward, coverage_served: undefined } : null,
  }));
  expect(glanceOf({ ...nigdi.stats, tiers: half })).toBeNull(); // the test did not say how its range held
  // 24 hours are checked, and the service gave no numbers for them: the test's record stands in
  const empty = madeUpChecked(nigdi.stats, 24, { mae: null, persistence_mae: null, coverage_80: null });
  expect(glanceOf(empty)?.from).toBe("test");
});

test("the aim of the range is 80 in 100: in the page's number, in its words, at its mark, and in the service's own words", () => {
  expect(AIM).toBe(80);
  expect(fixed.aim).toBe(`The upright mark is the aim: ${AIM}.`);
  expect(bars).toMatch(new RegExp(`\\.aim \\{[^}]*left: ${AIM}%;`)); // where the upright mark stands
  expect([pashan.forecast.band, nigdi.forecast.band]).toEqual([
    `${AIM}% interval (residual_ratio)`,
    `${AIM}% interval (residual_ratio)`,
  ]);
});

test("each size of Pashan's model has its row, with its hours and its numbers", () => {
  expect(tierRows(pashan.stats)).toEqual([
    { tier: "day", checked: 131, numbers: { miss: 11.4, same: 11.51, inside: 0.87 } },
    { tier: "full", checked: 606, numbers: { miss: 14.75, same: 15.72, inside: 0.751 } },
    { tier: "short", checked: 83, numbers: { miss: 16.16, same: 19.56, inside: 0.807 } },
  ]);
  expect(tierRows(nigdi.stats)).toEqual([]);
});

test("a size of the model with fewer than 24 checked hours shows its count and no number", () => {
  const few = tierRows(madeUpChecked(pashan.stats, 5));
  expect(few[0]).toEqual({ tier: "full", checked: 5, numbers: null });
  expect(few.slice(1).every((row) => row.numbers !== null)).toBe(true);
  expect(tierRows(madeUpChecked(pashan.stats, 24))[0]?.numbers).toEqual({ miss: 12.34, same: 15.67, inside: 0.8 });
});
