// Saved answers for the tests: the real ones of 24 December 2026 (fixtures/README.md), and a stand-in for
// the service that gives them out. No test asks the real service.
import nigdiForecast from "../fixtures/2026-12-24/nigdi-forecast.json";
import nigdiStats from "../fixtures/2026-12-24/nigdi-stats.json";
import nigdiStatus from "../fixtures/2026-12-24/nigdi-status.json";
import pashanForecast from "../fixtures/2026-12-24/pashan-forecast.json";
import pashanStats from "../fixtures/2026-12-24/pashan-stats.json";
import pashanStatus from "../fixtures/2026-12-24/pashan-status.json";
import stationsAnswer from "../fixtures/2026-12-24/stations.json";
import type { Answers, Forecast, Stations, Stats, Status } from "./api/types";

export const PASHAN = 12238693;
export const NIGDI = 12236457;

// "satisfies": TypeScript refuses to compile this file if a real answer does not fit the page's types.
export const stations = stationsAnswer satisfies Stations;
export const pashan = {
  status: pashanStatus satisfies Status,
  stats: pashanStats satisfies Stats,
  forecast: pashanForecast satisfies Forecast,
} satisfies Answers;
export const nigdi = {
  status: nigdiStatus satisfies Status,
  stats: nigdiStats satisfies Stats,
  forecast: nigdiForecast satisfies Forecast,
} satisfies Answers;

/** MADE UP, for the states the real answers do not have: the same answer with a live record of the main model
    over this many checked hours. Its numbers are invented: 12.34 for the miss, 15.67 for "same as now",
    80 in 100 inside the range. */
export function madeUpChecked(stats: Stats, hours: number): Stats {
  const score = {
    scored_hours: hours,
    mae: 12.34,
    bias: -3.21,
    coverage_80: 0.8,
    mean_width: 40.1,
    persistence_mae: 15.67,
    first_scored: "2026-12-24T21:30:00Z",
    last_scored: "2026-12-26T03:30:00Z",
  };
  return {
    ...stats,
    live: { ...stats.live, ...score },
    live_by_tier: [{ tier: "full", ...score }, ...stats.live_by_tier.filter((tier) => tier.tier !== "full")],
    lead_time: { ...stats.lead_time, forecasts_issued: hours + 20 },
  };
}

/** MADE UP: Pashan's hours ahead handed out as Nigdi's, with the hours at `places` taken out. Nigdi had no
    hour ahead that night, and a station with one model size is the one with the other reason for a gap. */
export function madeUpNigdiHours(places: number[] = []): Answers {
  return {
    ...nigdi,
    forecast: {
      ...pashan.forecast,
      sensor_id: NIGDI,
      station: nigdi.forecast.station,
      forecasts: pashan.forecast.forecasts.filter((_, at) => !places.includes(at)),
    },
  };
}

/** A stand-in for `fetch` that answers the service's addresses from saved answers, and remembers what was asked.
    `says` changes what single addresses say: another answer, `null` for no answer at all, or a number for a refusal. */
export function savedService(asked: string[] = [], says: Record<string, unknown> = {}) {
  const answers: Record<string, unknown> = {
    "/stations": stations,
    "/status": pashan.status,
    "/stats": pashan.stats,
    "/forecast": pashan.forecast,
    [`/status?sensor_id=${NIGDI}`]: nigdi.status,
    [`/stats?sensor_id=${NIGDI}`]: nigdi.stats,
    [`/forecast?sensor_id=${NIGDI}`]: nigdi.forecast,
    ...says,
  };
  return async (address: string | URL | Request): Promise<Response> => {
    const path = String(address).replace("https://pune-aqi-api.onrender.com", "");
    asked.push(path);
    const body = answers[path];
    if (body === null) throw new TypeError(`no answer from ${path}`);
    if (typeof body === "number") return new Response(JSON.stringify({ detail: "refused" }), { status: body });
    return body === undefined
      ? new Response(JSON.stringify({ detail: "no model for that sensor" }), { status: 404 })
      : new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  };
}

/** The service as it is when nothing comes back from it. */
export const SILENT = { "/status": null, "/stats": null, "/forecast": null, "/stations": null };
