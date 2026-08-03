/**
 * Filling the screen.
 *
 * Two things this has to get right and both are easy to miss: the button must
 * not exist where the API does not (iOS Safari refuses anything that is not a
 * <video>), and its label must follow the browser rather than what we last
 * asked for — Escape leaves fullscreen without telling anyone.
 */

import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FullscreenButton } from "./Fullscreen";

/** jsdom implements none of this, so the whole API is stood up by hand. */
function stubFullscreen({ enabled = true }: { enabled?: boolean } = {}) {
  let element: Element | null = null;

  Object.defineProperty(document, "fullscreenEnabled", {
    configurable: true,
    get: () => enabled,
  });
  Object.defineProperty(document, "fullscreenElement", {
    configurable: true,
    get: () => element,
  });

  // Records which element was asked to fill the screen, which is the whole
  // point of the target prop. Passed as an argument rather than assigned from
  // `this` so the lint rule against aliasing it stays satisfied.
  const requested: Element[] = [];
  function enter(el: Element) {
    element = el;
    requested.push(el);
    document.dispatchEvent(new Event("fullscreenchange"));
  }
  const request = vi.fn(function (this: Element) {
    enter(this);
    return Promise.resolve();
  });
  const exit = vi.fn(() => {
    element = null;
    document.dispatchEvent(new Event("fullscreenchange"));
    return Promise.resolve();
  });

  if (enabled) {
    Element.prototype.requestFullscreen = request;
  } else {
    // @ts-expect-error — deliberately removing it, as iOS Safari effectively does
    delete Element.prototype.requestFullscreen;
  }
  document.exitFullscreen = exit;

  return {
    request,
    requested,
    exit,
    /** What the browser does when the user presses Escape. */
    escape() {
      element = null;
      document.dispatchEvent(new Event("fullscreenchange"));
    },
  };
}

beforeEach(() => stubFullscreen());
afterEach(() => vi.restoreAllMocks());

describe("the button", () => {
  it("offers to fill the screen", () => {
    render(<FullscreenButton />);

    expect(screen.getByRole("button", { name: /full screen/i })).toBeInTheDocument();
  });

  it("is absent where the browser cannot do it", () => {
    // Better no control than one that does nothing when pressed.
    stubFullscreen({ enabled: false });

    render(<FullscreenButton />);

    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("fills the whole page by default", async () => {
    const fs = stubFullscreen();
    render(<FullscreenButton />);

    await userEvent.click(screen.getByRole("button"));

    expect(fs.request).toHaveBeenCalled();
    expect(fs.requested[0]).toBe(document.documentElement);
  });

  it("fills the element it was given instead", async () => {
    const fs = stubFullscreen();
    const pane = document.createElement("section");
    document.body.appendChild(pane);

    render(<FullscreenButton target={{ current: pane }} />);
    await userEvent.click(screen.getByRole("button"));

    expect(fs.requested[0]).toBe(pane);
    pane.remove();
  });

  it("offers the way back once it is filled", async () => {
    render(<FullscreenButton />);

    await userEvent.click(screen.getByRole("button"));

    expect(await screen.findByRole("button", { name: /exit full screen/i })).toBeInTheDocument();
  });

  it("leaves on the second press", async () => {
    const fs = stubFullscreen();
    render(<FullscreenButton />);
    await userEvent.click(screen.getByRole("button"));

    await userEvent.click(await screen.findByRole("button", { name: /exit/i }));

    expect(fs.exit).toHaveBeenCalled();
  });

  it("follows the browser when Escape leaves without asking", async () => {
    // The label must never claim a state the browser is not in.
    const fs = stubFullscreen();
    render(<FullscreenButton />);
    await userEvent.click(screen.getByRole("button"));
    await screen.findByRole("button", { name: /exit/i });

    act(() => fs.escape());

    await waitFor(() =>
      expect(screen.getByRole("button", { name: /^full screen/i })).toBeInTheDocument(),
    );
  });

  it("reports its state to assistive technology", async () => {
    render(<FullscreenButton />);
    expect(screen.getByRole("button")).toHaveAttribute("aria-pressed", "false");

    await userEvent.click(screen.getByRole("button"));

    await waitFor(() =>
      expect(screen.getByRole("button")).toHaveAttribute("aria-pressed", "true"),
    );
  });

  it("survives a browser that refuses the request", async () => {
    stubFullscreen();
    Element.prototype.requestFullscreen = vi.fn(() => Promise.reject(new Error("denied")));
    render(<FullscreenButton />);

    await userEvent.click(screen.getByRole("button"));

    // Still there, still offering, nothing thrown at the user.
    expect(screen.getByRole("button", { name: /full screen/i })).toBeInTheDocument();
  });

  it("takes a label that fits the surface it is on", () => {
    render(<FullscreenButton label="Fill the screen" />);

    expect(screen.getByRole("button", { name: /fill the screen/i })).toBeInTheDocument();
  });
});
