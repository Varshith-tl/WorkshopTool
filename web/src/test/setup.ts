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

// jsdom has no EventSource. The participant and console screens both open one
// on mount, so without this every page test dies in a passive effect rather
// than on the thing it is testing. Inert on purpose: what arrives over the
// stream is tested by passing `revision` directly.
class InertEventSource {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSED = 2;
  readonly readyState = 0;
  constructor(readonly url: string) {}
  addEventListener() {}
  removeEventListener() {}
  close() {}
}
Object.defineProperty(window, "EventSource", {
  writable: true,
  value: InertEventSource,
});
