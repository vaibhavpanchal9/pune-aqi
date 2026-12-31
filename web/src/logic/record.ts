// The record, as the page reads it out of /stats: how the forecasts that have been checked turned out,
// live and in the test before the model went live.
import type { Stats, WalkForward } from "../api/types";
import { dayMonth } from "./time";

/** From this many checked hours on, the page shows a record's numbers. Below it the page says only how many
    are checked: over one hour the average miss is that hour's own miss, and with the forecast it would give
    the reading away (docs/decisions.md, 2026-12-24 (5) and (6)). */
export const RECORD_FROM = 24;

/** A record over fewer hours than this is short: seven days of hours. The page says so beside it. */
export const SHORT_BELOW = 168;

/** The aim of the range: it is built to hold the real reading eight times in ten, so of 100 readings 80
    should fall inside it. The page draws the aim as an upright mark, and says on which side of it a record is. */
export const AIM = 80;

/** A station that came in by rule S has the numbers the rule judged: the mean of the six test windows. */
export const judged = (test: WalkForward | null): boolean =>
  Boolean(test && test.mae_folds !== undefined && test.persistence_folds !== undefined);

/** The main model live, and the same model in the test. */
export function recordOf(stats: Stats) {
  const live = stats.live_by_tier.find((tier) => tier.tier === "full") ?? stats.live;
  const test = stats.tiers.find((tier) => tier.name === "full")?.walk_forward ?? null;
  const checked = live.scored_hours || 0; // a new station starts with none
  const shown = checked >= RECORD_FROM;
  return {
    live,
    test,
    checked,
    /** are the live record's numbers shown? */
    shown,
    /** is the shown record a short one? */
    short: shown && checked < SHORT_BELOW,
    since: live.first_scored ? dayMonth(new Date(live.first_scored)) : "",
    written: stats.lead_time.forecasts_issued,
    severalTiers: stats.tiers.length > 1,
    judged: judged(test),
  };
}

/** The record that the page shows at a glance, under the answer. */
export interface Glance {
  /** "live": over the checked hours of the live service. "test": over the scored hours of the test. */
  from: "live" | "test";
  hours: number;
  miss: number;
  same: number;
  /** the share of the readings that fell inside the range, from 0 to 1 */
  inside: number;
}

/** Which record the glance shows: the live one from 24 checked hours on, and before that the same model's
    record in the test. Null when neither has its numbers. The bars and the sentence over them both read
    this, so they cannot speak of different numbers. */
export function glanceOf(stats: Stats): Glance | null {
  const { live, test, checked, shown } = recordOf(stats);
  if (shown && live.mae !== null && live.persistence_mae !== null && live.coverage_80 !== null) {
    return { from: "live", hours: checked, miss: live.mae, same: live.persistence_mae, inside: live.coverage_80 };
  }
  if (test && test.coverage_served !== undefined) {
    return {
      from: "test",
      hours: test.n_served,
      miss: test.mae_served,
      same: test.persistence_served,
      inside: test.coverage_served,
    };
  }
  return null;
}

export interface TierRow {
  tier: string;
  checked: number;
  /** the row's numbers, or null while fewer than 24 of its hours are checked */
  numbers: { miss: number; same: number; inside: number } | null;
}

/** The same record for each size of the model, in the service's order. */
export function tierRows(stats: Stats): TierRow[] {
  return stats.live_by_tier.map((row) => {
    const enough = row.scored_hours >= RECORD_FROM;
    const complete = row.mae !== null && row.persistence_mae !== null && row.coverage_80 !== null;
    return {
      tier: row.tier,
      checked: row.scored_hours,
      numbers:
        enough && complete
          ? { miss: row.mae as number, same: row.persistence_mae as number, inside: row.coverage_80 as number }
          : null,
    };
  });
}
