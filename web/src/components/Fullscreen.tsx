"use client";

/**
 * Filling the screen with the workshop.
 *
 * Wanted by both principals for different reasons: an attendee on a phone gets
 * back the third of the screen the browser chrome was using, and a facilitator
 * on a projector gets rid of a tab bar the room can read.
 *
 * The button hides itself where the API does not exist rather than failing on
 * press — iOS Safari refuses `requestFullscreen` on anything that is not a
 * <video>, and a control that does nothing is worse than no control.
 *
 * State comes from the `fullscreenchange` event, never from what we last asked
 * for. Escape and the browser's own chrome leave fullscreen without telling us,
 * and a button that then reads "Exit" is lying.
 */

import { useCallback, useEffect, useState } from "react";
import { cx } from "@/components/ui";

type Target = { current: HTMLElement | null } | undefined;

export function useFullscreen(target?: Target) {
  const [active, setActive] = useState(false);
  const [supported, setSupported] = useState(false);

  useEffect(() => {
    setSupported(
      typeof document !== "undefined" &&
        (document.fullscreenEnabled ?? false) &&
        typeof document.documentElement.requestFullscreen === "function",
    );
  }, []);

  useEffect(() => {
    function sync() {
      setActive(Boolean(document.fullscreenElement));
    }
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, []);

  const toggle = useCallback(async () => {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else {
        await (target?.current ?? document.documentElement).requestFullscreen();
      }
    } catch {
      // Denied by the browser — a gesture it did not like, or a permissions
      // policy. Nothing to tell the user that they cannot already see.
    }
  }, [target]);

  return { active, supported, toggle };
}

export function FullscreenButton({
  target,
  className,
  label = "Full screen",
}: {
  /** The element to fill the screen with. Defaults to the whole page. */
  target?: Target;
  className?: string;
  label?: string;
}) {
  const { active, supported, toggle } = useFullscreen(target);

  if (!supported) return null;

  return (
    <button
      onClick={toggle}
      aria-pressed={active}
      className={cx(
        "meta inline-flex items-center gap-2 uppercase tracking-[0.14em] transition-colors",
        className,
      )}
    >
      {active ? "Exit full screen" : label}
      <span aria-hidden>{active ? "↙" : "⤢"}</span>
    </button>
  );
}
