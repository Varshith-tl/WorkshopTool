"use client";

/**
 * Step 04 — what the room will do.
 *
 * Polls and lab exercises are written days before the workshop, not invented
 * while standing in front of a room. They used to exist only in the run
 * console, which meant the one moment you had no time to write them was the
 * only moment you could.
 *
 * These are the same components the run console drives, on purpose. Preparing a
 * poll and launching one are the same object at two moments, and a second
 * "authoring" version of each panel would drift from the thing that actually
 * runs.
 *
 * Nothing here is required. A workshop with no polls is a workshop, so this
 * step never blocks the others.
 */

import { useCallback, useEffect, useState } from "react";
import { LabTab, PollsTab } from "@/components/RunPanels";
import { cx } from "@/components/ui";
import {
  type Exercise,
  type ExerciseProgress,
  type Poll,
  api,
} from "@/lib/api";

type Surface = "polls" | "lab";

const SURFACES: { key: Surface; label: string; lede: string }[] = [
  {
    key: "polls",
    label: "Polls",
    lede: "Written now, launched from the run console when you want the room to answer.",
  },
  {
    key: "lab",
    label: "AI Lab",
    // Deliberately not repeating the "no prompt is proxied" promise — LabTab
    // states it where the exercises are, and saying it twice on one screen
    // reads as protesting.
    lede: "Written now, started from the run console when you want the room to try it.",
  },
];

export function SessionStep({
  base,
  busy,
  act,
}: {
  base: string;
  busy: boolean;
  // Returns whatever the page reloaded; SessionStep does not care what.
  act: (fn: () => Promise<unknown>) => Promise<unknown>;
}) {
  const [surface, setSurface] = useState<Surface>("polls");
  const [polls, setPolls] = useState<Poll[]>([]);
  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [progress, setProgress] = useState<ExerciseProgress[]>([]);

  const load = useCallback(async () => {
    const [p, e, pr] = await Promise.all([
      api.get<Poll[]>(`${base}/polls`).catch(() => []),
      api.get<Exercise[]>(`${base}/exercises`).catch(() => []),
      api.get<ExerciseProgress[]>(`${base}/exercises/progress`).catch(() => []),
    ]);
    setPolls(p);
    setExercises(e);
    setProgress(pr);
  }, [base]);

  useEffect(() => {
    void load();
  }, [load]);

  // The run console's act() reloads its own state; here it has to reload ours,
  // otherwise a poll written on this screen would not appear until a refresh.
  const runAndReload = useCallback(
    async (fn: () => Promise<unknown>) => {
      await act(fn);
      await load();
    },
    [act, load],
  );

  const current = SURFACES.find((s) => s.key === surface)!;

  return (
    <section className="border border-line bg-surface-2 p-8 sm:p-10">
      <div className="flex items-baseline gap-4">
        <span className="meta text-text-mute">04</span>
        <h2 className="display-2 text-text-hi">What the room will do</h2>
      </div>
      <p className="measure-lede mt-4">
        Prepare the interactive parts now. You drive them from the run console on the day —
        nothing here is visible to attendees until you launch it.
      </p>

      <nav className="mt-10 flex gap-8 border-b border-line pb-4">
        {SURFACES.map((entry) => (
          <button
            key={entry.key}
            onClick={() => setSurface(entry.key)}
            aria-current={entry.key === surface ? "true" : undefined}
            className={cx(
              "meta uppercase tracking-[0.14em] transition-colors",
              entry.key === surface ? "text-text-hi" : "text-text-mute hover:text-text-hi",
            )}
          >
            {entry.label}
            <span className="ml-2 text-text-mute">
              {entry.key === "polls" ? polls.length : exercises.length}
            </span>
          </button>
        ))}
      </nav>

      <p className="measure-lede mt-6 text-text-mute">{current.lede}</p>

      <div className={cx("mt-8", busy && "pointer-events-none opacity-60")}>
        {surface === "polls" ? (
          <PollsTab base={base} polls={polls} act={runAndReload} />
        ) : (
          <LabTab base={base} exercises={exercises} progress={progress} act={runAndReload} />
        )}
      </div>
    </section>
  );
}
