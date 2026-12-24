// Is an answer what the page expects? The page checks before it draws, and treats an answer in a wrong shape
// as no answer: better the sentence "The service did not answer." than a page full of "undefined" and "NaN".
// Only what the page uses is checked. A part the service adds later does no harm.
import type { Forecast, ForecastRow, Score, Stations, Stats, Status, Tier, WalkForward } from "./types";

type Thing = Record<string, unknown>;
type Check = (value: unknown) => boolean;

const thing = (value: unknown): value is Thing => typeof value === "object" && value !== null && !Array.isArray(value);
const number: Check = (value) => typeof value === "number" && Number.isFinite(value);
const text: Check = (value) => typeof value === "string";
/** a moment the browser can read, such as "2026-12-23T19:30:00Z" */
const time: Check = (value) => typeof value === "string" && !Number.isNaN(Date.parse(value));
const orNull =
  (check: Check): Check =>
  (value) =>
    value === null || check(value);
const orNone =
  (check: Check): Check =>
  (value) =>
    value === undefined || check(value);
const listOf =
  (check: Check): Check =>
  (value) =>
    Array.isArray(value) && value.every(check);
/** every named part passes its check */
const has = (value: unknown, parts: Record<string, Check>): value is Thing =>
  thing(value) && Object.entries(parts).every(([name, check]) => check(value[name]));

const forecastRow = (value: unknown): value is ForecastRow =>
  has(value, { target_time: time, issued_at: time, point: number, lower: number, upper: number, tier: text });

export const isForecast = (value: unknown): value is Forecast =>
  has(value, {
    sensor_id: number,
    station: orNone(orNull(text)),
    generated_at: time,
    forecasts: listOf(forecastRow),
  });

export const isStatus = (value: unknown): value is Status =>
  has(value, {
    status: text,
    pipeline: (part) => has(part, { last_ok_run: orNull(time), runs_last_24h: number }),
    data: (part) =>
      has(part, {
        sensor_id: orNone(number),
        newest_reading: orNull(time),
        hours_since_newest: orNone(orNull(number)),
      }),
    forecasts: (part) => has(part, { newest_target: orNull(time), last_issued: orNull(time) }),
  });

const score = (value: unknown): value is Score =>
  has(value, {
    scored_hours: number,
    mae: orNull(number),
    coverage_80: orNull(number),
    persistence_mae: orNull(number),
    first_scored: orNull(time),
  });

const walkForward = (value: unknown): value is WalkForward =>
  has(value, {
    n_served: number,
    mae_served: number,
    persistence_served: number,
    coverage_served: orNone(number),
    mae_folds: orNone(number),
    persistence_folds: orNone(number),
    coverage: orNone(number),
    worst_fold_coverage: orNone(number),
  });

const tier = (value: unknown): value is Tier => has(value, { name: text, walk_forward: orNull(walkForward) });

export const isStats = (value: unknown): value is Stats =>
  has(value, {
    live: score,
    live_by_tier: listOf((row) => score(row) && has(row, { tier: text })),
    lead_time: (part) => has(part, { forecasts_issued: number }),
    availability_7d: (part) => has(part, { hours_with_forecast: number, hours: number }),
    tiers: listOf(tier),
    trained_on: (part) => has(part, { rows: number, from: time, through: time }),
  });

export const isStations = (value: unknown): value is Stations =>
  has(value, {
    default: number,
    stations: listOf((station) => has(station, { sensor_id: number, station: orNull(text) })),
  });
