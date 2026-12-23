// Runs before every test file: readable checks such as "toBeVisible", a clean page after each test,
// and two rules. A test never asks the internet: a test that needs answers gives the page saved ones.
// And whenever a test has drawn the whole page, the page must not name a level without the three sentences
// about 24-hour averages, whatever state the test left it in.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";
import { levelsWithoutTheirNote } from "./test-rules";

beforeEach(() => {
  vi.stubGlobal("fetch", (address: unknown) => {
    throw new Error(`a test asked the internet for ${String(address)}: give it saved answers instead`);
  });
});

afterEach(() => {
  try {
    // the whole page has one title; a part drawn alone, such as the scale by itself, has none
    const alone = document.querySelector("h1") ? levelsWithoutTheirNote(document.body) : [];
    if (alone.length) {
      throw new Error(`the page names ${alone.join(", ")} without the three sentences about 24-hour averages`);
    }
  } finally {
    cleanup();
    vi.unstubAllGlobals();
  }
});
