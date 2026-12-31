import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { savedCopy } from "./saved/copy";
import { madeUpNigdiHours, madeUpPoints, NIGDI, pashan, SILENT, savedService } from "./test-answers";

// The saved copy is the real one. It is wrapped only so that a test can see when its files are fetched,
// and can let a fetch fail.
vi.mock("./saved/copy", async (original) => {
  const real = await original<typeof import("./saved/copy")>();
  return { savedCopy: vi.fn(real.savedCopy) };
});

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
  // the answer leads with the number; the chart and the table under it show the same hour again
  const answer = screen.getByRole("region", { name: "The forecast" });
  expect(within(answer).getByText("48")).toBeVisible();
  expect(within(answer).getByText("That is “Satisfactory” on India's scale.")).toBeVisible();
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
  const line = await screen.findByText(
    "Running, but the station's readings are late. Newest reading: Wednesday 16:00.",
  );
  expect(line.closest('[role="status"]')).not.toBeNull();
  expect(line.closest("header")).not.toBeNull(); // it stands at the top of the page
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

// ---------------------------------------------------------------- the whole page, and what a visitor can do on it
const ready = () => screen.findByText("Thursday 24 December, 4 in the afternoon");
const answer = () => screen.getByRole("region", { name: "The forecast" });

test("under the answer the page has its four parts, each with one heading, and the credits", async () => {
  render(<App />);
  await ready();
  expect(screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent)).toEqual([
    "The next 16 hours",
    "How it has done so far",
    "Where it loses",
    "How it runs",
  ]);
  expect(screen.getByText(/^The readings came through OpenAQ\./)).toBeVisible();
  expect(screen.getByRole("contentinfo")).toHaveTextContent("Built by Vaibhav Panchal. A React project in TypeScript.");
});

test("MADE UP, one forecast on file: the title over the chart reads “The next hour”, and nothing is compared under the number", async () => {
  vi.stubGlobal("fetch", savedService(asked, { "/forecast": madeUpPoints(pashan.forecast, [47.8]) }));
  render(<App />);
  await screen.findByText("Thursday 24 December, 1 at night");
  expect(screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent)).toEqual([
    "The next hour",
    "How it has done so far",
    "Where it loses",
    "How it runs",
  ]);
  expect(within(answer()).getByText("48")).toBeVisible();
  expect(screen.queryByText(/forecasts on file/)).toBeNull(); // one forecast: nothing to compare it with
  // the chart tells a screen reader the same as its title, and the wrong plural is nowhere on the page
  expect(
    screen.getByRole("img", {
      name: "Forecast and range for the next hour. The table under the chart has every value.",
    }),
  ).toBeInTheDocument();
  const said = [...document.querySelectorAll("[aria-label]")].map((part) => part.getAttribute("aria-label"));
  expect(`${document.body.textContent} ${said.join(" ")}`).not.toMatch(/\b1 hours\b/);
});

test("moving along the chart picks another hour, and the answer above changes with it", async () => {
  render(<App />);
  await ready();
  const chart = screen.getByRole("slider", { name: "Hour of the forecast" });
  expect(chart).toHaveAttribute("aria-valuetext", "Thursday 16:00: around 48, between 36 and 68");
  fireEvent.change(chart, { target: { value: "0" } });
  expect(within(answer()).getByText("Thursday 24 December, 1 at night")).toBeVisible();
  expect(within(answer()).getByText("84")).toBeVisible();
  expect(within(answer()).getByText("That is “Moderate” on India's scale.")).toBeVisible();
  expect(chart).toHaveAttribute("aria-valuetext", "Thursday 01:00: around 84, between 63 and 119");
  expect(screen.queryByText("Thursday 24 December, 4 in the afternoon")).toBeNull();
});

test("the lowest and the highest forecast on file stand under the number, and stay when another hour is picked", async () => {
  render(<App />);
  await ready();
  const across = "Of the 16 forecasts on file, the lowest is 48 and the highest is 93.";
  expect(within(answer()).getByText(across)).toBeVisible();
  fireEvent.change(screen.getByRole("slider"), { target: { value: "0" } });
  expect(within(answer()).getByText("84")).toBeVisible(); // another hour, with another number
  expect(within(answer()).getByText(across)).toBeVisible();
  expect(screen.getAllByText(/forecasts on file, the lowest is/)).toHaveLength(1); // once on the page
});

// The chart is 720 wide as far as a pointer is concerned: at 0 lies the first hour, at 720 the last.
function chartUnderAPointer() {
  const chart = screen.getByRole("slider", { name: "Hour of the forecast" });
  vi.spyOn(chart, "getBoundingClientRect").mockReturnValue({ left: 0, width: 720 } as DOMRect);
  return chart;
}
const FIRST_HOUR = "Thursday 24 December, 1 at night";
const LAST_HOUR = "Thursday 24 December, 4 in the afternoon";
const hourShown = () => within(answer()).getByText(/^Thursday 24 December, /).textContent;

test("a mouse that only passes over the chart reads the hours under it, and leaves the hour from before behind", async () => {
  render(<App />);
  await ready();
  const chart = chartUnderAPointer();
  fireEvent.pointerEnter(chart, { pointerType: "mouse", clientX: 700 });
  fireEvent.pointerMove(chart, { pointerType: "mouse", clientX: 0 });
  expect(hourShown()).toBe(FIRST_HOUR); // while the mouse is on the chart, the answer above is that hour's
  fireEvent.pointerLeave(chart, { pointerType: "mouse", clientX: 0 });
  expect(hourShown()).toBe(LAST_HOUR);
  expect(chart).toHaveAttribute("aria-valuetext", "Thursday 16:00: around 48, between 36 and 68");
});

test("a click on the chart keeps the hour under it, also after the mouse has moved on and left", async () => {
  render(<App />);
  await ready();
  const chart = chartUnderAPointer();
  fireEvent.pointerEnter(chart, { pointerType: "mouse", clientX: 700 });
  fireEvent.pointerMove(chart, { pointerType: "mouse", clientX: 0 });
  fireEvent.pointerDown(chart, { pointerType: "mouse", clientX: 0, buttons: 1 });
  fireEvent.pointerUp(chart, { pointerType: "mouse", clientX: 0 });
  fireEvent.pointerMove(chart, { pointerType: "mouse", clientX: 360 });
  expect(hourShown()).not.toBe(FIRST_HOUR); // the mouse reads on
  fireEvent.pointerLeave(chart, { pointerType: "mouse", clientX: 360 });
  expect(hourShown()).toBe(FIRST_HOUR); // and the clicked hour is the one that stays
});

test("a touch on the chart that turns into a scroll picks no hour", async () => {
  render(<App />);
  await ready();
  const chart = chartUnderAPointer();
  fireEvent.pointerDown(chart, { pointerType: "touch", clientX: 0, buttons: 1 });
  fireEvent.pointerMove(chart, { pointerType: "touch", clientX: 10, buttons: 1 });
  fireEvent.pointerCancel(chart, { pointerType: "touch" }); // the browser has taken the touch for the scroll
  expect(hourShown()).toBe(LAST_HOUR);
});

test("under a finger the slider moves by its own arithmetic too: that is no choice, and a scroll still picks no hour", async () => {
  render(<App />);
  await ready();
  const chart = chartUnderAPointer();
  fireEvent.pointerDown(chart, { pointerType: "touch", clientX: 0, buttons: 1 });
  fireEvent.change(chart, { target: { value: "5" } }); // what a browser's own slider does under a touch
  fireEvent.pointerCancel(chart, { pointerType: "touch" });
  expect(hourShown()).toBe(LAST_HOUR);
  // and once the finger is gone, the keys choose as ever
  fireEvent.change(chart, { target: { value: "0" } });
  expect(hourShown()).toBe(FIRST_HOUR);
});

test("a tap on the chart, or a finger that is drawn along it and lifted, picks the hour under it", async () => {
  render(<App />);
  await ready();
  const chart = chartUnderAPointer();
  fireEvent.pointerDown(chart, { pointerType: "touch", clientX: 700, buttons: 1 });
  fireEvent.pointerMove(chart, { pointerType: "touch", clientX: 0, buttons: 1 });
  fireEvent.pointerUp(chart, { pointerType: "touch", clientX: 0 });
  fireEvent.pointerLeave(chart, { pointerType: "touch", clientX: 0 }); // a lifted finger leaves, as a browser tells it
  expect(hourShown()).toBe(FIRST_HOUR);
});

test("the keys choose an hour for good, also while the mouse rests on the chart", async () => {
  render(<App />);
  await ready();
  const chart = chartUnderAPointer();
  fireEvent.pointerEnter(chart, { pointerType: "mouse", clientX: 700 });
  fireEvent.change(chart, { target: { value: "0" } });
  fireEvent.pointerLeave(chart, { pointerType: "mouse", clientX: 700 });
  expect(hourShown()).toBe(FIRST_HOUR);
});

test("asking again keeps the picked hour and what is on the page, and then shows the new answers", async () => {
  render(<App />);
  await ready();
  fireEvent.change(screen.getByRole("slider"), { target: { value: "3" } });
  expect(within(answer()).getByText("Thursday 24 December, 4 at night")).toBeVisible();
  asked.length = 0;
  await userEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(within(answer()).getByText("Thursday 24 December, 4 at night")).toBeVisible(); // never "Asking the service."
  expect([...asked].sort()).toEqual(["/forecast", "/stats", "/status"]);
  // while the page asks, the line beside the button says so: with the new answers it says when they are from
  expect(await screen.findByText(/^Asked on Thursday 24 December at 00:54\./)).toBeVisible();
});

test("while the page asks again, a screen reader is told that it is busy, and nothing on the page is made paler", async () => {
  render(<App />);
  await ready();
  const main = screen.getByRole("main");
  // what the new answers will replace: the answer's sheet, the hours, the record and where it loses
  const renewed = answer().parentElement as HTMLElement;
  expect(renewed.parentElement).toBe(main);
  expect([...renewed.children].map((part) => part.getAttribute("aria-label") ?? part.querySelector("h2")?.id)).toEqual([
    "The forecast",
    "hours-title",
    "record-title",
    "loses-title",
  ]);
  expect(renewed).toHaveAttribute("aria-busy", "false");
  const later: ((reply: Response) => void)[] = [];
  vi.stubGlobal("fetch", () => new Promise<Response>((answer) => later.push(answer)));
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(renewed).toHaveAttribute("aria-busy", "true");
  // the text keeps its full strength: no class marks the page as asking, so no style can make it paler
  expect(main).not.toHaveAttribute("class");
  expect(renewed).not.toHaveAttribute("class");
  expect(within(answer()).getByText("48")).toBeVisible();
  for (const answerNow of later) answerNow(new Response("no", { status: 503 }));
  await screen.findByText("The service did not answer this time. The page still shows the last answers.");
  expect(renewed).toHaveAttribute("aria-busy", "false");
});

test("the line that says “Asking the service.” and its button are in no part that is marked as busy", async () => {
  // A screen reader may hold back what a busy part says until the part is no longer busy (WAI-ARIA 1.2,
  // aria-busy). So the line is outside the busy part, and so is the button that a visitor has just pressed.
  render(<App />);
  await ready();
  heldService();
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  const line = askedLine();
  expect(line.textContent).toBe("Asking the service.");
  expect(document.querySelectorAll('[aria-busy="true"]')).toHaveLength(1);
  expect(line.closest('[aria-busy="true"]')).toBeNull();
  expect(screen.getByRole("button", { name: "Ask again" }).closest('[aria-busy="true"]')).toBeNull();
  expect(screen.getByRole("main")).not.toHaveAttribute("aria-busy");
});

test("when no answer comes on asking again, the page keeps the last answers and says so", async () => {
  render(<App />);
  await ready();
  vi.stubGlobal("fetch", savedService(asked, SILENT));
  await userEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(
    await screen.findByText("The service did not answer this time. The page still shows the last answers."),
  ).toBeVisible();
  expect(within(answer()).getByText("48")).toBeVisible();
});

// ---------------------------------------------------------------- the sign while the page asks again
// New on 31 December 2026 (docs/decisions.md, 2026-12-31 (4)): the line beside “Ask again” says so.
const NONE_CAME = "The service did not answer this time. The page still shows the last answers.";

/** The line beside “Ask again”: what the page says about its asking. */
const askedLine = () => screen.getByRole("button", { name: "Ask again" }).previousElementSibling as HTMLElement;

/** The service with its answers held back, until the test lets them come or lets them fail. */
function heldService() {
  const held: { come: () => void; fail: () => void }[] = [];
  const real = savedService(asked);
  vi.stubGlobal(
    "fetch",
    (address: string) =>
      new Promise<Response>((answer, refuse) =>
        held.push({ come: () => void real(address).then(answer), fail: () => refuse(new TypeError("no answer")) }),
      ),
  );
  return {
    answers: () => {
      for (const one of held.splice(0)) one.come();
    },
    fails: () => {
      for (const one of held.splice(0)) one.fail();
    },
  };
}

test("while the page asks again, the line beside “Ask again” says “Asking the service.”, until the answers come", async () => {
  render(<App />);
  await ready();
  expect(askedLine()).toHaveTextContent(/^Asked on Thursday 24 December at 00:54\./);
  expect(askedLine()).toHaveAttribute("role", "status");
  const service = heldService();
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(askedLine().textContent).toBe("Asking the service.");
  // the words stand in this one place: the answer's sheet keeps its answer, and the button keeps its name
  expect(screen.getAllByText("Asking the service.")).toHaveLength(1);
  expect(within(answer()).getByText("48")).toBeVisible();
  expect(screen.queryByText(/^Asked on /)).toBeNull();
  service.answers();
  expect(await screen.findByText(/^Asked on Thursday 24 December at 00:54\./)).toBe(askedLine());
  expect(screen.queryByText("Asking the service.")).toBeNull();
});

test("these are the words of the first asking, in a new place: the sheet says them first, the line when asked again", async () => {
  const first = heldService();
  render(<App />);
  expect(within(answer()).getByText("Asking the service.")).toBeVisible(); // the first asking: in the answer's sheet
  expect(screen.queryByRole("button", { name: "Ask again" })).toBeNull();
  first.answers();
  await ready();
  expect(screen.queryByText("Asking the service.")).toBeNull();
  heldService();
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(askedLine().textContent).toBe("Asking the service."); // asked again: beside the button
  expect(within(answer()).queryByText("Asking the service.")).toBeNull();
});

test("when no answer comes, the line says that in place of “Asking the service.”, and a new press asks again", async () => {
  render(<App />);
  await ready();
  const silent = heldService();
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(askedLine().textContent).toBe("Asking the service.");
  silent.fails();
  expect(await screen.findByText(NONE_CAME)).toBe(askedLine());
  // asked once more: the line says again that the page is asking, and then when the answers are from
  const service = heldService();
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(askedLine().textContent).toBe("Asking the service.");
  expect(screen.queryByText(NONE_CAME)).toBeNull();
  service.answers();
  expect(await screen.findByText(/^Asked on Thursday 24 December at 00:54\./)).toBe(askedLine());
  expect(screen.queryByText(NONE_CAME)).toBeNull();
});

test("a screen reader is told once that the page asks again, and once more what follows: the line changes twice in all", async () => {
  render(<App />);
  await ready();
  const line = askedLine();
  expect(line.closest('[aria-live="off"]')).toBeNull(); // it is announced: a status, and nothing silences it
  const said: string[] = [];
  const listener = new MutationObserver(() => said.push(line.textContent ?? ""));
  listener.observe(line, { childList: true, characterData: true, subtree: true });
  vi.useFakeTimers();
  const service = heldService();
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(20000); // twenty seconds of asking: no count, nothing said a second time
  });
  expect(said).toEqual(["Asking the service."]);
  service.answers();
  await act(async () => {
    await vi.advanceTimersByTimeAsync(100);
  });
  listener.disconnect();
  vi.useRealTimers();
  expect(said).toHaveLength(2);
  expect(said[1]).toMatch(/^Asked on Thursday 24 December at 00:54\./);
});

test("asking again goes on for 75 seconds at most: until then the line says that the page is asking, and the answer stays", async () => {
  render(<App />);
  await ready();
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    (_address: string, options: { signal: AbortSignal }) =>
      new Promise<Response>((_answer, fail) => {
        options.signal.addEventListener("abort", () => fail(new DOMException("given up", "AbortError")));
      }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(74000);
  });
  expect(askedLine().textContent).toBe("Asking the service.");
  expect(within(answer()).getByText("48")).toBeVisible(); // the sheet never says that the service is waking
  expect(screen.queryByText("Waking the service.")).toBeNull();
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1500);
  });
  expect(askedLine().textContent).toBe(NONE_CAME);
  vi.useRealTimers();
});

test("while it says “Asking the service.” the line keeps the room the longer line had, so that the button does not move", async () => {
  render(<App />);
  await ready();
  const line = askedLine();
  expect([line.style.minWidth, line.style.minHeight]).toEqual(["", ""]);
  vi.spyOn(line, "getBoundingClientRect").mockReturnValue({ width: 412.5, height: 43 } as DOMRect);
  const service = heldService();
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(line.textContent).toBe("Asking the service.");
  expect([line.style.minWidth, line.style.minHeight]).toEqual(["min(412.5px, 100%)", "43px"]);
  service.answers();
  await screen.findByText(/^Asked on /);
  expect(askedLine()).toBe(line);
  expect([line.style.minWidth, line.style.minHeight]).toEqual(["", ""]); // the new line takes the room it needs
});

test("in the saved copy the button is “Try the live service”: it asks from the start, and the answer's sheet says so", async () => {
  window.history.replaceState(null, "", "/?saved");
  render(<App />);
  await screen.findByText("This is a saved copy from Thursday 24 December, 00:54. It is not live.");
  expect(screen.getByText("These answers are from Thursday 24 December at 00:54.")).toHaveAttribute("role", "status");
  expect(screen.queryByRole("button", { name: "Ask again" })).toBeNull();
  const service = heldService();
  fireEvent.click(screen.getAllByRole("button", { name: "Try the live service" })[1] as HTMLElement);
  // the copy leaves the page: the words are on the page once, in the answer's sheet, as at a first asking
  expect(screen.getAllByText("Asking the service.")).toHaveLength(1);
  expect(within(answer()).getByText("Asking the service.")).toBeVisible();
  expect(screen.queryByText(/^These answers are from/)).toBeNull();
  service.answers();
  await ready();
  expect(askedLine()).toHaveTextContent(/^Asked on Thursday 24 December at 00:54\./);
});

test("no answer at the first asking: the page says so, and offers to try again or to show a saved copy", async () => {
  vi.stubGlobal("fetch", savedService(asked, SILENT));
  render(<App />);
  expect(await screen.findByText("The service did not answer.")).toBeVisible();
  expect(
    screen.getByText(
      "It may be starting, or this device may be offline. You can try again, or look at a saved copy of its answers.",
    ),
  ).toBeVisible();
  expect(screen.queryByRole("heading", { level: 2 })).toBeNull(); // no part is drawn from answers that never came
  vi.stubGlobal("fetch", savedService(asked));
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await ready()).toBeVisible();
  expect(screen.queryByText("The service did not answer.")).toBeNull();
});

test("for another station than Pashan no saved copy is offered, and the page says whose the copy is", async () => {
  window.history.replaceState(null, "", `/?sensor_id=${NIGDI}`);
  const silent = {
    [`/status?sensor_id=${NIGDI}`]: null,
    [`/stats?sensor_id=${NIGDI}`]: null,
    [`/forecast?sensor_id=${NIGDI}`]: null,
  };
  vi.stubGlobal("fetch", savedService(asked, silent));
  render(<App />);
  expect(
    await screen.findByText(
      "It may be starting, or this device may be offline. You can try again. The saved copy is of Pashan.",
    ),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: "Try again" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Show a saved copy" })).toBeNull();
});

test("the saved copy says at the top that it is not live, and the way back to the live service works", async () => {
  vi.stubGlobal("fetch", savedService(asked, SILENT));
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Show a saved copy" }));
  expect(
    await screen.findByText("This is a saved copy from Thursday 24 December, 00:54. It is not live."),
  ).toBeVisible();
  expect(within(answer()).getByText("48")).toBeVisible();
  // the saved copy's own forecasts give the sentence under the number, and its own record the one over the bars
  expect(
    within(answer()).getByText("Of the 16 forecasts on file, the lowest is 48 and the highest is 93."),
  ).toBeVisible();
  expect(
    within(answer()).getByText(
      "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same as now” with 15.7, and 75 readings in 100 fell inside the range, fewer than the aim of 80.",
    ),
  ).toBeVisible();
  expect(screen.getByText("These answers are from Thursday 24 December at 00:54.")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Ask again" })).toBeNull();
  vi.stubGlobal("fetch", savedService(asked));
  await userEvent.click(screen.getAllByRole("button", { name: "Try the live service" })[0] as HTMLElement);
  expect(await screen.findByRole("button", { name: "Ask again" })).toBeVisible();
  expect(screen.queryByText(/This is a saved copy/)).toBeNull();
});

test("a pressed button that leaves the page takes the keyboard to the answer's sheet: the three that do", async () => {
  vi.stubGlobal("fetch", savedService(asked, SILENT));
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Show a saved copy" }));
  await screen.findByText("This is a saved copy from Thursday 24 December, 00:54. It is not live.");
  expect(answer()).toHaveFocus(); // the button is gone, and the focus is on the sheet that changed

  // "Try the live service" stands twice in a saved copy: at the top, and under "How it runs"
  for (const which of [0, 1]) {
    await userEvent.click(screen.getAllByRole("button", { name: "Try the live service" })[which] as HTMLElement);
    expect(answer()).toHaveFocus();
    await userEvent.click(await screen.findByRole("button", { name: "Show a saved copy" }));
    await screen.findByText("This is a saved copy from Thursday 24 December, 00:54. It is not live.");
  }

  await userEvent.click(screen.getAllByRole("button", { name: "Try the live service" })[0] as HTMLElement);
  await userEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(answer()).toHaveFocus();
  expect(await screen.findByText("The service did not answer.")).toBeVisible(); // it still does not answer
  expect(answer()).toHaveFocus();
});

test("the same while the service wakes: after “Show a saved copy” the focus is on the answer's sheet", async () => {
  await threeSecondsIn();
  await userEvent.click(screen.getByRole("button", { name: "Show a saved copy" }));
  expect(answer()).toHaveFocus();
});

test("“Ask again” stays on the page, and so the focus stays on it", async () => {
  render(<App />);
  await ready();
  const again = screen.getByRole("button", { name: "Ask again" });
  await userEvent.click(again);
  expect(again).toHaveFocus();
  expect(answer()).not.toHaveFocus();
});

test("the answer's sheet can take the focus, and the Tab key never stops on it", async () => {
  render(<App />);
  await ready();
  expect(answer()).toHaveAttribute("tabindex", "-1");
});

test("?saved in the address opens the saved copy straight away, and the service is not asked for answers", async () => {
  window.history.replaceState(null, "", "/?saved");
  render(<App />);
  expect(
    await screen.findByText("This is a saved copy from Thursday 24 December, 00:54. It is not live."),
  ).toBeVisible();
  expect(asked.filter((path) => path !== "/stations")).toEqual([]);
});

test("“Try the live service” takes ?saved out of the address, so that a reload opens the live page", async () => {
  window.history.replaceState(null, "", "/?saved");
  render(<App />);
  await screen.findByText("This is a saved copy from Thursday 24 December, 00:54. It is not live.");
  expect(window.location.search).toBe("?saved");
  await userEvent.click(screen.getAllByRole("button", { name: "Try the live service" })[0] as HTMLElement);
  expect(await screen.findByRole("button", { name: "Ask again" })).toBeVisible();
  expect(window.location.search).toBe("");
});

test("a station that stood in the address beside ?saved stays there, and the live page is that station's", async () => {
  window.history.replaceState(null, "", `/?saved&sensor_id=${NIGDI}`);
  render(<App />);
  await screen.findByText("This is a saved copy from Thursday 24 December, 00:54. It is not live.");
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Pashan, Pune: the air a day ahead");
  // the second button, under "How it runs", does the same as the one at the top
  await userEvent.click(screen.getAllByRole("button", { name: "Try the live service" })[1] as HTMLElement);
  expect(await screen.findByText("No forecast is on file for the hours ahead.")).toBeVisible();
  expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
    "Transport Nagar-Nigdi, Pune: the air a day ahead",
  );
  expect(window.location.search).toBe(`?sensor_id=${NIGDI}`);
});

test("a slow answer: after three seconds the page says that the service is waking, and counts", async () => {
  vi.useFakeTimers();
  const later: ((reply: Response) => void)[] = [];
  vi.stubGlobal("fetch", () => new Promise<Response>((answer) => later.push(answer)));
  render(<App />);
  expect(screen.getByText("Asking the service.")).toBeVisible();
  await act(async () => {
    await vi.advanceTimersByTimeAsync(3000);
  });
  expect(screen.getByText("Waking the service.")).toBeVisible();
  const sentence = screen.getByText(/^It sleeps when nobody has asked for a while/);
  expect(sentence).toBeVisible();
  expect(sentence).toHaveTextContent(
    /^It sleeps when nobody has asked for a while, and takes about 20 seconds to start\. 3 s so far\.$/,
  );
  await act(async () => {
    await vi.advanceTimersByTimeAsync(4000);
  });
  expect(sentence).toHaveTextContent(/ 7 s so far\.$/);
  vi.useRealTimers();
});

test("a screen reader is told once that the service is waking, and is not read the count every second", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", () => new Promise<Response>(() => {}));
  render(<App />);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(3000);
  });
  // what is announced: the status with its two sentences. The count is in it for the eye, and marked as silent.
  const status = screen.getByText("Waking the service.").closest('[role="status"]') as HTMLElement;
  const count = within(status).getByText("3 s so far.");
  expect(count).toHaveAttribute("aria-live", "off");
  const announced = () =>
    [...status.querySelectorAll("p")].map((p) =>
      [...p.childNodes]
        .filter((n) => n.nodeType === 3)
        .map((n) => n.textContent)
        .join(""),
    );
  const atThree = announced();
  expect(atThree).toEqual([
    "Waking the service.",
    "It sleeps when nobody has asked for a while, and takes about 20 seconds to start. ",
  ]);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(20000);
  });
  expect(within(status).getByText("23 s so far.")).toHaveAttribute("aria-live", "off"); // the count went on
  expect(announced()).toEqual(atThree); // and nothing that is announced has changed
  vi.useRealTimers();
});

/** A service that takes its time: the page is three seconds into its wait, and the clock is real again. */
async function threeSecondsIn() {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", () => new Promise<Response>(() => {}));
  render(<App />);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(2000);
  });
  const early = screen.queryByRole("button", { name: "Show a saved copy" });
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1000);
  });
  vi.useRealTimers();
  return { early };
}

test("while the service wakes, from the third second on, the page offers its saved copy, and a press opens it", async () => {
  const { early } = await threeSecondsIn();
  expect(early).toBeNull(); // not in the first two seconds: an answer that comes in time is not interrupted
  expect(screen.getByText("Waking the service.")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull(); // the page is still trying
  await userEvent.click(screen.getByRole("button", { name: "Show a saved copy" }));
  expect(
    await screen.findByText("This is a saved copy from Thursday 24 December, 00:54. It is not live."),
  ).toBeVisible();
  expect(within(screen.getByRole("region", { name: "The forecast" })).getByText("48")).toBeVisible();
  expect(screen.queryByText("Waking the service.")).toBeNull();
});

test("the saved copy's files are fetched as soon as its button is on the page, and not at the press", async () => {
  vi.stubGlobal("fetch", savedService(asked, SILENT));
  render(<App />);
  await screen.findByRole("button", { name: "Show a saved copy" });
  expect(savedCopy).toHaveBeenCalledTimes(1); // fetched, and nobody has pressed anything
  expect(screen.queryByText(/This is a saved copy/)).toBeNull(); // and not shown
});

test("the same while the service wakes: the files are fetched in the third second, with the button", async () => {
  const { early } = await threeSecondsIn();
  expect(early).toBeNull();
  expect(screen.getByRole("button", { name: "Show a saved copy" })).toBeVisible();
  expect(savedCopy).toHaveBeenCalledTimes(1);
});

test("a visit that gets its answers in time never fetches the saved copy", async () => {
  render(<App />);
  await ready();
  expect(savedCopy).not.toHaveBeenCalled();
});

test("if the saved copy's files cannot be fetched, the press is not lost: the button is there to be pressed again", async () => {
  vi.stubGlobal("fetch", savedService(asked, SILENT));
  vi.mocked(savedCopy)
    .mockRejectedValueOnce(new TypeError("no connection")) // when the button appears
    .mockRejectedValueOnce(new TypeError("no connection")); // and at the press
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Show a saved copy" }));
  // the page is where it was: it says that the service did not answer, and offers both ways on
  expect(await screen.findByRole("button", { name: "Show a saved copy" })).toBeVisible();
  expect(screen.getByText("The service did not answer.")).toBeVisible();
  expect(screen.queryByText(/This is a saved copy/)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Show a saved copy" })); // the connection is back
  expect(
    await screen.findByText("This is a saved copy from Thursday 24 December, 00:54. It is not live."),
  ).toBeVisible();
});

test("for another station than Pashan the wait offers no saved copy: the copy is Pashan's", async () => {
  window.history.replaceState(null, "", `/?sensor_id=${NIGDI}`);
  await threeSecondsIn();
  expect(screen.getByText("Waking the service.")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Show a saved copy" })).toBeNull();
  expect(savedCopy).not.toHaveBeenCalled(); // and nothing is fetched for a button that is not there
});

test("a service that never answers is given up on after 75 seconds", async () => {
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    (_address: string, options: { signal: AbortSignal }) =>
      new Promise<Response>((_answer, fail) => {
        options.signal.addEventListener("abort", () => fail(new DOMException("given up", "AbortError")));
      }),
  );
  render(<App />);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(74000);
  });
  expect(screen.getByText("Waking the service.")).toBeVisible();
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1500);
  });
  expect(screen.getByText("The service did not answer.")).toBeVisible();
  vi.useRealTimers();
});

test("a station that the service refuses is told apart from no answer", async () => {
  window.history.replaceState(null, "", `/?sensor_id=${NIGDI}`);
  const refuses = {
    "/stations": null,
    [`/status?sensor_id=${NIGDI}`]: 404,
    [`/stats?sensor_id=${NIGDI}`]: 404,
    [`/forecast?sensor_id=${NIGDI}`]: 404,
  };
  vi.stubGlobal("fetch", savedService(asked, refuses));
  render(<App />);
  expect(await screen.findByText("The service has no forecast for this station.")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
});

test("a station with one model size gets 'This station's forecast', with the picked hour as its example", async () => {
  window.history.replaceState(null, "", `/?sensor_id=${NIGDI}`);
  const made = madeUpNigdiHours([5]);
  vi.stubGlobal("fetch", savedService(asked, { [`/forecast?sensor_id=${NIGDI}`]: made.forecast }));
  render(<App />);
  await ready();
  expect(screen.getByText("This station's forecast")).toBeInTheDocument();
  expect(screen.getByText(/For this hour's forecast of 48 it runs from 36 to 68\./)).toBeInTheDocument();
  expect(
    screen.getByText(
      /^No forecast for 1 of these hours: Thursday 06:00\. The chart leaves it empty\. For that hour, one of the readings/,
    ),
  ).toBeVisible();
  fireEvent.change(screen.getByRole("slider"), { target: { value: "0" } });
  expect(screen.getByText(/For this hour's forecast of 84 it runs from 63 to 119\./)).toBeInTheDocument();
});

test("for Pashan there is no part about one station's forecast, and its own sentence about the winter weeks", async () => {
  render(<App />);
  await ready();
  expect(screen.queryByText("This station's forecast")).toBeNull();
  expect(screen.getByText(/In the test it lost to “same as now” in the winter weeks/)).toBeVisible();
});

test("every link leads to the service, to the repository on GitHub, or to a licence packed in with the page", async () => {
  render(<App />);
  await ready();
  const links = screen.getAllByRole("link").map((link) => link.getAttribute("href") ?? "");
  expect(links.length).toBeGreaterThanOrEqual(12);
  const allowed = [
    /^https:\/\/pune-aqi-api\.onrender\.com\/(docs|forecast|stats|status)$/,
    /^https:\/\/github\.com\/vaibhavpanchal9\/pune-aqi(#[a-z-]+|\/blob\/main\/docs\/[a-z_]+\.md)?$/,
    /^\.\/licences\/OFL-(Hind|Newsreader)\.txt$/,
  ];
  expect(links.filter((href) => !allowed.some((pattern) => pattern.test(href)))).toEqual([]);
  // the three documents are read in the repository: after the switch, the page's address will not serve docs/
  for (const name of ["decisions", "api", "runbook"]) {
    expect(links).toContain(`https://github.com/vaibhavpanchal9/pune-aqi/blob/main/docs/${name}.md`);
  }
  expect(links.filter((href) => href.endsWith(".md") && !href.startsWith("https://github.com/"))).toEqual([]);
});

test("the links to the service's answers are the chosen station's", async () => {
  window.history.replaceState(null, "", `/?sensor_id=${NIGDI}`);
  render(<App />);
  await screen.findByText("No forecast is on file for the hours ahead.");
  expect(screen.getByRole("link", { name: "/forecast" })).toHaveAttribute(
    "href",
    `https://pune-aqi-api.onrender.com/forecast?sensor_id=${NIGDI}`,
  );
  expect(screen.queryByRole("slider")).toBeNull(); // no hour ahead: no chart
});
