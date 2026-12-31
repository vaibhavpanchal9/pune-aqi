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
import { madeUpHoursFor } from "./made-up";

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

export { madeUpChecked, madeUpPoints } from "./made-up";

/** MADE UP: Pashan's hours ahead handed out as Nigdi's, with the hours at `places` taken out. Nigdi had no
    hour ahead that night, and a station with one model size is the one with the other reason for a gap. */
export const madeUpNigdiHours = (places: number[] = []): Answers => madeUpHoursFor(nigdi, pashan.forecast, places);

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
