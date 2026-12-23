// "With reduced motion nothing moves at all." Held here for every style file of the project:
// a transition, an animation or smooth scrolling may only be written inside
//   @media (prefers-reduced-motion: no-preference) { ... }
import { expect, test } from "vitest";

const ALLOWED = "@media (prefers-reduced-motion: no-preference)";
const MOVES = /(?<![a-z-])(transition|animation)(-[a-z-]+)?\s*:|scroll-behavior\s*:\s*smooth/g;

/** Where in a style text something moves outside a block that asks for motion first. */
function movesWithoutAsking(css: string): string[] {
  const text = css.replace(/\/\*[\s\S]*?\*\//g, (comment) => " ".repeat(comment.length)); // comments do not count
  const allowed: [number, number][] = [];
  for (let from = text.indexOf(ALLOWED); from !== -1; from = text.indexOf(ALLOWED, from + 1)) {
    let depth = 0;
    for (let at = text.indexOf("{", from); at !== -1 && at < text.length; at += 1) {
      if (text[at] === "{") depth += 1;
      if (text[at] === "}") depth -= 1;
      if (depth === 0) {
        allowed.push([from, at]);
        break;
      }
    }
  }
  return [...text.matchAll(MOVES)]
    .filter((found) => !allowed.some(([from, to]) => found.index > from && found.index < to))
    .map((found) => found[0]);
}

test("the check finds motion that does not ask first, and lets motion pass that does", () => {
  expect(movesWithoutAsking(".a { transition: opacity 0.2s; }")).toEqual(["transition:"]);
  expect(movesWithoutAsking(".a { animation-name: spin; } html { scroll-behavior: smooth; }")).toHaveLength(2);
  expect(movesWithoutAsking(`${ALLOWED} { .a { transition: opacity 0.2s; } }`)).toEqual([]);
  expect(movesWithoutAsking(`${ALLOWED} { .a { color: red; } } .b { transition: none; }`)).toEqual(["transition:"]);
  expect(movesWithoutAsking("/* transition: all */ .a { color: red; }")).toEqual([]);
});

test("no style file moves anything without asking for motion first", () => {
  const sheets = import.meta.glob<string>("../**/*.css", { query: "?raw", import: "default", eager: true });
  expect(Object.keys(sheets).length).toBeGreaterThan(1);
  for (const [file, css] of Object.entries(sheets)) expect(movesWithoutAsking(css), file).toEqual([]);
});
