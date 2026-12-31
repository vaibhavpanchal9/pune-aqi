// The colours of the page, held to their promise: text can be read, marks can be seen.
//
// Contrast is worked out as WCAG 2 defines it. The numbers in the last test are the ones written in
// docs/decisions.md (2026-12-24): if a colour changes, this test fails and the log needs a new entry.
import { expect, test } from "vitest";
import tokens from "./tokens.css?raw";

const colours: Record<string, string> = Object.fromEntries(
  [...tokens.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6})\b/gi)].map(([, name, hex]) => [name, hex]),
);

function colour(name: string): string {
  const hex = colours[name];
  if (!hex) throw new Error(`tokens.css has no colour --${name}`);
  return hex;
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const c = Number.parseInt(hex.slice(at, at + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [light, dark] = [luminance(colour(a)), luminance(colour(b))].sort((x, y) => y - x) as [number, number];
  return (light + 0.05) / (dark + 0.05);
}

const SURFACES = ["cream", "paper"];
const TEXT = ["ink", "ink-2", "olive", "green", "late", "stopped"];
const MARKS = ["stone", "edge"];
const FILLS = ["sage", "line"];

test("every colour of the page is in the colour file", () => {
  expect(Object.keys(colours).sort()).toEqual([...SURFACES, ...TEXT, ...MARKS, ...FILLS].sort());
});

test.each(TEXT.flatMap((text) => SURFACES.map((surface) => [text, surface] as const)))(
  "text in %s has at least 4.5 to 1 on %s",
  (text, surface) => {
    expect(contrast(text, surface)).toBeGreaterThanOrEqual(4.5);
  },
);

test.each(MARKS.flatMap((mark) => SURFACES.map((surface) => [mark, surface] as const)))(
  "a mark in %s has at least 3 to 1 on %s",
  (mark, surface) => {
    expect(contrast(mark, surface)).toBeGreaterThanOrEqual(3);
  },
);

test("text in the colour of paper on a green button has at least 4.5 to 1", () => {
  expect(contrast("paper", "green")).toBeGreaterThanOrEqual(4.5);
});

test("sage and line are too faint for text or marks, and cream and paper cannot be told apart by colour", () => {
  for (const fill of FILLS) for (const surface of SURFACES) expect(contrast(fill, surface)).toBeLessThan(3);
  expect(contrast("cream", "paper")).toBeLessThan(1.2);
});

test("so sage and line are never the colour of text in any style file", () => {
  const sheets = import.meta.glob<string>("../**/*.css", { query: "?raw", import: "default", eager: true });
  expect(Object.keys(sheets).length).toBeGreaterThan(1);
  for (const [file, css] of Object.entries(sheets)) {
    expect(css.match(/(?<![a-z-])color:\s*var\(--(sage|line)\)/g) ?? [], file).toEqual([]);
  }
});

test("nothing that holds text is ever made paler: only two hidden controls and two shapes of the chart are", () => {
  // Text shown at less than full strength loses the contrast worked out above: at 0.6 the page's main ink
  // falls from 11.72 to 3.66 to 1 on cream. So a style file may set `opacity` only where no text is.
  const sheets = import.meta.glob<string>("../**/*.css", { query: "?raw", import: "default", eager: true });
  const paler = Object.entries(sheets).flatMap(([file, css]) =>
    [...css.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)]
      .filter(([, , body]) => /(^|[;\s])opacity\s*:/.test(body ?? ""))
      .map(([, selector]) => `${file.replace("../", "")}: ${(selector ?? "").trim()}`),
  );
  expect(paler.sort()).toEqual([
    "parts/Header/Header.module.css: .choice input", // the radio button under a station's name, not shown
    "parts/Hours/Chart.module.css: .band", // the shade of the range
    "parts/Hours/Chart.module.css: .night", // the shade of the night
    "parts/Hours/Chart.module.css: .slider", // the slider over the chart, not shown
  ]);
});

test("the contrast numbers in the decisions log are the ones these colours give", () => {
  const logged: Record<string, [string, string]> = {
    ink: ["11.72", "12.78"],
    "ink-2": ["6.29", "6.85"],
    olive: ["5.12", "5.59"],
    green: ["5.87", "6.40"],
    stone: ["3.03", "3.30"],
    edge: ["3.58", "3.90"],
    late: ["5.59", "6.09"],
    stopped: ["6.33", "6.90"],
    sage: ["1.61", "1.76"],
    line: ["1.29", "1.40"],
  };
  for (const [name, [onCream, onPaper]] of Object.entries(logged)) {
    expect([name, contrast(name, "cream").toFixed(2), contrast(name, "paper").toFixed(2)]).toEqual([
      name,
      onCream,
      onPaper,
    ]);
  }
});
