import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { NIGDI, savedService } from "./test-answers";

let asked: string[];

beforeEach(() => {
  asked = [];
  vi.stubGlobal("fetch", savedService(asked));
  window.history.replaceState(null, "", "/");
});

test("the page opens on Pashan, with one title and the forecast for the hour furthest ahead", async () => {
  render(<App />);
  expect(await screen.findByText("Thursday 24 December, 4 in the afternoon")).toBeVisible();
  const titles = screen.getAllByRole("heading", { level: 1 });
  expect(titles).toHaveLength(1);
  expect(titles[0]).toHaveTextContent("Pashan, Pune: the air a day ahead");
  expect(document.title).toBe("Pashan, Pune: the air a day ahead");
  expect(screen.getByText("48")).toBeVisible();
  expect(screen.getByText("That is “Satisfactory” on India's scale.")).toBeVisible();
});

test("the sentences about 24-hour averages are on the page once: under the scale, and nowhere a second time", async () => {
  render(<App />);
  await screen.findByText("Thursday 24 December, 4 in the afternoon");
  expect(screen.getAllByText(/That scale is defined for 24-hour averages\./)).toHaveLength(1);
  expect(document.body.textContent?.split("24-hour averages")).toHaveLength(2);
});

test("the opening sentence says what is forecast, for where, and that it is checked", () => {
  render(<App />);
  expect(
    screen.getByText(
      "A forecast of PM2.5, the fine dust in the air, a day ahead and hour by hour, for two measuring stations in the Pune area: Pashan and Transport Nagar-Nigdi. Each forecast is written down a day early and checked against the real reading afterwards.",
    ),
  ).toBeVisible();
});

test("for Pashan the page asks the three plain addresses it always asked, and /stations", async () => {
  render(<App />);
  await screen.findByText("Thursday 24 December, 4 in the afternoon");
  expect([...asked].sort()).toEqual(["/forecast", "/stations", "/stats", "/status"]);
});

test("the status line says in words how the job and the readings stand, and a screen reader is told", async () => {
  render(<App />);
  expect(await screen.findByRole("status")).toHaveTextContent(
    "Running, but the station's readings are late. Newest reading: Wednesday 16:00.",
  );
});

test("while the service has not answered, the page says that it is asking", () => {
  render(<App />);
  expect(screen.getByText("Asking the service.")).toBeVisible();
});

test("choosing Nigdi asks for Nigdi, changes the title and puts the station into the address", async () => {
  render(<App />);
  await screen.findByText("Thursday 24 December, 4 in the afternoon");
  await userEvent.click(screen.getByRole("radio", { name: "Transport Nagar-Nigdi" }));
  expect(await screen.findByText("No forecast is on file for the hours ahead.")).toBeVisible();
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
    "Transport Nagar-Nigdi, Pune: the air a day ahead",
  );
  expect(document.title).toBe("Transport Nagar-Nigdi, Pune: the air a day ahead");
  expect(window.location.search).toBe(`?sensor_id=${NIGDI}`);
  expect(asked).toEqual(
    expect.arrayContaining([`/status?sensor_id=${NIGDI}`, `/stats?sensor_id=${NIGDI}`, `/forecast?sensor_id=${NIGDI}`]),
  );
  expect(screen.queryByText("Thursday 24 December, 4 in the afternoon")).toBeNull(); // nothing of Pashan stays
});

test("going back to Pashan takes the station out of the address again", async () => {
  render(<App />);
  await screen.findByText("Thursday 24 December, 4 in the afternoon");
  await userEvent.click(screen.getByRole("radio", { name: "Transport Nagar-Nigdi" }));
  await screen.findByText("No forecast is on file for the hours ahead.");
  await userEvent.click(screen.getByRole("radio", { name: "Pashan" }));
  expect(await screen.findByText("Thursday 24 December, 4 in the afternoon")).toBeVisible();
  expect(window.location.search).toBe("");
});

test("a link with the station in its address opens Nigdi", async () => {
  window.history.replaceState(null, "", `/?sensor_id=${NIGDI}`);
  render(<App />);
  expect(await screen.findByText("No forecast is on file for the hours ahead.")).toBeVisible();
  expect(screen.getByRole("radio", { name: "Transport Nagar-Nigdi" })).toBeChecked();
  expect(asked).not.toContain("/forecast");
});

test("the stations are two radio buttons under the word Station, Pashan first", async () => {
  render(<App />);
  const group = screen.getByRole("group", { name: "Station" });
  const choices = within(group).getAllByRole("radio");
  expect(choices.map((choice) => choice.parentElement?.textContent)).toEqual(["Pashan", "Transport Nagar-Nigdi"]);
  expect(choices[0]).toBeChecked();
  await screen.findByText("Thursday 24 December, 4 in the afternoon");
});

test("a station that the service serves and the page does not know yet is listed under its official name", async () => {
  const service = savedService(asked);
  vi.stubGlobal("fetch", async (address: string) =>
    String(address).endsWith("/stations")
      ? new Response(
          JSON.stringify({
            default: 12238693,
            stations: [
              { sensor_id: 12238693, station: "Panchawati_Pashan, Pune - IITM", model_version: "v2", weather: null },
              { sensor_id: 12236443, station: "Mhada Colony, Pune - IITM", model_version: "v3", weather: null },
            ],
          }),
        )
      : service(address),
  );
  render(<App />);
  // the radio button itself is under its label, which is the button a reader sees
  expect(await screen.findByRole("radio", { name: "Mhada Colony, Pune - IITM" })).toBeInTheDocument();
  expect(screen.getByText("Mhada Colony, Pune - IITM")).toBeVisible();
  expect(screen.queryByRole("radio", { name: "Transport Nagar-Nigdi" })).toBeNull();
});

test("when the forecast does not arrive, the page says that the service did not answer", async () => {
  vi.stubGlobal("fetch", async () => new Response("no", { status: 503 }));
  render(<App />);
  expect(await screen.findByText("The service did not answer.")).toBeVisible();
});
