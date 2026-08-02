/**
 * One theme, chosen once, applied everywhere.
 *
 * The behaviour worth protecting is not "a button changes a colour". It is:
 * the choice survives a reload, the OS is followed only until the user
 * overrides it, and the sandboxed document — which cannot read our stylesheet —
 * is told about the change.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { THEME_SCRIPT, ThemeToggle } from "@/components/theme";

vi.mock("next/navigation", () => ({ usePathname: () => "/" }));

function setSystemPrefersDark(dark: boolean) {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: dark && query.includes("dark"),
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  })) as unknown as typeof window.matchMedia;
}

/** The inline <head> script, run the way the browser would run it. */
function runThemeScript() {
  // eslint-disable-next-line @typescript-eslint/no-implied-eval
  new Function(THEME_SCRIPT)();
}

beforeEach(() => {
  localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  setSystemPrefersDark(false);
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("the pre-paint script", () => {
  it("follows the operating system when nothing has been chosen", () => {
    setSystemPrefersDark(true);

    runThemeScript();

    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });

  it("prefers a stored choice over the operating system", () => {
    setSystemPrefersDark(true);
    localStorage.setItem("tilicho-theme", "light");

    runThemeScript();

    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  });

  it("ignores a junk value rather than applying it", () => {
    localStorage.setItem("tilicho-theme", "neon");

    runThemeScript();

    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  });

  it("still picks a theme when storage throws", () => {
    const getItem = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked in private mode");
    });

    runThemeScript();

    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
    getItem.mockRestore();
  });
});

describe("the toggle", () => {
  it("applies the chosen theme to the document element", () => {
    render(<ThemeToggle />);

    fireEvent.click(screen.getByRole("radio", { name: "dark theme" }));

    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });

  it("persists the choice so a reload keeps it", () => {
    render(<ThemeToggle />);

    fireEvent.click(screen.getByRole("radio", { name: "dark theme" }));

    expect(localStorage.getItem("tilicho-theme")).toBe("dark");
  });

  it("reports the current theme to assistive technology", () => {
    document.documentElement.setAttribute("data-theme", "dark");

    render(<ThemeToggle />);

    expect(screen.getByRole("radio", { name: "dark theme" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "light theme" })).not.toBeChecked();
  });

  it("tells the sandboxed document, which cannot read our stylesheet", () => {
    const frame = document.createElement("iframe");
    document.body.appendChild(frame);
    const postMessage = vi.spyOn(frame.contentWindow!, "postMessage");
    render(<ThemeToggle />);

    fireEvent.click(screen.getByRole("radio", { name: "dark theme" }));

    expect(postMessage).toHaveBeenCalledWith(
      { source: "workshop-host", type: "SET_THEME", payload: { theme: "dark" } },
      "*",
    );
    frame.remove();
  });

  it("still applies the theme when the choice cannot be stored", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked in private mode");
    });
    render(<ThemeToggle />);

    fireEvent.click(screen.getByRole("radio", { name: "dark theme" }));

    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  });
});
