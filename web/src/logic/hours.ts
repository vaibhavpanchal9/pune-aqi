// The hours ahead: every hour from the first one after the moment of asking to the last one with a forecast,
// each with its forecast or without. The page names the hours without a forecast, grouped into runs.
import type { Forecast, ForecastRow } from "../api/types";

export const HOUR = 3600000; // one hour, in milliseconds

export interface Slot {
  /** the hour, in milliseconds since 1970 */
  time: number;
  forecast: ForecastRow | null;
}

/** When no hour is missing, this is the list of forecasts, hour for hour. With no forecast at all it is empty. */
export function hoursAhead(forecast: Forecast): Slot[] {
  const hours = forecast.forecasts;
  if (hours.length === 0) return [];
  const asked = new Date(forecast.generated_at).getTime();
  const byTime = new Map(hours.map((row) => [new Date(row.target_time).getTime(), row]));
  const last = Math.max(...byTime.keys());
  let start = Math.min(...byTime.keys());
  while (start - HOUR > asked) start -= HOUR;
  const slots: Slot[] = [];
  for (let time = start; time <= last; time += HOUR) slots.push({ time, forecast: byTime.get(time) ?? null });
  return slots;
}

/** The hours that have no forecast. */
export const withoutForecast = (slots: Slot[]): number[] =>
  slots.filter((slot) => !slot.forecast).map((slot) => slot.time);

/** Hours that follow each other become one run, given as [first, last]. */
export function runsOf(times: number[]): [number, number][] {
  const runs: [number, number][] = [];
  for (const time of times) {
    const run = runs.at(-1);
    if (run && time - run[1] === HOUR) run[1] = time;
    else runs.push([time, time]);
  }
  return runs;
}

/** The forecasts as pieces of hours that follow each other, each a list of places in `hours`.
    A chart draws its line and its range piece by piece, and nothing across a missing hour. */
export function piecesOf(hours: ForecastRow[]): number[][] {
  const times = hours.map((row) => new Date(row.target_time).getTime());
  const pieces: number[][] = [];
  times.forEach((time, at) => {
    const before = times[at - 1];
    if (before === undefined || time - before > 1.5 * HOUR) pieces.push([]);
    pieces.at(-1)?.push(at);
  });
  return pieces;
}
