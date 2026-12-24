// The four answers of the service, as the page uses them. Written by hand, because the service's own
// description (/openapi.json) calls most of these parts "an object" and nothing more.
// Every real saved answer in fixtures/ must fit these types: answers.test.ts compiles them against it.
// All times are UTC, in ISO 8601.

/** One hour of /forecast. */
export interface ForecastRow {
  target_time: string;
  target_time_ist: string;
  lead_hours: number;
  point: number;
  lower: number;
  upper: number;
  issued_at: string;
  /** which size of the model made it: full, day or short */
  tier: string;
}

/** /forecast: the forecasts on file for the hours still ahead, oldest first. */
export interface Forecast {
  sensor_id: number;
  station: string | null;
  model_version: string;
  horizon_hours: number;
  band: string;
  data_as_of: string | null;
  generated_at: string;
  forecasts: ForecastRow[];
}

/** /status (the same answer as /health): is the job alive, how old is the newest reading. */
export interface Status {
  /** ok, upstream_lag or broken */
  status: string;
  commit?: string;
  checked_at: string;
  pipeline: {
    last_ok_run: string | null;
    hours_since_ok_run: number | null;
    runs_last_24h: number;
    stale_after_hours: number;
  };
  data: {
    /** An older service did not say which station its answer is about. */
    sensor_id?: number;
    newest_reading: string | null;
    hours_since_newest: number | null;
    upstream_lag_after_hours: number;
  };
  forecasts: {
    model_version: string;
    hours_ahead_on_file: number;
    newest_target: string | null;
    last_issued: string | null;
  };
}

/** How forecasts that have been checked turned out. With nothing checked yet, the numbers are null. */
export interface Score {
  scored_hours: number;
  mae: number | null;
  bias: number | null;
  coverage_80: number | null;
  mean_width: number | null;
  persistence_mae: number | null;
  first_scored: string | null;
  last_scored: string | null;
}

/** The same model in the test before it went live. A station that came in by rule S also has the numbers the rule judged. */
export interface WalkForward {
  n_served: number;
  mae_served: number;
  persistence_served: number;
  coverage_served?: number;
  mae_folds?: number;
  persistence_folds?: number;
  coverage?: number;
  worst_fold_coverage?: number;
}

export interface Tier {
  name: string;
  features: number;
  needs_hours: number | null;
  walk_forward: WalkForward | null;
}

/** /stats: the live record next to the test's numbers. */
export interface Stats {
  sensor_id: number;
  model_version: string;
  live: Score;
  live_by_tier: (Score & { tier: string })[];
  live_by_version: (Score & { model_version: string })[];
  lead_time: {
    forecasts_issued: number;
    mean_issue_delay_hours: number | null;
    mean_lead_hours: number | null;
    min_lead_hours: number | null;
  };
  availability_7d: { hours_with_forecast: number; hours: number; share: number };
  tiers: Tier[];
  walk_forward: WalkForward | null;
  trained_on: { rows: number; from: string; through: string };
}

/** /stations: every station that has a forecast, the default one first. */
export interface Stations {
  default: number;
  stations: { sensor_id: number; station: string | null; model_version: string; weather: string | null }[];
}

/** What the page knows about a station before it asks: its short name, and how many sizes its model has. */
export interface Station {
  sensor_id: number;
  name: string;
  tiers: number;
}

/** The three answers for one station. The forecast is the one the page cannot do without. */
export interface Answers {
  status: Status | null;
  stats: Stats | null;
  forecast: Forecast;
  /** how long the slowest of the answers took to arrive, in milliseconds; not known for a saved copy */
  tookMs?: number | null;
  /** how long the service itself worked on them, in milliseconds, if every answer said so */
  serverMs?: number | null;
  /** when the saved copy was taken, if these answers are a saved copy and not live */
  saved?: string | null;
}
