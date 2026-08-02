"use client";

/**
 * Adding a workshop: new, or connected to earlier sessions.
 *
 * A connected workshop names earlier workshops in this workspace. Its research
 * starts from what those sessions established rather than a blank page, so the
 * agent researches the delta instead of restating what the customer already
 * told us.
 *
 * Sources are same-workspace only. A workspace is one customer engagement, so
 * connecting across workspaces would mean one customer's research informing
 * another's workshop.
 */

import { useState } from "react";
import { fromLocalInput } from "@/components/Admission";
import { Button, ErrorNote, Field, cx, inputStyles } from "@/components/ui";
import { ApiError, type Workshop, api } from "@/lib/api";

type Origin = "new" | "connected";

const DURATIONS = [
  { minutes: 60, label: "1 hour" },
  { minutes: 90, label: "90 min" },
  { minutes: 180, label: "3 hours" },
  { minutes: 240, label: "4 hours" },
  { minutes: 480, label: "Full day" },
];

export function AddWorkshop({
  workspaceId,
  existing,
  onCreated,
}: {
  workspaceId: string;
  existing: Workshop[];
  onCreated: (workshop: Workshop) => void;
}) {
  const [open, setOpen] = useState(false);
  const [origin, setOrigin] = useState<Origin>("new");
  const [title, setTitle] = useState("");
  const [sources, setSources] = useState<string[]>([]);
  const [startsAt, setStartsAt] = useState("");
  const [minutes, setMinutes] = useState(180);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function reset() {
    setOpen(false);
    setOrigin("new");
    setTitle("");
    setSources([]);
    setStartsAt("");
    setMinutes(180);
    setError(null);
  }

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<Workshop>(`/api/v1/workspaces/${workspaceId}/workshops`, {
        title: title.trim(),
        origin,
        source_workshop_ids: origin === "connected" ? sources : [],
        // Both or neither — a start with no length has no end, so the
        // window could never close.
        scheduled_at: fromLocalInput(startsAt),
        duration_minutes: startsAt ? minutes : null,
      });
      onCreated(created);
      reset();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not create the workshop.");
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <Button onClick={() => setOpen(true)}>Add workshop →</Button>
    );
  }

  const canSubmit =
    title.trim().length > 0 && (origin === "new" || sources.length > 0) && !busy;

  return (
    <form onSubmit={create} className="max-w-2xl border-t border-line pt-10">
      <fieldset>
        <legend className="kicker mb-4 text-text-mute">What kind of workshop?</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          <OriginCard
            selected={origin === "new"}
            onSelect={() => setOrigin("new")}
            title="New workshop"
            body="Start fresh. We research the customer from scratch and generate a Workshop Experience from that."
          />
          <OriginCard
            selected={origin === "connected"}
            onSelect={() => setOrigin("connected")}
            disabled={existing.length === 0}
            title="Connected workshop"
            body={
              existing.length === 0
                ? "Nothing to connect to yet — this is the first workshop in this workspace."
                : "Build on earlier sessions. We research only what has changed or was never covered, on top of what we already know."
            }
          />
        </div>
      </fieldset>

      {origin === "connected" ? (
        <fieldset className="mt-10">
          <legend className="kicker mb-1 text-text-mute">Build on which sessions?</legend>
          <p className="meta mb-4 text-text-mute">
            Their research, contributions and opportunities carry forward.
          </p>
          <ul className="border-t border-line">
            {existing.map((workshop) => {
              const chosen = sources.includes(workshop.id);
              return (
                <li key={workshop.id} className="border-b border-line">
                  <label className="flex cursor-pointer items-center gap-4 py-4">
                    <input
                      type="checkbox"
                      className="sr-only"
                      checked={chosen}
                      onChange={() =>
                        setSources((current) =>
                          chosen
                            ? current.filter((id) => id !== workshop.id)
                            : [...current, workshop.id],
                        )
                      }
                    />
                    <span
                      aria-hidden
                      className={cx(
                        "flex h-5 w-5 shrink-0 items-center justify-center border transition-colors",
                        chosen
                          ? "border-text-hi bg-text-hi text-surface"
                          : "border-line",
                      )}
                    >
                      {chosen ? "✓" : ""}
                    </span>
                    <span className="flex flex-1 flex-wrap items-baseline justify-between gap-3">
                      <span className="text-[16px] text-text-hi">{workshop.title}</span>
                      <span className="meta uppercase text-text-mute">
                        {workshop.status}
                        {workshop.origin === "connected" ? " · connected" : ""}
                      </span>
                    </span>
                  </label>
                </li>
              );
            })}
          </ul>
        </fieldset>
      ) : null}

      <div className="mt-10">
        <Field label="Workshop title" hint="You can rename it later.">
          <input
            className={inputStyles}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={
              origin === "connected"
                ? "Enterprise AI Discovery — follow-up"
                : "Enterprise AI Discovery — October"
            }
            aria-label="Workshop title"
          />
        </Field>
      </div>

      {/* Optional on purpose. A workshop being planned does not have a date
          yet, and refusing to create one without a date would just mean
          everybody types a placeholder they then forget to correct. */}
      <fieldset className="mt-10">
        <legend className="kicker mb-4 text-text-mute">When · optional</legend>
        <div className="grid gap-6 sm:grid-cols-2">
          <Field label="Starts" hint="Your local time. Attendees can only join during the session.">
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
              disabled={!startsAt}
            >
              {DURATIONS.map((d) => (
                <option key={d.minutes} value={d.minutes}>
                  {d.label}
                </option>
              ))}
            </select>
          </Field>
        </div>
      </fieldset>

      <div className="mt-8 flex flex-wrap items-center gap-6">
        <Button type="submit" disabled={!canSubmit}>
          {busy ? "Creating…" : "Create workshop →"}
        </Button>
        <button
          type="button"
          onClick={reset}
          className="meta uppercase text-text-mute hover:text-signal"
        >
          Cancel
        </button>
      </div>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </form>
  );
}

function OriginCard({
  selected,
  onSelect,
  title,
  body,
  disabled,
}: {
  selected: boolean;
  onSelect: () => void;
  title: string;
  body: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      disabled={disabled}
      aria-pressed={selected}
      className={cx(
        "border p-6 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-45",
        selected
          ? "border-text-hi"
          : "border-line hover:border-text-mute",
      )}
    >
      <span className="display-3 block text-text-hi">{title}</span>
      <span className="mt-3 block text-[15px] text-text-lo">{body}</span>
    </button>
  );
}
