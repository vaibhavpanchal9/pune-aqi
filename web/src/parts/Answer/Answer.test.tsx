import { render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { madeUpChecked, madeUpNigdiHours, madeUpPoints, NIGDI, nigdi, PASHAN, pashan } from "../../test-answers";
import { Answer } from "./Answer";

const last = pashan.forecast.forecasts.length - 1;

test("the answer for an hour: when, the number with its unit, its level, its range, and when it was written", () => {
  render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={last} />);
  expect(screen.getByText("Thursday 24 December, 4 in the afternoon")).toBeVisible();
  expect(screen.getByText("around")).toBeVisible();
  expect(screen.getByText("48")).toBeVisible();
  expect(screen.getByText("µg/m³")).toBeVisible();
  expect(screen.getByText("That is “Satisfactory” on India's scale.")).toBeVisible();
  expect(
    screen.getByText("The range for this hour is 36 to 68, built to hold the real reading eight times in ten."),
  ).toBeVisible();
  expect(
    screen.getByText("Written down on Wednesday at 19:31, 20 hours before. It is never changed afterwards."),
  ).toBeVisible();
});

test("directly under the scale, today's page's own three sentences say that the scale is made for 24-hour averages", () => {
  render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={last} />);
  const note = screen.getByText(
    "The names “Good” to “Severe” follow India's national scale for PM2.5. That scale is defined for 24-hour averages. Here it is applied to single hours, as a guide.",
  );
  expect(note).toBeVisible();
  const above = note.previousElementSibling as HTMLElement;
  expect(within(above).getAllByRole("listitem")).toHaveLength(6); // the scale itself, with nothing between
  expect(screen.getByText("That is “Satisfactory” on India's scale.").nextElementSibling).toBe(above);
});

test("another hour of the same forecast gives another answer", () => {
  render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={0} />);
  expect(screen.getByText("Thursday 24 December, 1 at night")).toBeVisible();
  expect(screen.getByText("84")).toBeVisible();
  expect(screen.getByText("That is “Moderate” on India's scale.")).toBeVisible();
});

test("under the number the page gives the lowest and the highest forecast on file, above the sentence about the scale", () => {
  render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={last} />);
  const across = screen.getByText("Of the 16 forecasts on file, the lowest is 48 and the highest is 93.");
  expect(across).toBeVisible();
  expect(across.previousElementSibling).toHaveTextContent("around 48µg/m³"); // directly under the number
  const level = screen.getByText("That is “Satisfactory” on India's scale.");
  expect(across.compareDocumentPosition(level) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

test("that sentence speaks of all the forecasts on file: it is the same whichever hour is picked", () => {
  for (const picked of [0, 7, last]) {
    const { unmount } = render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={picked} />);
    expect(screen.getByText("Of the 16 forecasts on file, the lowest is 48 and the highest is 93.")).toBeVisible();
    unmount();
  }
});

test("MADE UP, three forecasts that show the same number: the page says that they are the same", () => {
  const same = { ...pashan, forecast: madeUpPoints(pashan.forecast, [47.6, 48.2, 48.4]) };
  render(<Answer answers={same} sensorId={PASHAN} oneTier={false} picked={2} />);
  expect(screen.getByText("The 3 forecasts on file are the same: 48.")).toBeVisible();
  expect(screen.queryByText(/the lowest is/)).toBeNull();
});

test("with one forecast on file the page compares nothing, and with none there is no number to stand under", () => {
  const one = { ...pashan, forecast: madeUpPoints(pashan.forecast, [47.8]) };
  const { unmount } = render(<Answer answers={one} sensorId={PASHAN} oneTier={false} picked={0} />);
  expect(screen.getByText("48")).toBeVisible();
  expect(screen.queryByText(/forecasts on file/)).toBeNull();
  unmount();
  render(<Answer answers={nigdi} sensorId={NIGDI} oneTier={true} picked={-1} />);
  expect(screen.getByText("No forecast is on file for the hours ahead.")).toBeVisible();
  expect(screen.queryByText(/forecasts on file/)).toBeNull();
});

test("MADE UP, another station with hours ahead: the same sentence from its own forecasts, the missing hours not counted", () => {
  const made = madeUpNigdiHours([5, 9]); // Pashan's hours under Nigdi's name, two of them without a forecast
  render(<Answer answers={made} sensorId={NIGDI} oneTier={true} picked={13} />);
  expect(screen.getByText("Of the 14 forecasts on file, the lowest is 48 and the highest is 93.")).toBeVisible();
});

test("the picture of the air has no sun at 1 at night, and has one at 4 in the afternoon", () => {
  const night = render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={0} />);
  expect(screen.getByText("Thursday 24 December, 1 at night")).toBeVisible();
  expect(night.container.querySelectorAll("figure svg > circle")).toHaveLength(0);
  night.unmount();
  const day = render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={last} />);
  expect(screen.getByText("Thursday 24 December, 4 in the afternoon")).toBeVisible();
  expect(day.container.querySelectorAll("figure svg > circle")).toHaveLength(1);
});

test("the record stands under the answer: live, against “same as now”, and inside the range", () => {
  render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={last} />);
  expect(screen.getByText("How it has done so far")).toBeVisible();
  expect(screen.getByText("Live, since 13 November")).toBeVisible();
  expect(screen.getByText("606 hours")).toBeVisible();
  expect(screen.getByText("Average miss, in µg/m³")).toBeVisible();
  expect(screen.getByText("this model").parentElement).toHaveTextContent("this model14.8");
  expect(screen.getByText("same as now").parentElement).toHaveTextContent("same as now15.7");
  expect(screen.getByText("Readings inside the range, out of 100")).toBeVisible();
  expect(screen.getByText("75 in 100")).toBeVisible();
  expect(screen.getByText("The upright mark is the aim: 80.")).toBeVisible();
});

const PASHANS_RECORD =
  "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same as now” with 15.7, and 75 readings in 100 fell inside the range, fewer than the aim of 80.";
const NIGDIS_TEST =
  "In the test, over all 2,863 scored hours, the forecasts missed by 11.3 on average, less than “same as now” with 13.1, and 76 readings in 100 fell inside the range, fewer than the aim of 80.";

test("over the bars of the record one sentence says what the numbers say, directly under the title", () => {
  render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={last} />);
  const said = screen.getByText(PASHANS_RECORD);
  expect(said).toBeVisible();
  expect(said.previousElementSibling).toHaveTextContent("How it has done so far");
  const row = said.nextElementSibling as HTMLElement; // the bars: the same numbers again, drawn
  expect(within(row).getByText("Live, since 13 November")).toBeVisible();
  expect(within(row).getByText("this model").parentElement).toHaveTextContent("this model14.8");
  expect(within(row).getByText("same as now").parentElement).toHaveTextContent("same as now15.7");
  expect(within(row).getByText("75 in 100")).toBeVisible();
});

test("the sentence about the record does not depend on the hours: it is there for every picked hour, and with none on file", () => {
  for (const picked of [0, last]) {
    const { unmount } = render(<Answer answers={pashan} sensorId={PASHAN} oneTier={false} picked={picked} />);
    expect(screen.getByText(PASHANS_RECORD)).toBeVisible();
    unmount();
  }
  const none = { ...pashan, forecast: { ...pashan.forecast, forecasts: [] } };
  render(<Answer answers={none} sensorId={PASHAN} oneTier={false} picked={-1} />);
  expect(screen.getByText("No forecast is on file for the hours ahead.")).toBeVisible();
  expect(screen.getByText(PASHANS_RECORD)).toBeVisible();
});

test("MADE UP, a record that is behind, one that is equal, and a range above and at its aim: each in its words", () => {
  const ahead = "Over 606 checked hours the forecasts missed by 14.8 on average, less than “same as now” with 15.7,";
  const below = "and 75 readings in 100 fell inside the range, fewer than the aim of 80.";
  const states = [
    [
      { mae: 16.2 },
      `Over 606 checked hours the forecasts missed by 16.2 on average, more than “same as now” with 15.7, ${below}`,
      ["this model16.2", "same as now15.7", "75 in 100"],
    ],
    [
      { mae: 15.72 },
      `Over 606 checked hours the forecasts missed by 15.7 on average, as much as “same as now”, ${below}`,
      ["this model15.7", "same as now15.7", "75 in 100"],
    ],
    [
      { coverage_80: 0.812 },
      `${ahead} and 81 readings in 100 fell inside the range, more than the aim of 80.`,
      ["this model14.8", "same as now15.7", "81 in 100"],
    ],
    [
      { coverage_80: 0.8 },
      `${ahead} and 80 readings in 100 fell inside the range, which is the aim.`,
      ["this model14.8", "same as now15.7", "80 in 100"],
    ],
  ] as const;
  for (const [other, sentence, drawn] of states) {
    const stats = madeUpChecked(pashan.stats, 606, {
      mae: 14.75,
      persistence_mae: 15.72,
      coverage_80: 0.751,
      ...other,
    });
    const { unmount } = render(
      <Answer answers={{ ...pashan, stats }} sensorId={PASHAN} oneTier={false} picked={last} />,
    );
    const said = screen.getByText(sentence);
    expect(said).toBeVisible();
    expect(screen.getAllByText(/the forecasts missed by/)).toHaveLength(1); // one sentence, and no second one
    // the bars under the sentence draw the numbers that it says
    const row = said.nextElementSibling as HTMLElement;
    for (const numbers of drawn) expect(row).toHaveTextContent(numbers);
    unmount();
  }
});

test("with nothing checked yet the sentence gives the test's numbers, after the sentence that says so", () => {
  render(<Answer answers={nigdi} sensorId={NIGDI} oneTier={true} picked={-1} />);
  const said = screen.getByText(NIGDIS_TEST);
  expect(said).toBeVisible();
  expect(said.previousElementSibling).toHaveTextContent(/^No forecast for this station has been checked yet\./);
  expect(within(said.nextElementSibling as HTMLElement).getByText("In the test")).toBeVisible();
});

test("MADE UP, a few hours checked: the test's numbers stand after the count, and no number of the live record is said", () => {
  for (const hours of [1, 5, 23]) {
    // a live record of 21.9 against 33.3 with 93 readings in 100 inside the range: none of it may be shown
    const stats = madeUpChecked(nigdi.stats, hours, { mae: 21.94, persistence_mae: 33.3, coverage_80: 0.93 });
    const { container, unmount } = render(
      <Answer answers={{ ...nigdi, stats }} sensorId={NIGDI} oneTier={true} picked={-1} />,
    );
    const said = screen.getByText(NIGDIS_TEST);
    expect(said.previousElementSibling).toHaveTextContent(
      / ha(s|ve) been checked so far\. The record is shown when 24 are checked\.$/,
    );
    expect(screen.queryByText(/^Over \d+ checked hours/)).toBeNull();
    for (const number of ["21.9", "33.3", "93"]) expect(container).not.toHaveTextContent(number);
    unmount();
  }
});

test("MADE UP, from 24 checked hours on the sentence is the live record's, and the count's sentence is gone", () => {
  const enough = { ...nigdi, stats: madeUpChecked(nigdi.stats, 24) };
  render(<Answer answers={enough} sensorId={NIGDI} oneTier={true} picked={-1} />);
  const said = screen.getByText(
    "Over 24 checked hours the forecasts missed by 12.3 on average, less than “same as now” with 15.7, and 80 readings in 100 fell inside the range, which is the aim.",
  );
  expect(said.previousElementSibling).toHaveTextContent("How it has done so far");
  expect(screen.queryByText(/^In the test, over all/)).toBeNull();
});

test("a record without numbers gets no sentence, and when the record did not arrive there is no glance at all", () => {
  const stats = { ...nigdi.stats, tiers: [] }; // nothing checked, and no record of the test
  const { unmount } = render(<Answer answers={{ ...nigdi, stats }} sensorId={NIGDI} oneTier={true} picked={-1} />);
  expect(screen.getByText("How it has done so far")).toBeVisible();
  expect(screen.queryByText(/the forecasts missed by/)).toBeNull();
  unmount();
  render(<Answer answers={{ ...pashan, stats: null }} sensorId={PASHAN} oneTier={false} picked={last} />);
  expect(screen.queryByText(/the forecasts missed by/)).toBeNull();
});

test("with no hour ahead, a station with one model size says so, why, and when its last forecast was for", () => {
  render(<Answer answers={nigdi} sensorId={NIGDI} oneTier={true} picked={-1} />);
  expect(screen.getByText("No forecast is on file for the hours ahead.")).toBeVisible();
  expect(
    screen.getByText(
      "This station gets a forecast only when the readings it needs exist. “This station's forecast”, further down, says which ones. The record below is still true.",
    ),
  ).toBeVisible();
  expect(
    screen.getByText(
      "The last forecast on file was for Wednesday 23 December, 13:00. It was written on Tuesday at 15:31.",
    ),
  ).toBeVisible();
  expect(screen.queryByText("around")).toBeNull();
  // no scale is shown, so there is no level to explain: the sentences about the scale are not shown either
  expect(screen.queryByRole("listitem")).toBeNull();
  expect(screen.queryByText(/24-hour averages/)).toBeNull();
});

test("with no hour ahead, a station with smaller models gives the other reason", () => {
  render(
    <Answer
      answers={{ ...pashan, forecast: { ...pashan.forecast, forecasts: [] } }}
      sensorId={PASHAN}
      oneTier={false}
      picked={-1}
    />,
  );
  expect(
    screen.getByText("That happens when the station has sent no readings for a while. The record below is still true."),
  ).toBeVisible();
});

test("a station with nothing checked yet says so, and shows the test's numbers by their name", () => {
  render(<Answer answers={nigdi} sensorId={NIGDI} oneTier={true} picked={-1} />);
  expect(
    screen.getByText(
      "No forecast for this station has been checked yet. A forecast is checked when the reading for its hour arrives. 6 have been written so far, and none is changed after it was written.",
    ),
  ).toBeVisible();
  expect(screen.getByText("In the test")).toBeVisible();
  expect(screen.getByText("over all 2,863 scored hours")).toBeVisible();
  expect(screen.getByText("this model").parentElement).toHaveTextContent("this model11.3");
  expect(screen.getByText("same as now").parentElement).toHaveTextContent("same as now13.1");
  expect(screen.getByText("76 in 100")).toBeVisible();
  expect(screen.queryByText(/^Live, since/)).toBeNull();
});

test("with a few hours checked the page says how many, and shows no number of the live record", () => {
  for (const hours of [1, 5, 23]) {
    const few = { ...nigdi, stats: madeUpChecked(nigdi.stats, hours) };
    const { container, unmount } = render(<Answer answers={few} sensorId={NIGDI} oneTier={true} picked={-1} />);
    expect(
      screen.getByText(/ ha(s|ve) been checked so far\. The record is shown when 24 are checked\.$/),
    ).toBeVisible();
    expect(screen.queryByText(/^Live, since/)).toBeNull();
    // the made-up live record is 12.34 against 15.67, 80 in 100, since 25 December: none of it is on the page
    for (const number of ["12.3", "15.7", "80 in 100", "25 December", "-3.2", "40.1"]) {
      expect(container).not.toHaveTextContent(number);
    }
    // what stands there is the test's record, by its name
    expect(screen.getByText("In the test")).toBeVisible();
    expect(screen.getByText("this model").parentElement).toHaveTextContent("this model11.3");
    expect(screen.getByText("76 in 100")).toBeVisible();
    unmount();
  }
});

test("from 24 checked hours on the live record is shown, and the sentence about the count is gone", () => {
  const enough = { ...nigdi, stats: madeUpChecked(nigdi.stats, 24) };
  render(<Answer answers={enough} sensorId={NIGDI} oneTier={true} picked={-1} />);
  expect(screen.getByText("Live, since 25 December")).toBeVisible();
  expect(screen.getByText("24 hours")).toBeVisible();
  expect(screen.getByText("this model").parentElement).toHaveTextContent("this model12.3");
  expect(screen.getByText("same as now").parentElement).toHaveTextContent("same as now15.7");
  expect(screen.getByText("80 in 100")).toBeVisible();
  expect(screen.queryByText(/checked so far/)).toBeNull();
  expect(screen.queryByText("In the test")).toBeNull();
});

test("when the record did not arrive, the answer is still shown, without it", () => {
  render(<Answer answers={{ ...pashan, stats: null }} sensorId={PASHAN} oneTier={false} picked={last} />);
  expect(screen.getByText("48")).toBeVisible();
  expect(screen.queryByText("How it has done so far")).toBeNull();
});
