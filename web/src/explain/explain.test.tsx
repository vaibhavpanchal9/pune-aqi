import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { AirPicture, captionOf, hazeOf, specksOf } from "./AirPicture";
import { ScaleMeter } from "./ScaleMeter";
import { TenDots } from "./TenDots";

test("the meter names all six levels in order and marks the one the forecast is in", () => {
  render(<ScaleMeter point={47.8} lower={35.7} upper={67.6} />);
  const levels = screen.getAllByRole("listitem");
  expect(levels.map((level) => level.textContent?.replace(/\d+$/, ""))).toEqual([
    "Good",
    "Satisfactory",
    "Moderate",
    "Poor",
    "Very poor",
    "Severe",
  ]);
  expect(
    levels.filter((level) => level.getAttribute("aria-current") === "true").map((level) => level.textContent),
  ).toEqual(["Satisfactory60"]);
});

test("the meter writes where each level ends, and the last level has no end", () => {
  render(<ScaleMeter point={300} lower={200} upper={420} />);
  expect(screen.getAllByRole("listitem").map((level) => level.textContent)).toEqual([
    "Good30",
    "Satisfactory60",
    "Moderate90",
    "Poor120",
    "Very poor250",
    "Severe",
  ]);
  expect(screen.getByText("Severe").closest("li")).toHaveAttribute("aria-current", "true");
});

test("the level on the meter is the level of the rounded number, the one the page shows", () => {
  render(<ScaleMeter point={30.4} lower={22} upper={44} />);
  expect(screen.getByText("Good").closest("li")).toHaveAttribute("aria-current", "true");
});

test("ten dots, eight of them filled, and a screen reader is not told about them: the sentence says it", () => {
  const { container } = render(<TenDots />);
  const dots = container.querySelectorAll("span > span");
  expect(dots).toHaveLength(10);
  expect([...dots].filter((dot) => dot.className.includes("full"))).toHaveLength(8);
  expect(container.firstElementChild).toHaveAttribute("aria-hidden", "true");
});

const specksIn = (container: HTMLElement) => [...container.querySelectorAll("svg g:last-of-type circle")];

test("the picture of the air has one speck for each microgram that the forecast expects, and says so", () => {
  const { container } = render(<AirPicture point={47.8} />);
  expect(specksIn(container)).toHaveLength(48);
  expect(
    screen.getByText(
      "48 specks: one for each microgram of fine dust that the forecast expects in a cubic metre of air.",
    ),
  ).toBeVisible();
});

// the sun is the one circle that stands in the picture by itself: the trees and the specks are in groups
const sunsIn = (container: HTMLElement) => [...container.querySelectorAll("svg > circle")];

test("the picture has a sun for an hour of the day, and none for an hour of the night", () => {
  const day = render(<AirPicture point={47.8} />);
  expect(sunsIn(day.container)).toHaveLength(1);
  const night = render(<AirPicture point={47.8} night />);
  expect(sunsIn(night.container)).toHaveLength(0);
  // nothing else differs: the same hills, houses and trees, and the same specks in the same places
  const without = (html: string) => html.replace(/<circle cx="468" cy="58"[^>]*>(<\/circle>)?/, "");
  expect(without(day.container.innerHTML)).toBe(night.container.innerHTML);
  expect(specksIn(night.container)).toHaveLength(48);
});

test("the picture is clear up to 20, hazier as the forecast rises, and as hazy as it gets from 150 on", () => {
  expect([hazeOf(0), hazeOf(20), hazeOf(85), hazeOf(150), hazeOf(400)]).toEqual([0, 0, 0.5, 1, 1]);
});

test("every speck is drawn, however high the forecast: 900 for 900, with no stop at 300", () => {
  expect([specksOf(47.8), specksOf(300), specksOf(640), specksOf(900.3)]).toEqual([48, 300, 640, 900]);
  const { container } = render(<AirPicture point={900.3} />);
  expect(specksIn(container)).toHaveLength(900);
  expect(
    screen.getByText(
      "900 specks: one for each microgram of fine dust that the forecast expects in a cubic metre of air.",
    ),
  ).toBeVisible();
});

test("a speck never moves: a higher forecast keeps the specks of a lower one and adds to them", () => {
  const places = (point: number) => {
    const { container, unmount } = render(<AirPicture point={point} />);
    const found = specksIn(container).map((speck) =>
      ["cx", "cy", "r"].map((name) => speck.getAttribute(name)).join(" "),
    );
    unmount();
    return found;
  };
  const few = places(48);
  const many = places(900);
  expect(many.slice(0, 48)).toEqual(few);
  expect(places(48)).toEqual(few);
  expect(new Set(many).size).toBe(900); // no two specks in the same place
});

test("the number of specks is the number the page shows: the rounded forecast, and never less than none", () => {
  expect([specksOf(1.2), specksOf(0.6), specksOf(0.4), specksOf(0), specksOf(-3)]).toEqual([1, 1, 0, 0, 0]);
});

test("for a forecast of 1 the picture says 'speck', and for 0 it says that there is none", () => {
  expect([captionOf(2), captionOf(1), captionOf(0)]).toEqual([
    "2 specks: one for each microgram of fine dust that the forecast expects in a cubic metre of air.",
    "1 speck: one for each microgram of fine dust that the forecast expects in a cubic metre of air.",
    "No specks: the forecast expects less than one microgram of fine dust in a cubic metre of air.",
  ]);
  const one = render(<AirPicture point={1.2} />);
  expect(specksIn(one.container)).toHaveLength(1);
  expect(screen.getByText(captionOf(1))).toBeVisible();
  one.unmount();
  const none = render(<AirPicture point={0} />);
  expect(specksIn(none.container)).toHaveLength(0);
  expect(screen.getByText(captionOf(0))).toBeVisible();
});
