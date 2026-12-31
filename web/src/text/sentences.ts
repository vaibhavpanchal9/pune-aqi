// The sentences that are built from the service's numbers. Each is today's page's sentence, word for word:
// only the numbers, the times and the names change. The fixed sentences are in fixed.json.
// Where this page differs from today's, Vaibhav said yes to it, and it is on the list in changes.json or
// among the approved sentences. On 24 December 2026: the record under 24 checked hours, "1 hour" for
// "1 hours", and "1 time" for "1 times". On 31 December 2026: "The next hour" for "The next 1 hours", over
// the chart and in what the chart says to a screen reader, and two sentences that today's page does not
// have: the lowest and the highest forecast on file, and what the record's numbers say.
import type { Answers, ForecastRow, Stats, Status, WalkForward } from "../api/types";
import { runsOf } from "../logic/hours";
import { one, thousands, whole } from "../logic/numbers";
import { AIM, glanceOf, judged, recordOf } from "../logic/record";
import { category } from "../logic/scale";
import { clock, dayMonth, shortDay, spokenHour, utcDay, weekday } from "../logic/time";
import approved from "./approved.json";
import fixed from "./fixed.json";

export { AIM, RECORD_FROM, recordOf } from "../logic/record";

const MODEL_NAMES: Record<string, string> = {
  full: "the main model",
  day: "the “day” model",
  short: "the “short” model",
};

export const modelName = (tier: string): string => MODEL_NAMES[tier] ?? tier;

/** "Pashan, Pune: the air a day ahead" */
export const titleOf = (stationName: string): string => stationName + fixed.titleEnd;

// ---------------------------------------------------------------- while the page waits

/** "7 s so far." The count stands after the sentence about the sleeping server, and changes every second. */
export const soFar = (seconds: number): string => `${seconds} s so far.`;

/** "It sleeps when nobody has asked for a while, and takes about 20 seconds to start. 7 s so far." */
export const wakingSentence = (seconds: number): string => `${fixed.wakingWhy} ${soFar(seconds)}`;

/** "This is a saved copy from Friday 18 December, 12:25. It is not live." */
export function savedSentence(savedAt: string): string {
  const when = new Date(savedAt);
  return `This is a saved copy from ${weekday(when)} ${dayMonth(when)}, ${clock(when)}. It is not live.`;
}

// ---------------------------------------------------------------- the answer for one hour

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

/** New, approved on 31 December 2026 (docs/decisions.md, 2026-12-31 (4)). The page leads with one hour, the
    one furthest ahead. This sentence says what all the forecasts on file hold:
    "Of the 16 forecasts on file, the lowest is 48 and the highest is 93."
    When all of them show the same number: "The 3 forecasts on file are the same: 48."
    With one forecast on file, or none, there is nothing to compare: no sentence.
    An hour without a forecast is not counted. The numbers are whole numbers, as the page shows a forecast,
    and the lowest, the highest and "the same" are decided on those. */
export function lowestHighestSentence(rows: ForecastRow[]): string | null {
  if (rows.length < 2) return null;
  const shown = rows.map((row) => Number(whole(row.point)));
  const lowest = Math.min(...shown);
  const highest = Math.max(...shown);
  if (lowest === highest) return `The ${rows.length} ${approved.allTheSame} ${lowest}.`;
  return `Of the ${rows.length} ${approved.lowestIs} ${lowest} ${approved.highestIs} ${highest}.`;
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

// ---------------------------------------------------------------- the hours ahead

/** "The next 16 hours", or "14 of the next 16 hours have a forecast" when some have none.
    Reworded, approved on 31 December 2026: "The next hour" when one forecast is on file and no hour ahead is
    without one. Today's page writes "The next 1 hours" there. */
export function hoursTitle(withForecast: number, inAll: number): string {
  if (withForecast === inAll) return inAll === 1 ? approved.nextHour : `The next ${withForecast} hours`;
  return `${withForecast} of the next ${inAll} hours ${withForecast === 1 ? "has" : "have"} a forecast`;
}

/** The sentence that names the hours without a forecast, and says why. Null when no hour is missing.
    `missing` holds the hours, oldest first; a station with one model size gets the other reason. */
export function gapsSentence(missing: number[], oneTier: boolean): string | null {
  if (missing.length === 0) return null;
  const name = (time: number) => `${weekday(new Date(time))} ${clock(new Date(time))}`;
  const spans = runsOf(missing).map(([first, last]) =>
    first === last ? name(first) : `${name(first)} to ${name(last)}`,
  );
  const list = spans.length > 1 ? `${spans.slice(0, -1).join(", ")} and ${spans.at(-1)}` : spans[0];
  const single = missing.length === 1;
  const why = oneTier
    ? `${single ? "For that hour, one" : "For each of them, one"} of the readings this station's model needs was missing. “This station's forecast”, further down, says which ones.`
    : `${single ? "For that hour" : "For them"} the readings the forecast starts from were missing.`;
  return `No forecast for ${missing.length} of these hours: ${list}. The chart leaves ${single ? "it" : "them"} empty. ${why}`;
}

/** What the chart says of itself to a screen reader:
    "Forecast and range for the next 16 hours. The table under the chart has every value."
    Reworded, approved on 31 December 2026: "Forecast and range for the next hour." when one forecast is on
    file and no hour ahead is without one. Today's page says "the next 1 hours" there. */
export function chartSentence(withForecast: number, inAll: number): string {
  if (withForecast === 1 && inAll === 1) return `${approved.chartNextHour} ${fixed.chartTable}`;
  const which = inAll === withForecast ? `the next ${withForecast}` : `${withForecast} of the next ${inAll}`;
  return `Forecast and range for ${which} hours. ${fixed.chartTable}`;
}

/** What the chart says of the picked hour to a screen reader: "Thursday 16:00: around 48, between 36 and 68" */
export function chartValue(row: ForecastRow): string {
  const target = new Date(row.target_time);
  return `${weekday(target)} ${clock(target)}: around ${whole(row.point)}, between ${whole(row.lower)} and ${whole(row.upper)}`;
}

/** An hour as the table and the chart name it: "Thu 24 Dec, 16:00" */
export function hourLabel(time: number | string): string {
  const hour = new Date(time);
  return `${shortDay(hour)}, ${clock(hour)}`;
}

// ---------------------------------------------------------------- the record

/** New, approved on 24 December 2026: "5 forecasts have been checked so far. The record is shown when 24 are checked." */
function checkedSoFar(checked: number, severalTiers: boolean): string {
  const what = `${thousands(checked)} ${checked === 1 ? "forecast" : "forecasts"}${severalTiers ? " of the main model" : ""}`;
  return `${what} ${checked === 1 ? approved.hasBeenChecked : approved.haveBeenChecked} ${approved.recordFrom}`;
}

/** The first sentence of the record. */
export function recordIntro(stats: Stats): string {
  const { checked, shown, since, written, severalTiers } = recordOf(stats);
  if (checked === 0) {
    return `No forecast for this station has been checked yet. A forecast is checked when the reading for its hour arrives. ${thousands(written)}${written === 1 ? " has" : " have"} been written so far, and none is changed after it was written.`;
  }
  if (!shown) return checkedSoFar(checked, severalTiers);
  return `Since ${since}, ${thousands(checked)} forecasts${severalTiers ? " of the main model" : ""} have been checked against the reading that arrived a day later. None was changed after it was written.`;
}

/** New, approved on 31 December 2026 (docs/decisions.md, 2026-12-31 (4)): what the record's numbers say, in
    one sentence over the bars.
    "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same as now” with 15.7, and
    75 readings in 100 fell inside the range, fewer than the aim of 80."
    The model behind: "more than “same as now” with 15.7". The two equal: "as much as “same as now”".
    The range above its aim: "more than the aim of 80." At its aim: "which is the aim."
    Under 24 checked hours the live record's numbers are not shown, and the sentence gives the test's:
    "In the test, over all 2,863 scored hours, the forecasts missed by 11.3 on average, ...".
    The words are decided on the numbers as the page shows them: the miss with one decimal, the readings in
    100 as a whole number. The sentence judges nothing: it says the same plain words when the model is behind.
    Null when the record has no numbers to show. */
export function recordSentence(stats: Stats): string | null {
  const glance = glanceOf(stats);
  if (!glance) return null;
  const [model, same, inside] = [miss(glance.miss), miss(glance.same), whole(100 * glance.inside)];
  const over =
    glance.from === "live"
      ? `Over ${thousands(glance.hours)} ${approved.missedBy}`
      : `In the test, over all ${thousands(glance.hours)} ${approved.missedByInTest}`;
  const against =
    Number(model) < Number(same)
      ? `${approved.lessThanSame} ${same}, and`
      : Number(model) > Number(same)
        ? `${approved.moreThanSame} ${same}, and`
        : `${approved.asMuchAsSame} and`;
  const aim =
    Number(inside) < AIM ? approved.fewerThanAim : Number(inside) > AIM ? approved.moreThanAim : approved.atTheAim;
  return `${over} ${model} ${against} ${inside} ${aim}`;
}

export const liveLabel = (since: string): string => `Live, since ${since}`;
/** "606 hours". Reworded, approved on 24 December 2026: "1 hour", where today's page writes "1 hours". */
export const hoursLabel = (checked: number): string => (checked === 1 ? "1 hour" : `${thousands(checked)} hours`);
export const testLabel = (scored: number): string => `over all ${thousands(scored)} scored hours`;
export const inHundred = (share: number): string => `${whole(100 * share)} in 100`;
export const miss = (value: number): string => one(value);

/** For a station that came in by rule S: "The rule that let this station in judged the mean of the six test
    windows: 15.1 against 17.4 for “same as now”." */
export function ruleMissSentence(test: WalkForward | null): string | null {
  if (!test || !judged(test)) return null;
  return `The rule that let this station in judged the mean of the six test windows: ${one(test.mae_folds as number)} against ${one(test.persistence_folds as number)} for “same as now”.`;
}

/** "As the mean of the six windows the range held 76 in 100. In its worst window: 71 in 100." */
export function ruleInsideSentence(test: WalkForward | null): string | null {
  if (!test || !judged(test) || test.coverage === undefined || test.worst_fold_coverage === undefined) return null;
  return `As the mean of the six windows the range held ${whole(100 * test.coverage)} in 100. In its worst window: ${whole(100 * test.worst_fold_coverage)} in 100.`;
}

/** "In the last seven days a forecast was on file for 6 of 168 hours." */
export const availabilitySentence = (stats: Stats): string =>
  `In the last seven days a forecast was on file for ${stats.availability_7d.hours_with_forecast} of ${stats.availability_7d.hours} hours.`;

// ---------------------------------------------------------------- this station's forecast (a model with one size)

/** "Transport Nagar-Nigdi has the same recipe as Pashan, fitted to its own readings: 5,462 hours from
    1 March 2025 to 11 November 2026." */
export function ownLearnedSentence(stationName: string, stats: Stats | null): string {
  const learned = stats?.trained_on;
  const from = learned
    ? `: ${thousands(learned.rows)} hours from ${utcDay(learned.from)} to ${utcDay(learned.through)}.`
    : ".";
  return `${stationName} has the same recipe as Pashan, fitted to its own readings${from}`;
}

/** The test's numbers of a station that came in by rule S, each named by its kind. Null for any other station. */
export function ownTestSentence(test: WalkForward | null): string | null {
  if (!test || !judged(test)) return null;
  if (test.coverage_served === undefined || test.coverage === undefined || test.worst_fold_coverage === undefined) {
    return null;
  }
  return `In the test, over all ${thousands(test.n_served)} scored hours, its average miss was ${one(test.mae_served)} against ${one(test.persistence_served)} for “same as now”, and its range held ${whole(100 * test.coverage_served)} readings in 100. The rule judged the mean of the six test windows: ${one(test.mae_folds as number)} against ${one(test.persistence_folds as number)}, with a range that held ${whole(100 * test.coverage)} in 100 on average and ${whole(100 * test.worst_fold_coverage)} in 100 in its worst window. The two kinds of number differ because the six windows do not hold the same number of hours.`;
}

/** "For this hour's forecast of 48 it runs from 36 to 68." */
export const ownRangeSentence = (row: ForecastRow): string =>
  `For this hour's forecast of ${whole(row.point)} it runs from ${whole(row.lower)} to ${whole(row.upper)}.`;

// ---------------------------------------------------------------- how it runs

/** The facts under "How it runs", one sentence each: only those the answers can say. */
export function factsOf(answers: Answers, sensorId: number): string[] {
  const { status, stats, forecast } = answers;
  const facts: string[] = [];
  if (forecast.station) facts.push(`The station's official name is ${forecast.station}.`);
  if (status) {
    const runs = status.pipeline.runs_last_24h;
    // reworded, approved on 24 December 2026: "1 time", where today's page writes "1 times"
    facts.push(
      runs === 1 ? "The job ran 1 time in the last 24 hours." : `The job ran ${runs} times in the last 24 hours.`,
    );
  }
  const age = status?.data.sensor_id === sensorId ? status.data.hours_since_newest : null;
  if (age !== null && age !== undefined) {
    facts.push(`The newest reading is ${one(age)} hours old: the station publishes late.`);
  }
  if (stats?.trained_on) {
    const learned = stats.trained_on;
    facts.push(
      `The model learned from ${thousands(learned.rows)} hours of readings, ${utcDay(learned.from)} to ${utcDay(learned.through)}.`,
    );
  }
  return facts;
}

/** When the answers are from, how fast they came, and which of them did not come. */
export function askedSentence(answers: Answers): string {
  const asked = new Date(answers.forecast.generated_at);
  let line = `${answers.saved ? "These answers are from " : "Asked on "}${weekday(asked)} ${dayMonth(asked)} at ${clock(asked)}.`;
  if (answers.tookMs !== null && answers.tookMs !== undefined) {
    const itself =
      answers.serverMs !== null && answers.serverMs !== undefined
        ? `; the service itself worked for ${one(answers.serverMs)} ms.`
        : ".";
    line += ` The answers came back in ${Math.round(answers.tookMs)} ms${itself}`;
  }
  const missing = [answers.status ? null : "/status", answers.stats ? null : "/stats"].filter(Boolean);
  if (missing.length) {
    line += ` No answer came from ${missing.join(" and ")}. A content blocker in the browser can stop a request like that.`;
  }
  return line;
}
