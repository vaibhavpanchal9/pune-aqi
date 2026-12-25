// The check of an answer's shape, on the real saved answers and on answers broken on purpose.
import { beforeEach, expect, test, vi } from "vitest";
import refused from "../../fixtures/2026-12-24/refused-404.json";
import { NIGDI, nigdi, PASHAN, pashan, savedService, stations } from "../test-answers";
import { askStation, askStations } from "./client";
import { savedAnswer } from "./saved-dev";
import { isForecast, isStations, isStats, isStatus } from "./shape";

const real = [pashan, nigdi];
const never = new AbortController().signal;

test("every real saved answer is in the shape the page knows", () => {
  for (const answers of real) {
    expect([isForecast(answers.forecast), isStatus(answers.status), isStats(answers.stats)]).toEqual([
      true,
      true,
      true,
    ]);
  }
  expect(isStations(stations)).toBe(true);
});

test("an answer is not taken for another kind of answer, and a refusal is none of the four", () => {
  expect([
    isForecast(pashan.stats),
    isForecast(pashan.status),
    isStats(pashan.forecast),
    isStatus(pashan.stats),
  ]).toEqual([false, false, false, false]);
  expect([isStations(pashan.forecast), isStats(stations), isStatus(stations)]).toEqual([false, false, false]);
  expect([isForecast(refused), isStatus(refused), isStats(refused), isStations(refused)]).toEqual([
    false,
    false,
    false,
    false,
  ]);
  for (const nothing of [null, undefined, "", 0, [], "<html>Just a moment…</html>"]) {
    expect([isForecast(nothing), isStatus(nothing), isStats(nothing), isStations(nothing)]).toEqual([
      false,
      false,
      false,
      false,
    ]);
  }
});

test("a forecast with a part missing or of the wrong kind is not a forecast", () => {
  const good = pashan.forecast;
  const [first, ...rest] = good.forecasts;
  if (!first) throw new Error("the saved forecast has no hour");
  const broken: unknown[] = [
    { ...good, generated_at: undefined },
    { ...good, generated_at: "yesterday evening" },
    { ...good, forecasts: null },
    { ...good, forecasts: {} },
    { ...good, forecasts: [{ ...first, point: "47.8" }, ...rest] },
    { ...good, forecasts: [{ ...first, point: null }, ...rest] },
    { ...good, forecasts: [{ ...first, upper: Number.NaN }, ...rest] },
    { ...good, forecasts: [{ ...first, target_time: "soon" }, ...rest] },
    { ...good, forecasts: [{ ...first, tier: 1 }, ...rest] },
    { ...good, forecasts: [...rest, "an hour"] },
  ];
  expect(broken.map(isForecast)).toEqual(broken.map(() => false));
  // what the page does not use may be missing, and a new part does no harm
  const { band: _band, ...withoutBand } = good;
  expect([isForecast(withoutBand), isForecast({ ...good, weather: "clear", forecasts: [] })]).toEqual([true, true]);
});

test("a record or a status with a number where a time should be, or the other way round, is refused", () => {
  const { stats, status } = pashan;
  const badStats: unknown[] = [
    { ...stats, live: { ...stats.live, scored_hours: "820" } },
    { ...stats, live: { ...stats.live, mae: "14.36" } },
    { ...stats, live_by_tier: [{ ...stats.live_by_tier[0], tier: undefined }] },
    { ...stats, tiers: [{ name: "full", walk_forward: { n_served: 5532 } }] },
    { ...stats, trained_on: { ...stats.trained_on, from: 20250301 } },
    { ...stats, availability_7d: undefined },
  ];
  expect(badStats.map(isStats)).toEqual(badStats.map(() => false));
  const badStatus: unknown[] = [
    { ...status, status: 200 },
    { ...status, pipeline: { ...status.pipeline, runs_last_24h: "28" } },
    { ...status, data: { ...status.data, newest_reading: 85.3 } },
    { ...status, forecasts: undefined },
  ];
  expect(badStatus.map(isStatus)).toEqual(badStatus.map(() => false));
  // a station with nothing checked has no numbers yet, and an older service did not name the station: both are fine
  expect(isStats(nigdi.stats)).toBe(true);
  expect(isStatus({ ...status, data: { ...status.data, sensor_id: undefined } })).toBe(true);
});

beforeEach(() => {
  vi.stubGlobal("fetch", savedService());
});

/** A service that answers one address in a wrong shape, and the others as saved. */
function serviceWith(path: string, body: unknown) {
  const saved = savedService();
  return async (address: string | URL | Request) =>
    String(address).endsWith(path) ? new Response(JSON.stringify(body), { status: 200 }) : saved(address);
}

test("a forecast in a wrong shape is no answer: the page cannot go on without it", async () => {
  vi.stubGlobal("fetch", serviceWith("/forecast", { forecasts: "none today" }));
  await expect(askStation(PASHAN, true, never)).rejects.toThrow(
    "/forecast answered in a shape this page does not know",
  );
});

test("a record or a status in a wrong shape is left out, and the forecast is still shown", async () => {
  vi.stubGlobal("fetch", serviceWith("/stats", { live: "soon" }));
  const answers = await askStation(PASHAN, true, never);
  expect([answers.stats, answers.status?.status, answers.forecast.forecasts.length]).toEqual([
    null,
    "upstream_lag",
    16,
  ]);
  vi.stubGlobal("fetch", serviceWith(`/status?sensor_id=${NIGDI}`, []));
  expect((await askStation(NIGDI, false, never)).status).toBeNull();
});

test("the list of stations in a wrong shape is no list: the page keeps the one it knows", async () => {
  vi.stubGlobal("fetch", serviceWith("/stations", { stations: [{ sensor_id: "12238693" }] }));
  await expect(askStations(never)).rejects.toThrow("/stations answered in a shape");
});

test("the answers say how long they took, and how long the service worked if each of them said so", async () => {
  const timed = async (address: string | URL | Request) => {
    const reply = await savedService()(address);
    return new Response(await reply.text(), { status: 200, headers: { "Server-Timing": "app;dur=1.2" } });
  };
  vi.stubGlobal("fetch", timed);
  const answers = await askStation(PASHAN, true, never);
  expect(answers.serverMs).toBeCloseTo(3.6);
  expect(answers.tookMs).toBeGreaterThanOrEqual(0);
  expect(answers.saved).toBeNull();
  vi.stubGlobal("fetch", savedService()); // these answers name no time of the service
  expect((await askStation(PASHAN, true, never)).serverMs).toBeNull();
});

test("on this computer the page can be fed the saved answers: each address gets its own, and no other station any", async () => {
  expect(await savedAnswer("/forecast")).toEqual(pashan.forecast);
  expect(await savedAnswer("/status")).toEqual(pashan.status);
  expect(await savedAnswer(`/stats?sensor_id=${NIGDI}`)).toEqual(nigdi.stats);
  expect(await savedAnswer("/stations")).toEqual(stations);
  await expect(savedAnswer("/forecast?sensor_id=1")).rejects.toThrow("no saved answer");
  await expect(savedAnswer("/health")).rejects.toThrow("no saved answer");
});

test("on this computer a word in the address opens a state the saved answers do not have", async () => {
  await expect(savedAnswer("/forecast", "no-answer")).rejects.toThrow("made to give no answer");
  await expect(savedAnswer("/forecast", "refused")).rejects.toThrow("no saved answer");
  expect(await savedAnswer("/stations", "no-answer")).toEqual(stations); // the list of stations always comes
  const holes = (await savedAnswer("/forecast", "holes")) as typeof pashan.forecast;
  expect([holes.forecasts.length, isForecast(holes)]).toEqual([13, true]);
  const theirs = (await savedAnswer(`/forecast?sensor_id=${NIGDI}`, "holes")) as typeof pashan.forecast;
  expect([theirs.forecasts.length, theirs.sensor_id, theirs.station]).toEqual([13, NIGDI, nigdi.forecast.station]);
  const few = (await savedAnswer(`/stats?sensor_id=${NIGDI}`, "checked-5")) as typeof nigdi.stats;
  expect([few.live.scored_hours, isStats(few)]).toEqual([5, true]);
  expect(await savedAnswer("/status", "checked-5")).toEqual(pashan.status); // the other answers stay the saved ones
});
