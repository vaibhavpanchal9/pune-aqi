// First of all: does the judge work? Today's page, run on the saved answers, must write what it wrote that
// night. The sentences were read off the live page then, and are in the other tests of this project too.
import { afterEach, expect, test } from "vitest";
import { type OldPage, oldPage } from "./old-page";
import { NIGDI, nigdi, pashan } from "./test-answers";

let open: OldPage[] = [];
afterEach(() => {
  for (const page of open) page.close();
  open = [];
});

const live = { "/status": pashan.status, "/stats": pashan.stats, "/forecast": pashan.forecast };
const liveNigdi = {
  [`/status?sensor_id=${NIGDI}`]: nigdi.status,
  [`/stats?sensor_id=${NIGDI}`]: nigdi.stats,
  [`/forecast?sensor_id=${NIGDI}`]: nigdi.forecast,
};

test("today's page, run here on the saved answers, writes Pashan's forecast as it did that night", async () => {
  const page = await oldPage(live);
  open.push(page);
  expect(page.title()).toBe("Pashan, Pune: the air a day ahead");
  expect(page.text("f-when")).toBe("Thursday 24 December, 4 in the afternoon");
  expect(page.text("f-point")).toBe("48");
  expect(page.text("f-range")).toBe(
    "That is “Satisfactory” on India's scale. The range for this hour is 36 to 68, built to hold the real reading eight times in ten.",
  );
  expect(page.text("pulse-text")).toBe(
    "Running, but the station's readings are late. Newest reading: Wednesday 16:00.",
  );
  expect(page.text("plot-title")).toBe("The next 16 hours");
  expect(page.shown("gaps")).toBe(false);
});

test("today's page, asked for Nigdi, says that no forecast is on file", async () => {
  const page = await oldPage({ ...live, ...liveNigdi });
  open.push(page);
  await page.choose(1);
  expect(page.title()).toBe("Transport Nagar-Nigdi, Pune: the air a day ahead");
  expect(page.text("wait-1")).toBe("No forecast is on file for the hours ahead.");
  expect(page.text("rec-intro")).toBe(
    "No forecast for this station has been checked yet. A forecast is checked when the reading for its hour arrives. 6 have been written so far, and none is changed after it was written.",
  );
});

test("today's page says so when the service does not answer", async () => {
  const page = await oldPage({ "/status": null, "/stats": null, "/forecast": null });
  open.push(page);
  expect(page.text("wait-1")).toBe("The service did not answer.");
  expect(page.shown("wait-actions")).toBe(true);
});
