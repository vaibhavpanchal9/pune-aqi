// jsdom is installed for the tests (Vitest draws the page in it), but it brings no types of its own, and no
// package is downloaded for one test helper. This is the little of it that old-page.ts uses.
declare module "jsdom" {
  export class JSDOM {
    constructor(html: string, options?: Record<string, unknown>);
    readonly window: Window & typeof globalThis;
  }
}
