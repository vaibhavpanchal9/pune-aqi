// Today's page as the judge of the new one's words. A test hands today's page (docs/index.html, the very file
// that is live) a set of answers, lets its own script draw them in a browser made of code, and reads what it
// wrote. The new project's sentence for the same answers must be the same, letter for letter.
// Only tests use this file. It goes when today's page goes.
import { JSDOM } from "jsdom";
import todaysPage from "../../docs/index.html?raw";

const SERVICE = "https://pune-aqi-api.onrender.com";

/** What the service says to each address: an answer, `null` for an answer that never comes, or nothing (404). */
export type Says = Record<string, unknown>;

export interface OldPage {
  /** the text of the element with this id, blanks made single */
  text(id: string): string;
  /** is it shown: not hidden itself, and inside nothing hidden */
  shown(id: string): boolean;
  /** the texts of every element that matches, in the page's order */
  texts(selector: string): string[];
  attribute(selector: string, name: string): string | null;
  title(): string;
  /** change the station with the page's own drop-down */
  choose(index: number): Promise<void>;
  /** press a key on the chart: ArrowLeft, ArrowRight, Home, End */
  key(name: string): void;
  click(id: string): Promise<void>;
  /** from now on the service says this */
  says(next: Says): void;
  /** the saved copy inside the page: three real answers and when they were taken */
  savedCopy(): { health: unknown; stats: unknown; forecast: unknown; saved_at: string };
  close(): void;
}

const flat = (text: string | null | undefined): string => (text ?? "").replace(/\s+/g, " ").trim();
const settle = async () => {
  for (let turn = 0; turn < 4; turn += 1) await new Promise((done) => setTimeout(done, 0));
};

export async function oldPage(first: Says, address = "/"): Promise<OldPage> {
  let says = first;
  const dom = new JSDOM(todaysPage, {
    runScripts: "dangerously",
    pretendToBeVisual: true,
    url: `https://todays.page.test${address}`,
    beforeParse(window: Window & typeof globalThis) {
      // The page inside asks only this stand-in. Each answer says the service worked for 1.2 ms.
      Object.assign(window, {
        fetch: async (asked: unknown) => {
          const path = String(asked).replace(SERVICE, "");
          if (!(path in says)) return { ok: false, status: 404, json: async () => ({}), headers: { get: () => null } };
          if (says[path] === null) throw new Error(`no answer from ${path}`);
          return {
            ok: true,
            status: 200,
            json: async () => says[path],
            headers: { get: (name: string) => (name === "Server-Timing" ? "app;dur=1.2" : null) },
          };
        },
      });
    },
  });
  const page = dom.window.document;
  const element = (id: string) => page.getElementById(id);
  await settle();
  return {
    text: (id) => flat(element(id)?.textContent),
    shown: (id) => Boolean(element(id)) && element(id)?.closest("[hidden]") === null,
    texts: (selector) => [...page.querySelectorAll(selector)].map((found) => flat(found.textContent)),
    attribute: (selector, name) => page.querySelector(selector)?.getAttribute(name) ?? null,
    title: () => page.title,
    async choose(index) {
      const list = element("station") as HTMLSelectElement;
      list.value = String(index);
      list.dispatchEvent(new dom.window.Event("change"));
      await settle();
    },
    key(name) {
      element("chart")?.dispatchEvent(new dom.window.KeyboardEvent("keydown", { key: name }));
    },
    async click(id) {
      element(id)?.dispatchEvent(new dom.window.MouseEvent("click"));
      await settle();
    },
    says(next) {
      says = next;
    },
    savedCopy: () => JSON.parse(element("saved-copy")?.textContent ?? "{}"),
    close: () => dom.window.close(),
  };
}
