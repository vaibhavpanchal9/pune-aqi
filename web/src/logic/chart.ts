// Where things stand in the chart of the hours ahead: pure arithmetic, so it can be tested without a browser.
import type { ForecastRow } from "../api/types";
import { HOUR, piecesOf, type Slot } from "./hours";
import { category, SCALE } from "./scale";
import { clock, hourOf, shortDay } from "./time";

export interface ChartPlan {
  width: number;
  height: number;
  /** the drawing's edges: nothing of the plot is outside them */
  left: number;
  right: number;
  top: number;
  bottom: number;
  x: (time: number) => number;
  y: (value: number) => number;
  /** one line at the top of each level that is in sight: its number at the left, its level's name at the right */
  lines: { value: number; y: number; level: string | null; levelY: number }[];
  /** the night, 18:00 to 06:00, as a faint shade behind the plot */
  nights: { from: number; to: number; named: boolean }[];
  /** the hours written along the bottom, and the day under the first hour of each day */
  ticks: { x: number; clock: string; day: string | null }[];
  /** the forecast as pieces of hours that follow each other: nothing is drawn across a missing hour */
  pieces: { band: string; line: string; alone: { x: number; from: number; to: number } | null }[];
  /** an hour made by one of the smaller models gets a hollow mark */
  hollow: { x: number; y: number }[];
  /** where each forecast stands, in the order of `hours` */
  at: number[];
}

/** The plan for a chart `width` wide, of these hours ahead (`slots`, with or without a forecast). */
export function chartPlan(slots: Slot[], hours: ForecastRow[], width: number): ChartPlan {
  const narrow = width < 560;
  const height = narrow ? 270 : 330;
  const [left, right, top, bottom] = [34, width - (narrow ? 84 : 98), 34, height - 46];
  const times = hours.map((row) => new Date(row.target_time).getTime());
  const all = slots.map((slot) => slot.time);
  const first = all[0] ?? 0;
  const last = Math.max(times.at(-1) ?? first, first + HOUR);
  // the scale reaches a level's end above the highest range, and never stops below 120
  const highest = Math.max(120, Math.ceil(Math.max(...hours.map((row) => row.upper)) / 30) * 30);
  const x = (time: number) => left + ((right - left) * (time - first)) / (last - first);
  const y = (value: number) => top + (bottom - top) * (1 - value / highest);
  const place = (n: number) => n.toFixed(1);

  const values = [0, ...SCALE.map((level) => level.top).filter((end) => end < highest), highest];
  const lines = values.map((value, k) => {
    const below = values[k - 1];
    const room = below !== undefined && y(below) - y(value) >= 17;
    return {
      value,
      y: y(value),
      level: room ? category(value) : null,
      levelY: below === undefined ? y(value) : (y(value) + y(below)) / 2,
    };
  });

  const nights: ChartPlan["nights"] = [];
  let began: number | null = null;
  all.forEach((time, k) => {
    const hour = hourOf(new Date(time));
    const dark = hour >= 18 || hour < 6;
    if (dark && began === null) began = k;
    if ((!dark || k === all.length - 1) && began !== null) {
      const end = dark ? k : k - 1;
      const from = Math.max(x((all[began] ?? first) - HOUR / 2), left);
      const to = Math.min(x((all[end] ?? first) + HOUR / 2), right);
      nights.push({ from, to, named: to - from > 60 });
      began = null;
    }
  });

  const step = narrow ? 6 : 3;
  let day = "";
  const ticks: ChartPlan["ticks"] = [];
  for (const time of all) {
    const moment = new Date(time);
    if (hourOf(moment) % step !== 0) continue;
    const itsDay = shortDay(moment);
    ticks.push({ x: x(time), clock: clock(moment), day: itsDay === day ? null : itsDay });
    day = itsDay;
  }

  const point = (k: number, value: number) => `${place(x(times[k] ?? first))},${place(y(value))}`;
  const pieces = piecesOf(hours).map((piece) => {
    const rows = piece.map((k) => ({ k, row: hours[k] as ForecastRow }));
    const only = rows.length === 1 ? rows[0] : undefined;
    return {
      band: `${rows.map(({ k, row }) => point(k, row.upper)).join(" ")} ${[...rows]
        .reverse()
        .map(({ k, row }) => point(k, row.lower))
        .join(" ")}`,
      line: rows.map(({ k, row }) => point(k, row.point)).join(" "),
      alone: only ? { x: x(times[only.k] ?? first), from: y(only.row.upper), to: y(only.row.lower) } : null,
    };
  });

  return {
    width,
    height,
    left,
    right,
    top,
    bottom,
    x,
    y,
    lines,
    nights,
    ticks,
    pieces,
    hollow: hours.flatMap((row, k) => (row.tier === "full" ? [] : [{ x: x(times[k] ?? first), y: y(row.point) }])),
    at: times.map(x),
  };
}

/** Which forecast stands nearest to this place along the chart. */
export function nearest(at: number[], place: number): number {
  let best = 0;
  at.forEach((x, k) => {
    if (Math.abs(x - place) < Math.abs((at[best] ?? 0) - place)) best = k;
  });
  return best;
}
