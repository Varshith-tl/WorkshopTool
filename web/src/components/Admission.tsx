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
import { WhenPicker, combineLocal, splitLocal } from "@/components/WhenPicker";
import { Button, ErrorNote, cx } from "@/components/ui";
import { type Admission, type ClosedReason, type Workshop, api } from "@/lib/api";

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
    { value: "enabled", label: "Enabled" },
    { value: "scheduled", label: "Scheduled" },
    { value: "disabled", label: "Disabled" },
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

  // The server decides the reason, the same as it decides whether the door is
  // open. Working it back out from a status, a slot and an override was how
  // the organizer's screen and the attendee's door came to disagree.
  const why: Record<ClosedReason, string> = {
    not_launched: "Not launched yet",
    disabled_by_organizer: "Disabled by you",
    before_the_window: "Before the scheduled time",
    after_the_window: "After the scheduled time",
  };

  return (
    <span className="meta uppercase text-text-mute">
      Closed · {workshop.closed_reason ? why[workshop.closed_reason] : "Closed"}
    </span>
  );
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
  const initial = splitLocal(workshop.scheduled_at);
  const [when, setWhen] = useState({
    date: initial.date,
    time: initial.time || "10:00",
    minutes: workshop.duration_minutes ?? 180,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const base = `/api/v1/workspaces/${workshop.workspace_id}/workshops/${workshop.id}`;

  async function save(clear = false) {
    setBusy(true);
    setError(null);
    try {
      onChange(
        await api.put<Workshop>(`${base}/schedule`, {
          scheduled_at: clear ? null : combineLocal(when.date, when.time),
          duration_minutes: clear || !when.date ? null : when.minutes,
        }),
      );
      if (clear) setWhen((w) => ({ ...w, date: "" }));
    } catch {
      setError("Could not save the schedule.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <WhenPicker {...when} onChange={setWhen} layout={layout} />

      <div className="mt-6 flex flex-wrap items-center gap-6">
        <Button variant="ghost" disabled={busy || !when.date} onClick={() => save()}>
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
