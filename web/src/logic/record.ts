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
