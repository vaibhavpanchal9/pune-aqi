// Runs before every test file: readable checks such as "toBeVisible", a clean page after each test,
// and one rule: a test never asks the internet. A test that needs answers gives the page saved ones.
import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

beforeEach(() => {
  vi.stubGlobal("fetch", (address: unknown) => {
    throw new Error(`a test asked the internet for ${String(address)}: give it saved answers instead`);
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
