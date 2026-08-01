import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

// jsdom does not implement these, and components use them for the
// scroll-into-view and fullscreen affordances.
window.HTMLElement.prototype.scrollIntoView = vi.fn();
