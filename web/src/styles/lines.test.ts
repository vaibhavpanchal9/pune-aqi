// The lines of text, as the style files set them: small text has a shorter widest line of its own, and a
// paragraph asks the browser not to leave one word alone on its last line.
//
// What a browser makes of this is looked at in a real one: browser/walk.mjs counts the characters of every
// line of small text, and the words of every last line.
import { expect, test } from "vitest";
import tokens from "./tokens.css?raw";

const sheets = import.meta.glob<string>("../**/*.css", { query: "?raw", import: "default", eager: true });

/** Every rule of every style file: where it stands, and what it sets. */
const rules = Object.entries(sheets).flatMap(([file, css]) =>
  [...css.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => ({
    where: `${file.replace(/^\.\.\//, "").replace(/^\.\//, "styles/")}: ${(selector ?? "").trim().replace(/\s+/g, " ")}`,
    body: body ?? "",
  })),
);
const sets = (what: RegExp) => rules.filter((rule) => what.test(rule.body)).map((rule) => rule.where);
const rem = (name: string) => Number(new RegExp(`--${name}:\\s*([\\d.]+)rem`).exec(tokens)?.[1]);

test("small text has a widest line of its own, and it is shorter than the other text's", () => {
  expect(rem("measure")).toBe(40);
  expect(rem("measure-small")).toBe(28);
});

test("the small text of the page is set with the shorter line: each of these rules", () => {
  expect(sets(/max-width:\s*var\(--measure-small\)/).sort()).toEqual([
    "explain/Plain.module.css: .plain > p",
    "parts/Answer/Answer.module.css: .across",
    "parts/Answer/Answer.module.css: .note",
    "parts/Answer/Answer.module.css: .written",
    "parts/Answer/RecordGlance.module.css: .intro",
    "parts/Credits/Credits.module.css: .credits p",
    "parts/Runs/Runs.module.css: .asked span",
    "parts/parts.module.css: .note",
  ]);
});

test("no rule that sets small text keeps the full line for it, but two rows that are not lines of text", () => {
  const small = rules.filter((rule) => /font-size:\s*var\(--text-small\)/.test(rule.body));
  expect(small.length).toBeGreaterThan(8);
  expect(small.filter((rule) => /max-width:\s*var\(--measure\)/.test(rule.body)).map((rule) => rule.where)).toEqual([
    // the key over the bars: two short labels side by side, as in the look that was approved
    "parts/Record/Record.module.css: .key",
    // the row beside “Ask again”: its sentence has the shorter line, and the button stands beside it
    "parts/Runs/Runs.module.css: .asked",
  ]);
});

test("paragraphs, list items and captions ask the browser not to leave one word alone on a last line", () => {
  expect(sets(/text-wrap:\s*pretty/)).toEqual(["styles/base.css: p, li, figcaption"]);
  expect(sets(/text-wrap:\s*balance/)).toEqual(["styles/base.css: h1, h2, h3"]); // the headings, as before
});
