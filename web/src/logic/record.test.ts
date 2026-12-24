// The record as the page reads it out of /stats, on the real answers of 24 December 2026.
import { expect, test } from "vitest";
import { madeUpChecked, nigdi, pashan } from "../test-answers";
import { judged, RECORD_FROM, recordOf, SHORT_BELOW, tierRows } from "./record";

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
