import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { App } from "./App";

test("the page has one title, and it names the station and what the page is", () => {
  render(<App />);
  const titles = screen.getAllByRole("heading", { level: 1 });
  expect(titles).toHaveLength(1);
  expect(titles[0]).toHaveTextContent("Pashan, Pune: the air a day ahead");
});

test("the opening sentence says what is forecast, for where, and that it is checked", () => {
  render(<App />);
  expect(
    screen.getByText(
      "A forecast of PM2.5, the fine dust in the air, a day ahead and hour by hour, for two measuring stations in the Pune area: Pashan and Transport Nagar-Nigdi. Each forecast is written down a day early and checked against the real reading afterwards.",
    ),
  ).toBeVisible();
});
