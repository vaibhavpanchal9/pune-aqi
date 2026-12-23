// The rule for every state of the page: wherever the name of a level is shown, the three sentences about
// 24-hour averages are shown too. test-setup.ts asks it after every test that draws the whole page. Here it
// is asked for the states one by one, and the check itself is tested.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import type { Answers } from "./api/types";
import { ScaleMeter } from "./explain/ScaleMeter";
import { SCALE } from "./logic/scale";
import { Answer } from "./parts/Answer/Answer";
import { NIGDI, nigdi, PASHAN, pashan, savedService } from "./test-answers";
import { levelsNamed, levelsWithoutTheirNote, scaleNoteShown } from "./test-rules";

beforeEach(() => {
  vi.stubGlobal("fetch", savedService());
  window.history.replaceState(null, "", "/");
});

test("the check finds a level's name that stands without the sentences, and takes 'Moderately' for no name", () => {
  const scale = render(<ScaleMeter point={47.8} lower={35.7} upper={67.6} />);
  expect(levelsNamed(scale.container)).toEqual(SCALE.map((level) => level.name));
  expect(levelsWithoutTheirNote(scale.container)).toHaveLength(6);
  scale.unmount();
  const words = render(<p>Moderately polluted air is not good. Poorly lit, and very poor.</p>);
  expect(levelsNamed(words.container)).toEqual([]);
});

test("the three sentences alone name no level: “Good” and “Severe” inside them do not count", () => {
  const { container } = render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={0} />);
  const note = screen.getByText(/That scale is defined for 24-hour averages/);
  expect(levelsNamed(note)).toEqual([]);
  expect(levelsNamed(container).length).toBeGreaterThan(0);
});

test("every hour of the real forecast names its level, and the three sentences stand with it", () => {
  const hours = pashan.forecast.forecasts;
  expect(hours.length).toBeGreaterThan(10);
  for (let picked = 0; picked < hours.length; picked += 1) {
    const { container, unmount } = render(
      <Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={picked} />,
    );
    expect(levelsNamed(container).length).toBeGreaterThan(0);
    expect(levelsWithoutTheirNote(container)).toEqual([]);
    unmount();
  }
});

test("a made-up forecast in each of the six levels, and at 0 and at 900: the sentences stand with the name", () => {
  const last = pashan.forecast.forecasts.at(-1);
  if (!last) throw new Error("the saved forecast has no hour");
  for (const point of [0, 12, 45, 75, 105, 180, 320, 900]) {
    const forecasts = [{ ...last, point, lower: point * 0.75, upper: point * 1.4 }];
    const made: Answers = { ...pashan, forecast: { ...pashan.forecast, forecasts } };
    const { container, unmount } = render(<Answer answers={made} sensorId={PASHAN} oneTier={false} picked={0} />);
    expect(levelsNamed(container).length).toBeGreaterThan(0);
    expect(levelsWithoutTheirNote(container)).toEqual([]);
    unmount();
  }
});

test("where no level is named, the sentences are not needed: no hour ahead, still asking, no record", () => {
  const states: (Answers | null)[] = [nigdi, null, { ...nigdi, stats: null }, { ...nigdi, status: null }];
  for (const answers of states) {
    const { container, unmount } = render(<Answer answers={answers} sensorId={NIGDI} oneTier={true} picked={-1} />);
    expect(levelsNamed(container)).toEqual([]);
    expect(scaleNoteShown(container)).toBe(false);
    unmount();
  }
});

test("the whole page, through its states: asking, Pashan, Nigdi with nothing ahead, and back", async () => {
  render(<App />);
  expect(levelsWithoutTheirNote(document.body)).toEqual([]); // still asking
  await screen.findByText("Thursday 24 December, 4 in the afternoon");
  expect(levelsNamed(document.body).length).toBeGreaterThan(0);
  expect(levelsWithoutTheirNote(document.body)).toEqual([]);
  await userEvent.click(screen.getByRole("radio", { name: "Transport Nagar-Nigdi" }));
  await screen.findByText("No forecast is on file for the hours ahead.");
  expect(levelsNamed(document.body)).toEqual([]);
  await userEvent.click(screen.getByRole("radio", { name: "Pashan" }));
  await screen.findByText("Thursday 24 December, 4 in the afternoon");
  expect(levelsWithoutTheirNote(document.body)).toEqual([]);
});

test("the whole page when the service does not answer names no level", async () => {
  vi.stubGlobal("fetch", async () => new Response("no", { status: 503 }));
  render(<App />);
  expect(await screen.findByText("The service did not answer.")).toBeVisible();
  expect(levelsNamed(document.body)).toEqual([]);
});
