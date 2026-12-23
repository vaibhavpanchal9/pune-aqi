// The sentences that are built from the service's numbers. Each is the old page's sentence, word for word:
// only the numbers, the times and the names change. The fixed sentences are in fixed.json.
import type { ForecastRow, Stats, Status } from "../api/types";
import { one, thousands, whole } from "../logic/numbers";
import { category } from "../logic/scale";
import { clock, dayMonth, spokenHour, weekday } from "../logic/time";
import fixed from "./fixed.json";

const MODEL_NAMES: Record<string, string> = {
  full: "the main model",
  day: "the “day” model",
  short: "the “short” model",
};

export const modelName = (tier: string): string => MODEL_NAMES[tier] ?? tier;

/** "Pashan, Pune: the air a day ahead" */
export const titleOf = (stationName: string): string => stationName + fixed.titleEnd;

/** "Thursday 24 December, 4 in the afternoon" */
export function whenOf(row: ForecastRow): string {
  const target = new Date(row.target_time);
  return `${weekday(target)} ${dayMonth(target)}, ${spokenHour(target)}`;
}

/** "That is “Satisfactory” on India's scale." */
export const levelSentence = (row: ForecastRow): string =>
  `That is “${category(Math.round(row.point))}” on India's scale.`;

/** "The range for this hour is 36 to 68, built to hold the real reading eight times in ten." */
export const rangeSentence = (row: ForecastRow): string =>
  `The range for this hour is ${whole(row.lower)} to ${whole(row.upper)}, built to hold the real reading eight times in ten.`;

/** "Written down on Wednesday at 19:31, 20 hours before. It is never changed afterwards." */
export function writtenSentence(row: ForecastRow): string {
  const target = new Date(row.target_time);
  const issued = new Date(row.issued_at);
  const ahead = Math.round((target.getTime() - issued.getTime()) / 3600000);
  const written = `Written down on ${weekday(issued)} at ${clock(issued)}, ${ahead}${ahead === 1 ? " hour" : " hours"} before. It is never changed afterwards.`;
  if (row.tier === "full") return written;
  return `${written} Made by ${modelName(row.tier)}, a smaller one, because some older readings were missing.`;
}

export type PulseKind = "ok" | "late" | "stopped";

/** The status line: is the hourly job alive, and how new is the newest reading. Null when the answer cannot say. */
export function pulseOf(status: Status | null, sensorId: number): { kind: PulseKind; words: string } | null {
  if (!status?.pipeline.last_ok_run || !status.data.newest_reading) return null;
  const lastRun = new Date(status.pipeline.last_ok_run);
  const newest = new Date(status.data.newest_reading);
  const own = status.data.sensor_id === sensorId;
  if (status.status !== "broken" && !own) {
    // this answer is about another station's readings: it can only say that the job runs
    return { kind: "ok", words: `Running. Last run at ${clock(lastRun)}.` };
  }
  if (status.status === "ok") {
    return { kind: "ok", words: `Running. Last run at ${clock(lastRun)}. Newest reading: ${clock(newest)}.` };
  }
  if (status.status === "upstream_lag") {
    return {
      kind: "late",
      words: `Running, but the station's readings are late. Newest reading: ${weekday(newest)} ${clock(newest)}.`,
    };
  }
  return {
    kind: "stopped",
    words: `The collecting job has stopped. Its last run was on ${weekday(lastRun)} at ${clock(lastRun)}.`,
  };
}

/** "The last forecast on file was for Wednesday 23 December, 13:00. It was written on Tuesday at 15:31." */
export function lastForecastSentence(status: Status | null, sensorId: number): string | null {
  const on = status?.data.sensor_id === sensorId ? status.forecasts : null;
  if (!on?.newest_target || !on.last_issued) return null;
  const target = new Date(on.newest_target);
  const issued = new Date(on.last_issued);
  return `The last forecast on file was for ${weekday(target)} ${dayMonth(target)}, ${clock(target)}. It was written on ${weekday(issued)} at ${clock(issued)}.`;
}

/** The record, as the page reads it out of /stats: the main model live, and the same model in the test. */
export function recordOf(stats: Stats) {
  const live = stats.live_by_tier.find((tier) => tier.tier === "full") ?? stats.live;
  const test = stats.tiers.find((tier) => tier.name === "full")?.walk_forward ?? null;
  const checked = live.scored_hours || 0; // a new station starts with none
  const since = live.first_scored ? dayMonth(new Date(live.first_scored)) : "";
  return {
    live,
    test,
    checked,
    since,
    written: stats.lead_time.forecasts_issued,
    severalTiers: stats.tiers.length > 1,
  };
}

/** The first sentence of the record. */
export function recordIntro(stats: Stats): string {
  const { checked, since, written, severalTiers } = recordOf(stats);
  if (checked === 0) {
    return `No forecast for this station has been checked yet. A forecast is checked when the reading for its hour arrives. ${thousands(written)}${written === 1 ? " has" : " have"} been written so far, and none is changed after it was written.`;
  }
  return `Since ${since}, ${thousands(checked)} forecasts${severalTiers ? " of the main model" : ""} have been checked against the reading that arrived a day later. None was changed after it was written.`;
}

export const liveLabel = (since: string): string => `Live, since ${since}`;
export const hoursLabel = (checked: number): string => `${thousands(checked)} hours`;
export const testLabel = (scored: number): string => `over all ${thousands(scored)} scored hours`;
export const inHundred = (share: number): string => `${whole(100 * share)} in 100`;
export const miss = (value: number): string => one(value);
