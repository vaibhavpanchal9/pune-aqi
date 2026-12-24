// Only for `npm run dev`: the saved answers of fixtures/, handed out in place of the service. So the page can
// be worked on with no internet, and the free service is not woken for every change. This file is never part
// of the built page: client.ts reaches for it only in development, and scripts/size.mjs checks the build.
const NIGDI = "12236457";
const files = import.meta.glob<{ default: unknown }>("../../fixtures/2026-12-24/*.json");

/** The saved answer for an address of the service, such as "/stats?sensor_id=12236457". A station with no
    saved answer is refused, as the service refuses a station it does not serve. */
export async function savedAnswer(path: string): Promise<unknown> {
  const [route = "", query = ""] = path.split("?");
  const sensor = new URLSearchParams(query).get("sensor_id");
  const whose = sensor === null ? "pashan-" : sensor === NIGDI ? "nigdi-" : null;
  const name = route === "/stations" ? "stations" : whose ? `${whose}${route.slice(1)}` : null;
  const load = name ? files[`../../fixtures/2026-12-24/${name}.json`] : undefined;
  if (!load) throw new Error(`${path}: no saved answer`);
  return (await load()).default;
}
