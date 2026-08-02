"use client";

/**
 * Choosing when a workshop runs.
 *
 * This replaces a bare <input type="datetime-local">, which had three problems
 * worth fixing: it renders as a different widget in every browser, it hides the
 * date and the time behind one opaque field, and it never says what you have
 * actually chosen — an organizer typing 09/14/2026 has no confirmation that
 * they picked a Monday, or what time the session would end.
 *
 * So: separate date and time fields (still native, so mobile gets the OS
 * pickers and keyboards for free), shortcuts for the answers people actually
 * give, and a line that reads back the whole window in words, in the
 * organizer's own timezone, before anything is saved.
 *
 * There is no calendar widget here on purpose. A hand-rolled one is a large
 * amount of code to get keyboard and screen-reader behaviour right, and the
 * native date input already has both.
 */

import { useMemo } from "react";
import { Field, cx, inputStyles } from "@/components/ui";

export const DURATIONS = [
  { minutes: 60, label: "1h" },
  { minutes: 90, label: "90m" },
  { minutes: 120, label: "2h" },
  { minutes: 180, label: "3h" },
  { minutes: 240, label: "4h" },
  { minutes: 480, label: "Day" },
];

/** Start times a workshop actually begins at. */
const TIMES = ["09:00", "09:30", "10:00", "11:00", "13:00", "14:00"];

const pad = (n: number) => String(n).padStart(2, "0");

/** A local calendar date as YYYY-MM-DD — never via toISOString, which is UTC. */
export function dateKey(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Split a stored instant into the date and time fields, in the viewer's zone. */
export function splitLocal(iso: string | null): { date: string; time: string } {
  if (!iso) return { date: "", time: "" };
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return { date: "", time: "" };
  return { date: dateKey(d), time: `${pad(d.getHours())}:${pad(d.getMinutes())}` };
}

/**
 * Compose the two fields back into an instant.
 *
 * `new Date("2026-09-14T10:00")` — no zone suffix — is parsed as local time,
 * which is exactly what the organizer typed. Adding a "Z" here would silently
 * shift every workshop by the viewer's offset.
 */
export function combineLocal(date: string, time: string): string | null {
  if (!date) return null;
  const d = new Date(`${date}T${time || "09:00"}`);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

/** What the organizer is about to save, in words. */
export function describeWindow(date: string, time: string, minutes: number): string | null {
  const iso = combineLocal(date, time);
  if (!iso) return null;
  const starts = new Date(iso);
  const ends = new Date(starts.getTime() + minutes * 60_000);
  const day = starts.toLocaleDateString(undefined, {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
  const clock = (d: Date) =>
    d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  const crossesMidnight = ends.getDate() !== starts.getDate();
  return `${day}, ${clock(starts)} – ${clock(ends)}${crossesMidnight ? " the next day" : ""}`;
}

function shortcuts(today: Date) {
  const day = (offset: number) => {
    const d = new Date(today);
    d.setDate(d.getDate() + offset);
    return d;
  };
  // Days until the coming Monday. 0 would mean "today", so a Monday jumps a week.
  const toMonday = (8 - today.getDay()) % 7 || 7;
  return [
    { label: "Today", date: dateKey(today) },
    { label: "Tomorrow", date: dateKey(day(1)) },
    { label: "Next Mon", date: dateKey(day(toMonday)) },
  ];
}

export function WhenPicker({
  date,
  time,
  minutes,
  onChange,
  layout = "row",
}: {
  date: string;
  time: string;
  minutes: number;
  onChange: (next: { date: string; time: string; minutes: number }) => void;
  layout?: "row" | "stacked";
}) {
  // Date.now() at render would make this component re-derive on every keystroke
  // and drift across midnight mid-edit. One reading, held for the session.
  const days = useMemo(() => shortcuts(new Date()), []);
  const zone = useMemo(() => {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone;
    } catch {
      return null;
    }
  }, []);

  const preview = describeWindow(date, time, minutes);
  const set = (patch: Partial<{ date: string; time: string; minutes: number }>) =>
    onChange({ date, time, minutes, ...patch });

  return (
    <div>
      <div className={cx("grid gap-5", layout === "row" && "sm:grid-cols-2")}>
        <div>
          <Field label="Date">
            <input
              type="date"
              className={inputStyles}
              value={date}
              min={dateKey(new Date())}
              onChange={(e) => set({ date: e.target.value })}
              aria-label="Date"
            />
          </Field>
          <div className="mt-3 flex flex-wrap gap-2">
            {days.map((shortcut) => (
              <Chip
                key={shortcut.label}
                selected={date === shortcut.date}
                onClick={() => set({ date: shortcut.date })}
              >
                {shortcut.label}
              </Chip>
            ))}
          </div>
        </div>

        <div>
          <Field label="Start time">
            <input
              type="time"
              className={inputStyles}
              value={time}
              onChange={(e) => set({ time: e.target.value })}
              aria-label="Start time"
            />
          </Field>
          <div className="mt-3 flex flex-wrap gap-2">
            {TIMES.map((option) => (
              <Chip key={option} selected={time === option} onClick={() => set({ time: option })}>
                {option}
              </Chip>
            ))}
          </div>
        </div>
      </div>

      <fieldset className="mt-6">
        <legend className="kicker mb-3 text-text-mute">Runs for</legend>
        <div className="flex flex-wrap gap-2">
          {DURATIONS.map((option) => (
            <Chip
              key={option.minutes}
              selected={minutes === option.minutes}
              onClick={() => set({ minutes: option.minutes })}
            >
              {option.label}
            </Chip>
          ))}
        </div>
      </fieldset>

      {/* The whole point: say what was chosen, before it is saved. */}
      <div className="mt-6 border-t border-line pt-4" aria-live="polite">
        {preview ? (
          <>
            <p className="text-[14px] text-text-hi">{preview}</p>
            <p className="meta mt-1 text-text-mute">
              {zone ? `${zone} · attendees see it in their own timezone` : "Your local time"}
            </p>
          </>
        ) : (
          <p className="meta text-text-mute">Pick a date to set the session window.</p>
        )}
      </div>
    </div>
  );
}

function Chip({
  selected,
  onClick,
  children,
}: {
  selected: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={cx(
        "meta border px-3 py-2 uppercase tracking-[0.06em] transition-colors",
        // Selection reads as ink, not red. The red moment on these screens
        // belongs to the primary action, not to a chip.
        selected
          ? "border-text-hi bg-text-hi text-surface"
          : "border-line text-text-mute hover:border-text-mute hover:text-text-hi",
      )}
    >
      {children}
    </button>
  );
}
