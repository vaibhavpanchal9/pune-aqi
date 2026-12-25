// Asking the service. The page asks one address for everything it shows, and no other address for anything.
import { isForecast, isStations, isStats, isStatus } from "./shape";
import type { Answers, Forecast, Stations, Stats, Status } from "./types";

/** The public service. The page's links lead here. */
export const SERVICE = "https://pune-aqi-api.onrender.com";

// `npm run dev:live` passes "/api/..." on to the service through Vite's own proxy (vite.config.ts).
export const API = import.meta.env.MODE === "live" ? "/api" : SERVICE;

// Not /health: content blockers stop a page from asking any address that starts with onrender.com/health.
export const ASK = { status: "/status", stats: "/stats", forecast: "/forecast", stations: "/stations" } as const;

/** Give up after this many milliseconds: the free server sleeps, and takes a while to wake. */
export const PATIENCE = 75000;

/** The service knows the address and has nothing for it: a station it does not serve. Asking again will not help. */
export class Refused extends Error {
  constructor(path: string) {
    super(`${path} answered 404`);
    this.name = "Refused";
  }
}

interface Arrived<T> {
  body: T;
  /** how long the answer took to arrive, in milliseconds */
  tookMs: number;
  /** how long the service says it worked, in its header Server-Timing ("app;dur=1.2"), or null */
  serverMs: number | null;
}

/** What one address says. In development (`npm run dev`) it is the saved answer, and the service is not asked. */
async function said(path: string, signal: AbortSignal): Promise<{ body: unknown; serverMs: number | null }> {
  if (import.meta.env.MODE === "development") {
    const { savedAnswer } = await import("./saved-dev");
    try {
      return { body: await savedAnswer(path), serverMs: null };
    } catch (problem) {
      // no saved answer for the address: that is what the service's refusal looks like
      throw problem instanceof TypeError ? problem : new Refused(path);
    }
  }
  const reply = await fetch(API + path, { signal, cache: "no-store" });
  if (reply.status === 404) throw new Refused(path);
  if (!reply.ok) throw new Error(`${path} answered ${reply.status}`);
  const timing = /dur=([\d.]+)/.exec(reply.headers.get("Server-Timing") ?? "");
  return { body: await reply.json(), serverMs: timing ? Number(timing[1]) : null };
}

/** One question. An answer that is refused, or that is not in the shape the page knows, is no answer. */
async function ask<T>(path: string, signal: AbortSignal, fits: (body: unknown) => body is T): Promise<Arrived<T>> {
  const start = performance.now();
  const { body, serverMs } = await said(path, signal);
  if (!fits(body)) throw new Error(`${path} answered in a shape this page does not know`);
  return { body, tookMs: performance.now() - start, serverMs };
}

/** For the default station the page asks the plain addresses, exactly as it always did. */
export const forStation = (path: string, sensorId: number, isDefault: boolean): string =>
  isDefault ? path : `${path}?sensor_id=${sensorId}`;

export const askStations = async (signal: AbortSignal): Promise<Stations> =>
  (await ask(ASK.stations, signal, isStations)).body;

/** The three answers for one station, asked at once. One failure must not sink the page; without the forecast there is nothing to show. */
export async function askStation(sensorId: number, isDefault: boolean, signal: AbortSignal): Promise<Answers> {
  const [status, stats, forecast] = await Promise.allSettled([
    ask<Status>(forStation(ASK.status, sensorId, isDefault), signal, isStatus),
    ask<Stats>(forStation(ASK.stats, sensorId, isDefault), signal, isStats),
    ask<Forecast>(forStation(ASK.forecast, sensorId, isDefault), signal, isForecast),
  ]);
  if (forecast.status !== "fulfilled") throw forecast.reason;
  const arrived = [status, stats, forecast].flatMap((answer) => (answer.status === "fulfilled" ? [answer.value] : []));
  return {
    status: status.status === "fulfilled" ? status.value.body : null,
    stats: stats.status === "fulfilled" ? stats.value.body : null,
    forecast: forecast.value.body,
    tookMs: Math.max(...arrived.map((answer) => answer.tookMs)),
    // the service's own time is only said when every answer that arrived named it
    serverMs: arrived.every((answer) => answer.serverMs !== null)
      ? arrived.reduce((sum, answer) => sum + (answer.serverMs ?? 0), 0)
      : null,
    saved: null,
  };
}
