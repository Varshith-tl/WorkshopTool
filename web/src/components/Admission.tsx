"use client";

/**
 * Who gets in, and when.
 *
 * Two controls that answer one question, so they sit together:
 *
 *   the schedule — a date and a length; attendees are admitted during it
 *   the switch   — Enable or Disable, which overrides the schedule either way
 *
 * `open_to_attendees` is computed by the server rather than here. Working out
 * "launched, and inside the slot, unless overridden" in two places is how the
 * organizer's screen and the attendee's door end up disagreeing.
 */

import { useState } from "react";
import { Button, ErrorNote, Field, cx, inputStyles } from "@/components/ui";
import { type Admission, type Workshop, api } from "@/lib/api";

const DURATIONS = [
  { minutes: 60, label: "1 hour" },
  { minutes: 90, label: "90 min" },
  { minutes: 180, label: "3 hours" },
  { minutes: 240, label: "4 hours" },
  { minutes: 480, label: "Full day" },
];

/** <input type="datetime-local"> speaks local wall-clock time with no zone. */
export function toLocalInput(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Back to an instant. The browser reads the value in the viewer's own zone. */
export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

export function formatWindow(workshop: Workshop): string {
  if (!workshop.scheduled_at || !workshop.scheduled_ends_at) return "Not scheduled";
  const starts = new Date(workshop.scheduled_at);
  const ends = new Date(workshop.scheduled_ends_at);
  const day = starts.toLocaleDateString(undefined, {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  const time = (d: Date) => d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  return `${day} · ${time(starts)}–${time(ends)}`;
}

/**
 * The three-way switch. "Follow schedule" is a real option, not an absence of
 * one — an organizer who forced the room open needs a way to hand control back
 * without having to remember what the schedule was.
 */
export function AdmissionSwitch({
  workshop,
  onChange,
  className,
  // Three segments at the default padding and tracking measure ~300px, which
  // is wider than the 320px summary card's content box. "full" shares the
  // available width between them instead of overflowing it.
  layout = "inline",
}: {
  workshop: Workshop;
  onChange: (updated: Workshop) => void;
  className?: string;
  layout?: "inline" | "full";
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const base = `/api/v1/workspaces/${workshop.workspace_id}/workshops/${workshop.id}`;

  async function set(admission: Admission) {
    setBusy(true);
    setError(null);
    try {
      onChange(await api.put<Workshop>(`${base}/admission`, { admission }));
    } catch {
      setError("Could not change who can get in.");
    } finally {
      setBusy(false);
    }
  }

  const options: { value: Admission; label: string }[] = [
    { value: "open", label: "Enabled" },
    { value: "scheduled", label: "Scheduled" },
    { value: "closed", label: "Disabled" },
  ];

  const full = layout === "full";

  return (
    <div className={className}>
      <div
        role="radiogroup"
        aria-label="Attendee access"
        className={cx("border border-line", full ? "flex w-full" : "inline-flex")}
      >
        {options.map((option) => (
          <button
            key={option.value}
            role="radio"
            aria-checked={workshop.admission === option.value}
            disabled={busy}
            onClick={() => set(option.value)}
            className={cx(
              "meta py-2.5 uppercase transition-colors disabled:opacity-50",
              // flex-auto, not flex-1: equal thirds give every segment the same
              // width, so the longest label overflows its own box while the
              // shortest leaves room spare. Sizing to content and sharing only
              // what is left over keeps all three inside their borders.
              full
                ? "flex-auto whitespace-nowrap px-2 text-[11px] tracking-normal"
                : "px-4 tracking-[0.14em]",
              workshop.admission === option.value
                ? "bg-text-hi text-surface"
                : "text-text-mute hover:text-text-hi",
            )}
          >
            {option.label}
          </button>
        ))}
      </div>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </div>
  );
}

/** States plainly whether the door is open, and why it is not. */
export function AdmissionState({ workshop }: { workshop: Workshop }) {
  if (workshop.open_to_attendees) {
    return (
      <span className="meta inline-flex items-center gap-2 uppercase text-telemetry">
        <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-telemetry" />
        Attendees can join
      </span>
    );
  }

  const why =
    workshop.status !== "live"
      ? "Not launched yet"
      : workshop.admission === "closed"
        ? "Disabled by you"
        : workshop.scheduled_at
          ? "Outside the scheduled time"
          : "Closed";

  return <span className="meta uppercase text-text-mute">Closed · {why}</span>;
}

export function ScheduleForm({
  workshop,
  onChange,
  // `sm:` is a viewport breakpoint, not a container one, so a two-column form
  // stays two-column inside a 320px sidebar and squashes the date field. The
  // caller knows how much room it has; this does not.
  layout = "row",
}: {
  workshop: Workshop;
  onChange: (updated: Workshop) => void;
  layout?: "row" | "stacked";
}) {
  const [startsAt, setStartsAt] = useState(toLocalInput(workshop.scheduled_at));
  const [minutes, setMinutes] = useState(workshop.duration_minutes ?? 180);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const base = `/api/v1/workspaces/${workshop.workspace_id}/workshops/${workshop.id}`;

  async function save(clear = false) {
    setBusy(true);
    setError(null);
    try {
      onChange(
        await api.put<Workshop>(`${base}/schedule`, {
          scheduled_at: clear ? null : fromLocalInput(startsAt),
          duration_minutes: clear || !startsAt ? null : minutes,
        }),
      );
      if (clear) setStartsAt("");
    } catch {
      setError("Could not save the schedule.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className={cx("grid gap-6", layout === "row" && "sm:grid-cols-2")}>
        <Field label="Starts" hint="Your local time. Attendees see it in theirs.">
          <input
            type="datetime-local"
            className={inputStyles}
            value={startsAt}
            onChange={(e) => setStartsAt(e.target.value)}
            aria-label="Start date and time"
          />
        </Field>
        <Field label="Runs for">
          <select
            className={inputStyles}
            value={minutes}
            onChange={(e) => setMinutes(Number(e.target.value))}
            aria-label="Duration"
          >
            {DURATIONS.map((d) => (
              <option key={d.minutes} value={d.minutes}>
                {d.label}
              </option>
            ))}
          </select>
        </Field>
      </div>

      <div className="mt-6 flex flex-wrap items-center gap-6">
        <Button variant="ghost" disabled={busy || !startsAt} onClick={() => save()}>
          Save schedule →
        </Button>
        {workshop.scheduled_at ? (
          <button
            onClick={() => save(true)}
            disabled={busy}
            className="meta uppercase text-text-mute hover:text-signal"
          >
            Clear
          </button>
        ) : null}
      </div>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </div>
  );
}
