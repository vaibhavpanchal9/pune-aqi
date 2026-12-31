// The parts of the page under the answer, each fed with the real answers of 24 December 2026 or with a
// made-up state that says so.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import type { ForecastRow } from "../api/types";
import { Timeline } from "../explain/Timeline";
import { madeUpChecked, madeUpNigdiHours, madeUpPoints, NIGDI, nigdi, PASHAN, pashan } from "../test-answers";
import { Credits } from "./Credits/Credits";
import { Hours } from "./Hours/Hours";
import { Loses } from "./Loses/Loses";
import { Record } from "./Record/Record";
import { Runs } from "./Runs/Runs";

const rows = pashan.forecast.forecasts;
const last = rows.at(-1) as ForecastRow;
const nothing = () => {};

// ---------------------------------------------------------------- the hours ahead
test("the hours ahead: how many there are, how to read the chart, and the chart with the levels named at its side", () => {
  render(<Hours forecast={pashan.forecast} oneTier={false} picked={15} onPick={nothing} />);
  expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("The next 16 hours");
  expect(
    screen.getByText(
      "The line is the forecast. The shaded range should hold the real reading eight times in ten. Move along the chart, or use the arrow keys, to read another hour. The sky above turns hazier as the forecast rises.",
    ),
  ).toBeVisible();
  const chart = screen.getByRole("img", {
    name: "Forecast and range for the next 16 hours. The table under the chart has every value.",
  });
  for (const words of ["Good", "Satisfactory", "Moderate", "Poor", "night", "µg/m³", "Thu 24 Dec, 16:00", "48"]) {
    expect(within(chart).getByText(words)).toBeInTheDocument();
  }
  expect(screen.queryByText(/^No forecast for/)).toBeNull();
});

test("the same hours as a table that folds away: one row for each hour, with when it was written and by which model", () => {
  render(<Hours forecast={pashan.forecast} oneTier={false} picked={15} onPick={nothing} />);
  expect(screen.getByText("Show these hours as a table")).toBeVisible();
  const [head, ...body] = screen.getAllByRole("row", { hidden: true });
  expect(head).toHaveTextContent("HourForecastLowHighWritten downMade by");
  expect(body).toHaveLength(16);
  expect(body[0]).toHaveTextContent("Thu 24 Dec, 01:008463119Wed 23 Dec, 04:31the main model");
  expect(body[15]).toHaveTextContent("Thu 24 Dec, 16:00483668Wed 23 Dec, 19:31the main model");
});

test("MADE UP, one forecast on file for the hour that comes next: the title over the chart is “The next hour”", () => {
  const one = madeUpPoints(pashan.forecast, [47.8]);
  const { unmount } = render(<Hours forecast={one} oneTier={false} picked={0} onPick={nothing} />);
  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("The next hour");
  // the chart says the same to a screen reader, in its own words
  expect(
    screen.getByRole("img", {
      name: "Forecast and range for the next hour. The table under the chart has every value.",
    }),
  ).toBeInTheDocument();
  expect(screen.queryByText(/^No forecast for/)).toBeNull();
  expect(screen.getAllByRole("row", { hidden: true }).slice(1)).toHaveLength(1); // the table has that one hour
  unmount();
  // two forecasts keep their number
  render(<Hours forecast={madeUpPoints(pashan.forecast, [47.8, 55.7])} oneTier={false} picked={1} onPick={nothing} />);
  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("The next 2 hours");
  expect(
    screen.getByRole("img", {
      name: "Forecast and range for the next 2 hours. The table under the chart has every value.",
    }),
  ).toBeInTheDocument();
});

test("one forecast on file among hours that have none: the title was right, and is as it was", () => {
  // the last hour alone: fifteen hours before it have no forecast
  const last = { ...pashan.forecast, forecasts: rows.slice(-1) };
  render(<Hours forecast={last} oneTier={false} picked={0} onPick={nothing} />);
  expect(screen.getByRole("heading", { level: 2 }).textContent).toBe("1 of the next 16 hours has a forecast");
  expect(
    screen.getByRole("img", {
      name: "Forecast and range for 1 of the next 16 hours. The table under the chart has every value.",
    }),
  ).toBeInTheDocument();
  expect(screen.getByText(/^No forecast for 15 of these hours: /)).toBeVisible();
});

test("hours without a forecast are named over the chart, and stand in the table as 'no forecast'", () => {
  const holes = { ...pashan.forecast, forecasts: rows.filter((_, at) => ![3, 7, 8, 9].includes(at)) };
  render(<Hours forecast={holes} oneTier={false} picked={11} onPick={nothing} />);
  expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("12 of the next 16 hours have a forecast");
  expect(
    screen.getByText(
      "No forecast for 4 of these hours: Thursday 04:00 and Thursday 08:00 to Thursday 10:00. The chart leaves them empty. For them the readings the forecast starts from were missing.",
    ),
  ).toBeVisible();
  const body = screen.getAllByRole("row", { hidden: true }).slice(1);
  expect(body).toHaveLength(16);
  expect(body.filter((row) => row.textContent?.endsWith("no forecast"))).toHaveLength(4);
  expect(body[3]).toHaveTextContent("Thu 24 Dec, 04:00no forecast");
});

test("with no hour ahead the part is not drawn at all", () => {
  const { container } = render(<Hours forecast={nigdi.forecast} oneTier={true} picked={-1} onPick={nothing} />);
  expect(container).toBeEmptyDOMElement();
});

// ---------------------------------------------------------------- the record
test("the record: live and in the test, side by side, with the old page's sentences around them", () => {
  render(<Record stats={pashan.stats} sensorId={PASHAN} row={last} horizonHours={24} />);
  expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("How it has done so far");
  expect(
    screen.getByText(
      "Since 13 November, 606 forecasts of the main model have been checked against the reading that arrived a day later. None was changed after it was written.",
    ),
  ).toBeVisible();
  expect(screen.getByText("“same as now”: the reading from 24 hours earlier, repeated")).toBeVisible();
  expect(screen.getAllByText("Live, since 13 November")).toHaveLength(2); // once over the misses, once over the range
  expect(screen.getAllByText("In the test")).toHaveLength(2);
  expect(screen.getAllByText("over all 5,532 scored hours")).toHaveLength(2);
  // "this model" also stands in the key over the bars; a bar is the one with its number beside it
  const bars = screen.getAllByText("this model").map((who) => who.parentElement?.textContent ?? "");
  expect(bars.filter((words) => /^this model[\d.]+$/.test(words))).toEqual(["this model14.8", "this model8.6"]);
  expect(screen.getAllByText("same as now").map((who) => who.parentElement?.textContent)).toEqual([
    "same as now15.7",
    "same as now9.3",
  ]);
  expect(screen.getAllByText("75 in 100")).toHaveLength(2); // at the meter, and in the table of the model's sizes
  expect(
    screen.getByText(/^The live miss is larger than the test's because these are weeks of dirty winter air\./),
  ).toBeVisible();
  expect(screen.getByText("In the last seven days a forecast was on file for 168 of 168 hours.")).toBeVisible();
  expect(screen.getByText(/^One thing is not repaired yet\./)).toBeVisible();
  expect(screen.queryByText(/^This record is short/)).toBeNull();
});

test("the same record for each size of the model folds away: three rows for Pashan", () => {
  render(<Record stats={pashan.stats} sensorId={PASHAN} row={last} horizonHours={24} />);
  expect(screen.getByText("The same record for each size of the model")).toBeVisible();
  const [head, ...body] = screen.getAllByRole("row", { hidden: true });
  expect(head).toHaveTextContent("ModelHours checkedAverage miss“Same as now”Inside the range");
  expect(body.map((row) => row.textContent)).toEqual([
    "the “day” model13111.411.587 in 100",
    "the main model60614.815.775 in 100",
    "the “short” model8316.219.681 in 100",
  ]);
});

test("a size of the model with fewer than 24 checked hours shows how many, and no number of its record", () => {
  render(<Record stats={madeUpChecked(pashan.stats, 5)} sensorId={PASHAN} row={last} horizonHours={24} />);
  const body = screen.getAllByRole("row", { hidden: true }).slice(1);
  expect(body[0]?.textContent).toBe("the main model5");
  expect(
    screen.getByText(
      "5 forecasts of the main model have been checked so far. The record is shown when 24 are checked.",
    ),
  ).toBeVisible();
  expect(screen.queryByText(/^Live, since/)).toBeNull();
  expect(screen.getAllByText("In the test")).toHaveLength(2);
});

test("a record over fewer than seven days of hours is called short", () => {
  render(<Record stats={madeUpChecked(nigdi.stats, 30)} sensorId={NIGDI} row={null} horizonHours={24} />);
  expect(
    screen.getByText(
      "This record is short: fewer than seven days of hours. A few bad hours can move these numbers a lot.",
    ),
  ).toBeVisible();
  expect(screen.getAllByText("Live, since 25 December")).toHaveLength(2);
});

test("Nigdi with nothing checked: the sentence that says so, the test's numbers, what the rule judged, its own note", () => {
  render(<Record stats={nigdi.stats} sensorId={NIGDI} row={null} horizonHours={24} />);
  expect(screen.getByText(/^No forecast for this station has been checked yet\./)).toBeVisible();
  expect(
    screen.getByText(
      "The rule that let this station in judged the mean of the six test windows: 15.1 against 17.4 for “same as now”.",
    ),
  ).toBeVisible();
  expect(
    screen.getByText("As the mean of the six windows the range held 76 in 100. In its worst window: 71 in 100."),
  ).toBeVisible();
  expect(
    screen.getByText(/This live record starts in winter, when the air is dirtier and the misses are larger\.$/),
  ).toBeVisible();
  expect(screen.queryByText(/^The live miss is larger/)).toBeNull();
  expect(screen.queryByText("The same record for each size of the model")).toBeNull(); // no size has a checked hour
  expect(screen.queryByText("Written, then checked")).toBeNull(); // no hour ahead: no forecast to follow
});

test("when the record did not arrive, the part says so and shows nothing else", () => {
  render(<Record stats={null} sensorId={PASHAN} row={last} horizonHours={24} />);
  expect(
    screen.getByText("The record did not arrive this time, so it is not shown. The forecast above is live."),
  ).toBeVisible();
  expect(screen.queryByText("Average miss, in µg/m³")).toBeNull();
});

// ---------------------------------------------------------------- written, then checked
test("'written, then checked' gives the four points of a forecast's life, with the times of the picked hour", () => {
  render(<Timeline row={last} horizonHours={24} />);
  expect(screen.getByRole("heading", { level: 3 })).toHaveTextContent("Written, then checked");
  expect(screen.getAllByRole("listitem").map((point) => point.textContent)).toEqual([
    "The reading it starts fromWed 23 Dec, 16:00",
    "Written downWed 23 Dec, 19:31",
    "The hour it is forThu 24 Dec, 16:00",
    "Checked when the reading for that hour arrives",
  ]);
});

test("it shows times only: no forecast, no range and no measured value, for any hour", () => {
  for (const row of rows) {
    const { container, unmount } = render(<Timeline row={row} horizonHours={24} />);
    const words = container.textContent ?? "";
    // take the three times away, and no digit may be left
    const rest = words.replaceAll(/[A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2}, \d\d:\d\d/g, "");
    expect(words.match(/[A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2}, \d\d:\d\d/g)).toHaveLength(3);
    expect(rest).not.toMatch(/\d/);
    expect(words).not.toContain("µg");
    unmount();
  }
});

// ---------------------------------------------------------------- where it loses
test("where it loses, for Pashan: what the model does not know, its own sentence with a link, and two parts that fold away", () => {
  render(<Loses sensorId={PASHAN} stationName="Pashan" stats={pashan.stats} row={last} />);
  expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("Where it loses");
  expect(
    screen.getByText(
      /^The model knows two things: this station's own past readings, and the clock\. It has no weather\./,
    ),
  ).toBeVisible();
  expect(screen.getByRole("link", { name: "The README shows where, with the numbers." })).toHaveAttribute(
    "href",
    "https://github.com/vaibhavpanchal9/pune-aqi#readme",
  );
  expect(screen.getByText("So the weather is not used.", { selector: "summary" })).toBeVisible();
  expect(screen.getByText("One passed: Transport Nagar-Nigdi.", { selector: "summary" })).toBeVisible();
  expect(screen.getByText(/^Weather was tried in December 2026\./)).toBeInTheDocument();
  expect(
    screen.getByRole("link", {
      name: "The README lists all eight with their numbers and the reason for each.",
      hidden: true,
    }),
  ).toHaveAttribute("href", "https://github.com/vaibhavpanchal9/pune-aqi#eight-more-stations");
  expect(screen.queryByText("This station's forecast")).toBeNull();
});

test("where it loses, for Nigdi: its own windows, and 'This station's forecast' with its six paragraphs", () => {
  const made = madeUpNigdiHours();
  render(
    <Loses
      sensorId={NIGDI}
      stationName="Transport Nagar-Nigdi"
      stats={nigdi.stats}
      row={made.forecast.forecasts.at(-1) ?? null}
    />,
  );
  expect(
    screen.getByText(/^In the test it lost to “same as now” in the winter window: 14\.8 against 14\.2\./),
  ).toBeVisible();
  expect(screen.queryByText(/in the winter weeks/)).toBeNull();
  expect(screen.getByText("This station's forecast", { selector: "summary" })).toBeVisible();
  for (const start of [
    "Transport Nagar-Nigdi has the same recipe as Pashan, fitted to its own readings: 5,462 hours from 1 March 2025 to 11 November 2026.",
    "In the test, over all 2,863 scored hours, its average miss was 11.3 against 13.1",
    "It gets a forecast only when the readings it needs exist.",
    "Its range is wide, and wider above the forecast than below. For this hour's forecast of 48 it runs from 36 to 68. The range is cut from the model's misses",
    "This range has never been checked.",
    "Its live record starts on 23 December 2026.",
  ]) {
    expect(
      screen.getByText((_, node) => node?.tagName === "P" && (node.textContent ?? "").startsWith(start)),
    ).toBeInTheDocument();
  }
});

test("with no hour ahead, 'This station's forecast' has no example of the range, and its sentence still reads", () => {
  render(<Loses sensorId={NIGDI} stationName="Transport Nagar-Nigdi" stats={nigdi.stats} row={null} />);
  expect(screen.queryByText(/For this hour's forecast of/)).toBeNull();
  expect(
    screen.getByText(/^Its range is wide, and wider above the forecast than below\.\s+The range is cut from/),
  ).toBeInTheDocument();
});

test("a station the page has no sentences for gets the general ones and none of another station's", () => {
  render(<Loses sensorId={12236443} stationName="Mhada Colony, Pune - IITM" stats={null} row={null} />);
  expect(screen.getByText(/^The model knows two things/)).toBeVisible();
  expect(screen.queryByText(/winter/)).toBeNull();
  expect(screen.queryByText("This station's forecast")).toBeNull();
});

// ---------------------------------------------------------------- how it runs
test("how it runs: five steps, the facts, the links, when it was asked, and the button that asks again", () => {
  render(
    <Runs
      answers={{ ...pashan, tookMs: 812.4, serverMs: 3.6 }}
      sensorId={PASHAN}
      isDefault={true}
      stale={false}
      onAgain={nothing}
    />,
  );
  expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent("How it runs");
  expect(screen.getAllByRole("listitem").map((step) => step.textContent)).toEqual([
    "A timer starts a job on GitHub every hour. Nobody is at a keyboard.",
    "The job collects the new readings from OpenAQ and saves them in a Postgres database.",
    "It then writes the forecasts for the hours ahead. Each one is saved once and never rewritten.",
    "A small service reads the database and answers four questions.",
    "This page asks the service, and draws what it says.",
  ]);
  expect(
    screen.getByText(
      "The station's official name is Panchawati_Pashan, Pune - IITM. The job ran 28 times in the last 24 hours. The newest reading is 8.9 hours old: the station publishes late. The model learned from 10,225 hours of readings, 25 February 2025 to 11 November 2026.",
    ),
  ).toBeVisible();
  expect(screen.getAllByRole("link").map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["The code on GitHub", "https://github.com/vaibhavpanchal9/pune-aqi"],
    ["The service's own documentation", "https://pune-aqi-api.onrender.com/docs"],
    ["/forecast", "https://pune-aqi-api.onrender.com/forecast"],
    ["/stats", "https://pune-aqi-api.onrender.com/stats"],
    ["/status", "https://pune-aqi-api.onrender.com/status"],
    ["The log of decisions", "https://github.com/vaibhavpanchal9/pune-aqi/blob/main/docs/decisions.md"],
    ["The service, described", "https://github.com/vaibhavpanchal9/pune-aqi/blob/main/docs/api.md"],
    ["The runbook", "https://github.com/vaibhavpanchal9/pune-aqi/blob/main/docs/runbook.md"],
  ]);
  expect(
    screen.getByText(
      "Asked on Thursday 24 December at 00:54. The answers came back in 812 ms; the service itself worked for 3.6 ms.",
    ),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: "Ask again" })).toBeVisible();
});

test("how it runs, for a saved copy and after an asking that got no answer", () => {
  const { unmount } = render(
    <Runs
      answers={{ ...pashan, saved: pashan.forecast.generated_at }}
      sensorId={PASHAN}
      isDefault={true}
      stale={false}
      onAgain={nothing}
    />,
  );
  expect(screen.getByText("These answers are from Thursday 24 December at 00:54.")).toBeVisible();
  expect(screen.getByRole("button", { name: "Try the live service" })).toBeVisible();
  unmount();
  render(<Runs answers={pashan} sensorId={PASHAN} isDefault={true} stale={true} onAgain={nothing} />);
  expect(
    screen.getByText("The service did not answer this time. The page still shows the last answers."),
  ).toBeVisible();
});

test("how it runs while the page asks again: the line says “Asking the service.”, and the button is still “Ask again”", () => {
  const runs = (asking: boolean, stale: boolean) => (
    <Runs answers={pashan} sensorId={PASHAN} isDefault={true} asking={asking} stale={stale} onAgain={nothing} />
  );
  const { rerender } = render(runs(true, false));
  expect(screen.getByRole("status").textContent).toBe("Asking the service.");
  expect(screen.getByRole("button", { name: "Ask again" })).toBeVisible();
  expect(screen.queryByText(/^Asked on /)).toBeNull();
  // asked again after an asking that got no answer: the line says that the page is asking, not that none came
  rerender(runs(true, true));
  expect(screen.getByRole("status").textContent).toBe("Asking the service.");
  rerender(runs(false, true));
  expect(screen.getByRole("status").textContent).toBe(
    "The service did not answer this time. The page still shows the last answers.",
  );
  rerender(runs(false, false));
  expect(screen.getByRole("status").textContent).toBe("Asked on Thursday 24 December at 00:54.");
});

test("the press on “Ask again” is passed on, once for each press", async () => {
  let presses = 0;
  render(
    <Runs
      answers={pashan}
      sensorId={PASHAN}
      isDefault={true}
      stale={false}
      onAgain={() => {
        presses += 1;
      }}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  fireEvent.click(screen.getByRole("button", { name: "Ask again" }));
  expect(presses).toBe(2);
  expect(screen.getByRole("status").textContent).toBe("Asked on Thursday 24 December at 00:54."); // nobody said it asks
});

// ---------------------------------------------------------------- the credits
test("the credits: where the readings come from, who built the page, the typefaces with their licences", () => {
  render(<Credits />);
  const credits = screen.getByRole("contentinfo");
  expect(
    within(credits).getByText(/^The readings came through OpenAQ\. .* All times are Indian time\.$/),
  ).toBeVisible();
  expect(credits).toHaveTextContent("Built by Vaibhav Panchal. A React project in TypeScript.");
  expect(credits).toHaveTextContent("The typefaces are Hind and Newsreader, used under the SIL Open Font License.");
  expect(
    within(credits)
      .getAllByRole("link")
      .map((link) => link.getAttribute("href")),
  ).toEqual(["./licences/OFL-Hind.txt", "./licences/OFL-Newsreader.txt"]);
  expect(credits).not.toHaveTextContent("24-hour averages"); // those sentences stand once, under the scale
  expect(credits).not.toHaveTextContent("One file, no libraries.");
});
