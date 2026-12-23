// Rules that hold for the page in every state, written once so that every test can ask them.
import { SCALE } from "./logic/scale";
import fixed from "./text/fixed.json";

/** Which of India's six level names are shown as text, outside the three sentences that explain them. */
export function levelsNamed(page: Node): string[] {
  const names = SCALE.map((level) => level.name);
  const found = new Set<string>();
  const texts = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
  for (let node = texts.nextNode(); node; node = texts.nextNode()) {
    const text = node.textContent ?? "";
    if (text === fixed.scaleNote) continue;
    for (const name of names) {
      // the name as a word of its own: "Moderate", not "Moderately"
      if (new RegExp(`(^|[^A-Za-z])${name}(?![A-Za-z])`).test(text)) found.add(name);
    }
  }
  return [...found];
}

/** Are the three sentences about 24-hour averages on the page? */
export const scaleNoteShown = (page: Node): boolean => (page.textContent ?? "").includes(fixed.scaleNote);

/** The rule (Vaibhav, 24 December 2026): wherever the name of a level is shown, the three sentences about
    24-hour averages are shown too. Gives the names that stand without them; an empty list is a pass. */
export const levelsWithoutTheirNote = (page: Node): string[] => (scaleNoteShown(page) ? [] : levelsNamed(page));
