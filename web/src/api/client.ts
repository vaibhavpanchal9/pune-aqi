// Asking the service. The page asks one address for everything it shows, and no other address for anything.
import type { Answers, Forecast, Stations, Stats, Status } from "./types";

// `npm run dev:live` passes "/api/..." on to the service through Vite's own proxy (vite.config.ts).
export const API = import.meta.env.MODE === "live" ? "/api" : "https://pune-aqi-api.onrender.com";

// Not /health: content blockers stop a page from asking any address that starts with onrender.com/health.
export const ASK = { status: "/status", stats: "/stats", forecast: "/forecast", stations: "/stations" } as const;

/** Give up after this many milliseconds: the free server sleeps, and takes a while to wake. */
export const PATIENCE = 75000;

async function ask<T>(path: string, signal: AbortSignal): Promise<T> {
  const reply = await fetch(API + path, { signal, cache: "no-store" });
  if (!reply.ok) throw new Error(`${path} answered ${reply.status}`);
  return (await reply.json()) as T;
}

/** For the default station the page asks the plain addresses, exactly as it always did. */
export const forStation = (path: string, sensorId: number, isDefault: boolean): string =>
  isDefault ? path : `${path}?sensor_id=${sensorId}`;

export const askStations = (signal: AbortSignal): Promise<Stations> => ask<Stations>(ASK.stations, signal);

/** The three answers for one station, asked at once. One failure must not sink the page; without the forecast there is nothing to show. */
export async function askStation(sensorId: number, isDefault: boolean, signal: AbortSignal): Promise<Answers> {
  const [status, stats, forecast] = await Promise.allSettled([
    ask<Status>(forStation(ASK.status, sensorId, isDefault), signal),
    ask<Stats>(forStation(ASK.stats, sensorId, isDefault), signal),
    ask<Forecast>(forStation(ASK.forecast, sensorId, isDefault), signal),
  ]);
  if (forecast.status !== "fulfilled") throw forecast.reason;
  return {
    status: status.status === "fulfilled" ? status.value : null,
    stats: stats.status === "fulfilled" ? stats.value : null,
    forecast: forecast.value,
  };
}
