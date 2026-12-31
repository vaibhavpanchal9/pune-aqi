// Every fixed sentence is really on the page. The page is drawn in each of its states, and everything a
// visitor can read or hear is collected: the text, and the names that only a screen reader says. Each
// sentence of fixed.json and of approved.json must be found in some state. A sentence that is in the files
// and never on the page would be a claim nobody can check.
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import page from "../../index.html?raw";
import { App } from "../App";
import {
  madeUpChecked,
  madeUpNigdiHours,
  madeUpPoints,
  NIGDI,
  nigdi,
  pashan,
  SILENT,
  savedService,
} from "../test-answers";
import approved from "./approved.json";
import drafts from "./drafts.json";
import fixed from "./fixed.json";

beforeEach(() => {
  window.history.replaceState(null, "", "/");
});

/** Everything on the page now that a visitor can read or hear, blanks made single. */
function wordsNow(): string {
  const named = [...document.querySelectorAll("[aria-label]")].map((part) => part.getAttribute("aria-label"));
  return [document.body.textContent, ...named].join(" ").replace(/\s+/g, " ");
}

const nigdiAt = (path: string) => `${path}?sensor_id=${NIGDI}`;

/** The page in each of its states, one after the other, and all the words they showed. */
async function everyState(): Promise<string> {
  const seen: string[] = [];
  const keep = () => seen.push(wordsNow());
  const ready = () => screen.findByText("Thursday 24 December, 4 in the afternoon");

  // 1. still asking, then Pashan as it was, with every fold opened by the browser or not: the words are there
  vi.stubGlobal("fetch", savedService());
  render(<App />);
  keep();
  await ready();
  keep();
  fireEvent.change(screen.getByRole("slider"), { target: { value: "0" } }); // an hour at night
  keep();
  // 2. asking again with no answer
  vi.stubGlobal("fetch", savedService([], SILENT));
  await userEvent.click(screen.getByRole("button", { name: "Ask again" }));
  await screen.findByText(fixed.noAnswerThisTime);
  keep();
  cleanup();

  // 3. hours without a forecast, for a station with smaller models, and a short record
  const holes = { ...pashan.forecast, forecasts: pashan.forecast.forecasts.filter((_, at) => at !== 5) };
  vi.stubGlobal("fetch", savedService([], { "/forecast": holes, "/stats": madeUpChecked(pashan.stats, 30) }));
  render(<App />);
  await ready();
  keep();
  cleanup();

  // 4. the record did not arrive
  vi.stubGlobal("fetch", savedService([], { "/stats": null }));
  render(<App />);
  await ready();
  keep();
  cleanup();

  // 5. Nigdi as it was: no hour ahead, nothing checked
  window.history.replaceState(null, "", `/?sensor_id=${NIGDI}`);
  vi.stubGlobal("fetch", savedService());
  render(<App />);
  await screen.findByText(fixed.nothingAhead);
  keep();
  cleanup();

  // 6. Nigdi with made-up hours ahead and a made-up record of five hours
  const made = madeUpNigdiHours([5]);
  vi.stubGlobal(
    "fetch",
    savedService([], { [nigdiAt("/forecast")]: made.forecast, [nigdiAt("/stats")]: madeUpChecked(nigdi.stats, 5) }),
  );
  render(<App />);
  await ready();
  keep();
  cleanup();

  // 7. no answer for Nigdi, and for Pashan with the saved copy
  vi.stubGlobal(
    "fetch",
    savedService([], { [nigdiAt("/status")]: null, [nigdiAt("/stats")]: null, [nigdiAt("/forecast")]: null }),
  );
  render(<App />);
  await screen.findByText(fixed.noAnswerWhyOther);
  keep();
  cleanup();
  window.history.replaceState(null, "", "/");
  vi.stubGlobal("fetch", savedService([], SILENT));
  render(<App />);
  await screen.findByText(fixed.noAnswerWhy);
  keep();
  await userEvent.click(screen.getByRole("button", { name: fixed.showSaved }));
  await screen.findByText(/^This is a saved copy from/);
  keep();
  cleanup();

  // 8. a station with smaller models and no hour ahead
  vi.stubGlobal("fetch", savedService([], { "/forecast": { ...pashan.forecast, forecasts: [] } }));
  render(<App />);
  await screen.findByText(fixed.nothingAhead);
  keep();
  cleanup();

  // 9. a made-up forecast of 1 and of 0, and a made-up record of one checked hour
  const last = pashan.forecast.forecasts.at(-1);
  if (!last) throw new Error("the saved forecast has no hour");
  for (const point of [1.2, 0]) {
    const tiny = { ...pashan.forecast, forecasts: [{ ...last, point, lower: point * 0.7, upper: point * 1.4 }] };
    vi.stubGlobal("fetch", savedService([], { "/forecast": tiny, "/stats": madeUpChecked(pashan.stats, 1) }));
    render(<App />);
    await ready();
    keep();
    cleanup();
  }

  // 10. MADE UP: three forecasts on file, and the page shows the same number for each
  vi.stubGlobal("fetch", savedService([], { "/forecast": madeUpPoints(pashan.forecast, [47.6, 48.2, 48.4]) }));
  render(<App />);
  await screen.findByText("Thursday 24 December, 3 at night");
  keep();
  cleanup();

  // 11. MADE UP: one forecast on file, for the hour that comes next
  vi.stubGlobal("fetch", savedService([], { "/forecast": madeUpPoints(pashan.forecast, [47.8]) }));
  render(<App />);
  await screen.findByText("Thursday 24 December, 1 at night");
  keep();
  cleanup();

  // 12. MADE UP: a live record that is behind “same as now”, and one that is equal to it
  for (const mae of [16.2, 15.72]) {
    const record = madeUpChecked(pashan.stats, 606, { mae, persistence_mae: 15.72, coverage_80: 0.751 });
    vi.stubGlobal("fetch", savedService([], { "/stats": record }));
    render(<App />);
    await ready();
    keep();
    cleanup();
  }

  // 13. a station that the service refuses, when the list of stations did not arrive either
  window.history.replaceState(null, "", `/?sensor_id=${NIGDI}`);
  vi.stubGlobal(
    "fetch",
    savedService([], {
      "/stations": null,
      [nigdiAt("/status")]: 404,
      [nigdiAt("/stats")]: 404,
      [nigdiAt("/forecast")]: 404,
    }),
  );
  render(<App />);
  await screen.findByText(approved.refused);
  keep();
  cleanup();
  window.history.replaceState(null, "", "/");

  // 14. a slow service
  vi.useFakeTimers();
  vi.stubGlobal("fetch", () => new Promise<Response>(() => {}));
  render(<App />);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(4000);
  });
  keep();
  cleanup();
  vi.useRealTimers();

  return seen.join(" ");
}

test("every fixed and every approved sentence is on the page in some state, or in the page's own file", async () => {
  const words = `${await everyState()} ${page.replace(/\s+/g, " ")}`;
  const missing = Object.entries({ ...fixed, ...approved }).filter(([, sentence]) => !words.includes(sentence.trim()));
  expect(missing).toEqual([]);
});

test("what waits for a yes is on the page too, so that it can be seen in place", async () => {
  const words = await everyState();
  const waiting: Record<string, string> = drafts; // nothing waits just now: every new sentence has its yes
  const missing = Object.entries(waiting).filter(([, sentence]) => !words.includes(sentence));
  expect(missing).toEqual([]);
});
