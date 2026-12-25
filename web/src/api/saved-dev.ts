// Only for `npm run dev`: the saved answers of fixtures/, handed out in place of the service. So the page can
// be worked on with no internet, and the free service is not woken for every change. This file is never part
// of the built page: client.ts reaches for it only in development, and scripts/size.mjs checks the build.
//
// A word in the address opens a state that the saved answers do not have (web/README.md lists them):
//   ?state=no-answer   the service does not answer
//   ?state=slow        the service takes eight seconds, as when it wakes
//   ?state=refused     the service does not serve the station
//   ?state=holes       three hours ahead have no forecast (MADE UP)
//   ?state=checked-5   a record of five checked hours (MADE UP)
import { madeUpChecked, madeUpHoles } from "../made-up";
import type { Forecast, Stats } from "./types";

const NIGDI = "12236457";
const files = import.meta.glob<{ default: unknown }>("../../fixtures/2026-12-24/*.json");

async function saved(name: string): Promise<unknown> {
  const load = files[`../../fixtures/2026-12-24/${name}.json`];
  if (!load) throw new Error(`${name}: no saved answer`);
  return (await load()).default;
}

/** The saved answer for an address of the service, such as "/stats?sensor_id=12236457". A station with no
    saved answer is refused, as the service refuses a station it does not serve. */
export async function savedAnswer(path: string, state: string | null = stateInAddress()): Promise<unknown> {
  const [route = "", query = ""] = path.split("?");
  if (route === "/stations") return saved("stations");
  const sensor = new URLSearchParams(query).get("sensor_id");
  const whose = sensor === null ? "pashan" : sensor === NIGDI ? "nigdi" : null;
  if (!whose || !["/status", "/stats", "/forecast"].includes(route)) throw new Error(`${path}: no saved answer`);
  if (state === "no-answer") throw new TypeError(`${path}: made to give no answer`);
  if (state === "refused") throw new Error(`${path}: no saved answer`);
  if (state === "slow") await new Promise((done) => setTimeout(done, 8000));
  if (state === "holes" && route === "/forecast") {
    // Nigdi had no hour ahead that night: for it, Pashan's hours are handed out under its name
    const [theirs, hours] = await Promise.all([saved(`${whose}-forecast`), saved("pashan-forecast")]);
    const { sensor_id, station } = theirs as Forecast;
    return { ...madeUpHoles(hours as Forecast, [5, 9, 10]), sensor_id, station };
  }
  if (state === "checked-5" && route === "/stats") return madeUpChecked((await saved(`${whose}-stats`)) as Stats, 5);
  return saved(`${whose}${route.replace("/", "-")}`);
}

/** The state named in the page's address, if any. */
function stateInAddress(): string | null {
  return typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("state");
}
