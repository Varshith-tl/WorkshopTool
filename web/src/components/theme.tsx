"use client";

/**
 * One theme for the whole product.
 *
 * There is no per-surface treatment any more: Edit, Stage and Participant mode
 * all render in whichever theme the viewer picked. A facilitator presenting on
 * a projector and the same facilitator authoring beforehand should not be
 * looking at two different products.
 *
 * The chosen theme lives on <html data-theme> and in localStorage. Everything
 * else — every component, and the sandboxed workshop document — reads it from
 * there. Without an explicit choice we follow the operating system, and keep
 * following it if the user changes it mid-session.
 */

import { usePathname } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { cx } from "@/components/ui";

export type Theme = "light" | "dark";

const STORAGE_KEY = "tilicho-theme";

/**
 * Runs before first paint, inline in <head>. A React effect would be too late —
 * the page would paint light, then snap to dark, on every single load.
 *
 * Kept deliberately tiny and dependency-free because it is a blocking script.
 */
export const THEME_SCRIPT = `(function(){try{
var s=localStorage.getItem(${JSON.stringify(STORAGE_KEY)});
var t=(s==="light"||s==="dark")?s:(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");
document.documentElement.setAttribute("data-theme",t);
}catch(e){document.documentElement.setAttribute("data-theme","light")}})()`;

function current(): Theme {
  if (typeof document === "undefined") return "light";
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

function apply(theme: Theme) {
  document.documentElement.setAttribute("data-theme", theme);
  // Tell the sandboxed document too. It is on another origin and cannot read
  // our stylesheet, so the theme has to be handed to it explicitly.
  document.querySelectorAll("iframe").forEach((frame) => {
    frame.contentWindow?.postMessage(
      { source: "workshop-host", type: "SET_THEME", payload: { theme } },
      "*",
    );
  });
}

/** Read and set the one global theme. */
export function useTheme() {
  // Starts light on the server and is corrected on mount, because the real
  // value only exists in the browser. `suppressHydrationWarning` on <html>
  // covers the attribute the inline script has already written.
  const [theme, setTheme] = useState<Theme>("light");

  useEffect(() => {
    setTheme(current());
  }, []);

  useEffect(() => {
    // Only follow the OS while the user has not expressed a preference.
    if (typeof localStorage !== "undefined" && localStorage.getItem(STORAGE_KEY)) return;
    // Not every environment that runs this code is a browser — jsdom, for one,
    // has no matchMedia. Following the OS is a nicety; crashing is not.
    if (typeof window.matchMedia !== "function") return;
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    function onChange(e: MediaQueryListEvent) {
      const next: Theme = e.matches ? "dark" : "light";
      apply(next);
      setTheme(next);
    }
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);

  const set = useCallback((next: Theme) => {
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* private mode — the theme still applies, it just will not persist */
    }
    apply(next);
    setTheme(next);
  }, []);

  return { theme, setTheme: set, toggle: () => set(theme === "dark" ? "light" : "dark") };
}

/**
 * The control itself. Both states are always visible rather than one icon that
 * toggles: an icon that shows the *other* state is a coin-flip every time.
 */
export function ThemeToggle({ className }: { className?: string }) {
  const { theme, setTheme } = useTheme();

  return (
    <div
      role="radiogroup"
      aria-label="Colour theme"
      className={cx("inline-flex border border-line", className)}
    >
      {(["light", "dark"] as Theme[]).map((option) => (
        <button
          key={option}
          role="radio"
          aria-checked={theme === option}
          aria-label={`${option} theme`}
          onClick={() => setTheme(option)}
          className={cx(
            "meta px-3 py-2 uppercase tracking-[0.14em] transition-colors",
            theme === option
              ? "bg-text-hi text-surface"
              : "text-text-mute hover:text-text-hi",
          )}
        >
          {option === "light" ? "Light" : "Dark"}
        </button>
      ))}
    </div>
  );
}

/**
 * The toggle for screens with no app bar to put it in.
 *
 * Staff screens get it from AppChrome. The two surfaces pointed at a room —
 * Stage Mode on a projector, Participant Mode with its fixed bottom bar — get
 * nothing: the theme still applies, but nobody changes it mid-presentation and
 * a stray widget on a 3-metre screen is worse than a missing one. That leaves
 * the entry screens, where it floats.
 */
export function GlobalThemeToggle() {
  const pathname = usePathname();
  const entryScreen = pathname.startsWith("/join") || pathname.startsWith("/invite");
  if (!entryScreen) return null;

  return <ThemeToggle className="fixed bottom-5 right-5 z-30 bg-surface-2" />;
}
