// MADE-UP answers, for the states of the page that the real saved answers do not have. Each is built from a
// real saved answer and says in its name what is invented. Only the tests and `npm run dev` use this file:
// it is never part of the built page.
import type { Answers, Forecast, Score, Stats } from "./api/types";

/** The same record with a live record of the main model over this many checked hours. Its numbers are invented:
    12.34 for the miss, 15.67 for "same as now", 80 in 100 inside the range. `other` invents other ones, for a
    model that is behind "same as now" or equal to it, and for a range above or below its aim. */
export function madeUpChecked(
  stats: Stats,
  hours: number,
  other: Partial<Pick<Score, "mae" | "persistence_mae" | "coverage_80">> = {},
): Stats {
  const score = {
    scored_hours: hours,
    mae: 12.34,
    bias: -3.21,
    coverage_80: 0.8,
    mean_width: 40.1,
    persistence_mae: 15.67,
    first_scored: "2026-12-24T21:30:00Z",
    last_scored: "2026-12-26T03:30:00Z",
    ...other,
  };
  return {
    ...stats,
    live: { ...stats.live, ...score },
    live_by_tier: [{ tier: "full", ...score }, ...stats.live_by_tier.filter((tier) => tier.tier !== "full")],
    lead_time: { ...stats.lead_time, forecasts_issued: hours + 20 },
  };
}

/** The same forecast with the hours at these places taken out. */
export const madeUpHoles = (forecast: Forecast, places: number[]): Forecast => ({
  ...forecast,
  forecasts: forecast.forecasts.filter((_, at) => !places.includes(at)),
});

/** The first hours of the forecast, one for each of these invented forecasts, each with a range around it.
    For the states the saved answers do not have: forecasts that all show the same number, or one forecast alone. */
export const madeUpPoints = (forecast: Forecast, points: number[]): Forecast => ({
  ...forecast,
  forecasts: points.flatMap((point, at) => {
    const row = forecast.forecasts[at];
    return row ? [{ ...row, point, lower: point * 0.75, upper: point * 1.4 }] : [];
  }),
});

/** One station's hours ahead handed out as another's, with the hours at `places` taken out. For a station
    that had no hour ahead when its answers were saved. */
export function madeUpHoursFor(theirs: Answers, from: Forecast, places: number[] = []): Answers {
  return {
    ...theirs,
    forecast: {
      ...madeUpHoles(from, places),
      sensor_id: theirs.forecast.sensor_id,
      station: theirs.forecast.station,
    },
  };
}
