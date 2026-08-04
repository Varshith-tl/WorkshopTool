"use client";

/**
 * Inside a workshop.
 *
 * This used to open an editor with no sense of what to do first. It now walks
 * four steps — ask one question, take whatever material exists, run the
 * research, build the experience — and then, optionally, prepare what the room
 * will actually do: the polls and the lab exercises.
 *
 * Two rules keep it legible: one section is shown at a time, and the sticky
 * summary always states exactly one next action.
 */

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import { ExperienceStep } from "@/components/ExperienceStep";
import { SessionStep } from "@/components/SessionStep";
import {
  AdmissionState,
  AdmissionSwitch,
  ScheduleForm,
  formatWindow,
} from "@/components/Admission";
import { SourceDropzone, formatSize } from "@/components/SourceDropzone";
import { Button, ErrorNote, Field, StatusPill, cx, inputStyles } from "@/components/ui";
import {
  ApiError,
  type ResearchField,
  type Setup,
  type Workshop,
  type WorkshopDocument,
  api,
  uploadWorkshopSource,
} from "@/lib/api";

type OpenStep = "focus" | "research" | "experience" | "session";

const STEPS: { key: OpenStep; label: string }[] = [
  { key: "focus", label: "Focus" },
  { key: "research", label: "Research" },
  { key: "experience", label: "Experience" },
  // Optional, and last on purpose: you can run a workshop with no polls, but
  // you cannot run one with no experience.
  { key: "session", label: "Session" },
];

export default function WorkshopPage({
  params,
}: {
  params: Promise<{ workspaceId: string; workshopId: string }>;
}) {
  const { workspaceId, workshopId } = use(params);
  const base = `/api/v1/workspaces/${workspaceId}/workshops/${workshopId}`;

  const [workshop, setWorkshop] = useState<Workshop | null>(null);
  const [setup, setSetup] = useState<Setup | null>(null);
  const [sources, setSources] = useState<WorkshopDocument[]>([]);
  const [open, setOpen] = useState<OpenStep>("focus");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const [w, s, d] = await Promise.all([
      api.get<Workshop>(base),
      api.get<Setup>(`${base}/setup`),
      api.get<WorkshopDocument[]>(`${base}/sources`).catch(() => []),
    ]);
    setWorkshop(w);
    setSetup(s);
    setSources(d);
    return s;
  }, [base]);

  useEffect(() => {
    refresh()
      .then((s) => setOpen(s.step === "done" ? "experience" : s.step))
      .catch((e: ApiError) => setError(e.message));
  }, [refresh]);

  /** Do the thing, reload, and stay where you are. */
  const run = useCallback(
    async (fn: () => Promise<unknown>) => {
      setBusy(true);
      setError(null);
      try {
        await fn();
        return await refresh();
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "That did not work.");
        return null;
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  /**
   * The same, but follow the setup forward afterwards. Only the steps that
   * move the workshop along use this — writing a poll in step 04 must not
   * throw the organizer back to step 03 because `setup.step` says "done".
   */
  const act = useCallback(
    async (fn: () => Promise<unknown>) => {
      const next = await run(fn);
      if (next) setOpen(next.step === "done" ? "experience" : next.step);
    },
    [run],
  );

  if (!setup || !workshop) {
    return (
      <main className="shell py-[116px]">
        <p className="meta text-text-mute">{error ?? "Loading…"}</p>
      </main>
    );
  }

  const reached = setup.step === "done" ? 3 : STEPS.findIndex((s) => s.key === setup.step);

  return (
    <main className="pb-[116px]">
      <header className="shell pt-[78px]">
        <Link
          href={`/w/${workspaceId}`}
          className="meta uppercase text-text-mute hover:text-signal"
        >
          ← Workspace
        </Link>
        <div className="mt-6 flex flex-wrap items-end justify-between gap-6">
          <h1 className="display-1 text-text-hi">{workshop.title}</h1>
          <StatusPill status={workshop.status} />
        </div>

        <nav className="mt-12 flex flex-wrap gap-10 border-t border-line pt-6">
          {STEPS.map((entry, index) => {
            const done = index < reached;
            const current = entry.key === open;
            return (
              <button
                key={entry.key}
                onClick={() => setOpen(entry.key)}
                aria-current={current ? "step" : undefined}
                className={cx(
                  "meta uppercase tracking-[0.18em] transition-colors",
                  current ? "text-text-hi" : "text-text-mute hover:text-signal",
                )}
              >
                <span className="mr-2">{String(index + 1).padStart(2, "0")}</span>
                {entry.label}
                {done ? <span className="ml-2 text-telemetry">✓</span> : null}
              </button>
            );
          })}
        </nav>
      </header>

      <div
        className={cx(
          "shell mt-12 grid gap-12",
          (open === "experience" && setup.has_experience) || open === "session"
            ? ""
            : "lg:grid-cols-[1fr_320px]",
        )}
      >
        <div>
          {open === "focus" ? (
            <FocusStep
              base={base}
              setup={setup}
              sources={sources}
              busy={busy}
              act={act}
              workspaceId={workspaceId}
              workshopId={workshopId}
            />
          ) : null}
          {open === "research" ? (
            <ResearchStep base={base} setup={setup} busy={busy} act={act} />
          ) : null}
          {open === "session" ? <SessionStep base={base} busy={busy} act={run} /> : null}
          {open === "experience" ? (
            <ExperienceStep
              base={base}
              setup={setup}
              workshop={workshop}
              busy={busy}
              act={act}
              onWorkshopChange={setWorkshop}
            />
          ) : null}
          {error ? <ErrorNote>{error}</ErrorNote> : null}
        </div>

        {(open === "experience" && setup.has_experience) || open === "session" ? null : (
        <Summary
          workshop={workshop}
          setup={setup}
          sources={sources.length}
          workspaceId={workspaceId}
          workshopId={workshopId}
          busy={busy}
          act={act}
          base={base}
          onWorkshopChange={setWorkshop}
        />
        )}
      </div>
    </main>
  );
}

function Section({
  number,
  title,
  lede,
  children,
}: {
  number: string;
  title: string;
  lede?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="border border-line bg-surface-2 p-8 sm:p-10">
      <div className="flex items-baseline gap-4">
        <span className="meta text-text-mute">{number}</span>
        <h2 className="display-2 text-text-hi">{title}</h2>
      </div>
      {lede ? <p className="measure-lede mt-4">{lede}</p> : null}
      <div className="mt-10">{children}</div>
    </section>
  );
}

// --- 01 Focus ---------------------------------------------------------------

function FocusStep({
  base,
  setup,
  sources,
  busy,
  act,
  workspaceId,
  workshopId,
}: {
  base: string;
  setup: Setup;
  sources: WorkshopDocument[];
  busy: boolean;
  act: (fn: () => Promise<unknown>) => Promise<void>;
  workspaceId: string;
  workshopId: string;
}) {
  const [focus, setFocus] = useState(setup.focus ?? "");
  const [paste, setPaste] = useState("");
  const [pasteOpen, setPasteOpen] = useState(false);

  useEffect(() => setFocus(setup.focus ?? ""), [setup.focus]);

  // Dropping five files should add five. They go up one at a time so that one
  // rejected file does not take the other four down with it.
  async function upload(files: File[]) {
    await act(async () => {
      for (const file of files) {
        await uploadWorkshopSource(workspaceId, workshopId, file);
      }
    });
  }

  return (
    <Section
      number="01"
      title="What should the research cover?"
      lede="One sentence is enough. Add anything you already have — notes you can paste, or files the customer sent."
    >
      <Field label="Research focus" hint="One sentence. This is what the research goes looking for.">
        <textarea
          id="focus"
          className={`${inputStyles} min-h-[92px] resize-none`}
          rows={3}
          value={focus}
          onChange={(e) => setFocus(e.target.value)}
          placeholder="Where AI could shorten their order-to-cash cycle"
        />
      </Field>

      <div className="mt-10 border-t border-line pt-8">
        <p className="kicker mb-4 text-text-mute">
          Material {sources.length > 0 ? `· ${sources.length}` : "· optional"}
        </p>

        {sources.length > 0 ? (
          <ul className="mb-6 border-t border-line">
            {sources.map((source) => (
              <li
                key={source.id}
                className="flex items-baseline justify-between gap-4 border-b border-line py-3"
              >
                <span className="text-[15px] text-text-hi">{source.filename}</span>
                <span className="flex items-baseline gap-5">
                  <span className="meta text-text-mute">{formatSize(source.size_bytes)}</span>
                  <button
                    onClick={() => act(() => api.del(`${base}/sources/${source.id}`))}
                    className="meta uppercase text-text-mute hover:text-signal"
                  >
                    Remove
                  </button>
                </span>
              </li>
            ))}
          </ul>
        ) : null}

        <SourceDropzone onFiles={upload} busy={busy} />

        <button
          onClick={() => setPasteOpen((v) => !v)}
          className="meta mt-5 uppercase text-text-lo hover:text-signal"
        >
          {pasteOpen ? "Cancel" : "Or paste text instead →"}
        </button>

        {pasteOpen ? (
          <div className="mt-5">
            <textarea
              className={`${inputStyles} min-h-[150px] resize-none`}
              rows={6}
              value={paste}
              onChange={(e) => setPaste(e.target.value)}
              placeholder="Paste call notes, an email, anything they sent…"
              aria-label="Paste text"
            />
            <Button
              variant="ghost"
              className="mt-4"
              disabled={!paste.trim() || busy}
              onClick={() =>
                act(async () => {
                  await api.post(`${base}/sources/text`, {
                    title: `Pasted notes ${new Date().toLocaleDateString()}`,
                    text: paste.trim(),
                  });
                  setPaste("");
                  setPasteOpen(false);
                })
              }
            >
              Add as material →
            </Button>
          </div>
        ) : null}
      </div>

      <Button
        className="mt-10"
        disabled={!focus.trim() || busy}
        onClick={() => act(() => api.put(`${base}/focus`, { focus: focus.trim() }))}
      >
        {setup.focus ? "Save focus →" : "Save and continue →"}
      </Button>
    </Section>
  );
}

// --- 02 Research ------------------------------------------------------------

function ResearchStep({
  base,
  setup,
  busy,
  act,
}: {
  base: string;
  setup: Setup;
  busy: boolean;
  act: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const [fields, setFields] = useState<ResearchField[]>([]);

  useEffect(() => {
    if (setup.research_status !== "succeeded") return;
    api
      .get<ResearchField[]>(`${base}/research`)
      .then(setFields)
      .catch(() => setFields([]));
  }, [base, setup.research_status]);

  if (setup.research_status === "succeeded") {
    return (
      <Section
        number="02"
        title="What the research found"
        lede="Correct anything wrong. Your edits are kept separately from what the AI said, so nothing is lost."
      >
        <ul>
          {fields.map((field) => (
            <li key={field.path} className="border-b border-line py-5">
              <p className="meta uppercase text-text-mute">
                {field.path.replace(/_/g, " ")}
                {field.source === "human" ? (
                  <span className="ml-3 text-signal-ink">edited</span>
                ) : null}
              </p>
              <p className="measure mt-2 text-[16px] text-text-hi">{field.value}</p>
            </li>
          ))}
        </ul>
        <Button
          variant="ghost"
          className="mt-8"
          disabled={busy}
          onClick={() => act(() => api.post(`${base}/research/start`))}
        >
          Run it again →
        </Button>
      </Section>
    );
  }

  return (
    <Section
      number="02"
      title="Deep research"
      lede="We research the customer against your focus and whatever material you gave us. You review what comes back before anything is built."
    >
      {setup.research_status === "running" ? (
        <p className="display-3 text-text-hi">Researching…</p>
      ) : (
        <>
          {setup.research_error ? <ErrorNote>{setup.research_error}</ErrorNote> : null}
          <p className="measure-lede text-text-lo">
            {setup.focus ? `Focus: ${setup.focus}` : "Set a focus in step 01 first."}
          </p>
          <Button
            className="mt-8"
            disabled={!setup.focus || busy}
            onClick={() => act(() => api.post(`${base}/research/start`))}
          >
            {setup.research_error ? "Try again →" : "Start deep research →"}
          </Button>
        </>
      )}
    </Section>
  );
}

// --- sticky summary ---------------------------------------------------------

function Summary({
  workshop,
  setup,
  sources,
  workspaceId,
  workshopId,
  busy,
  act,
  base,
  onWorkshopChange,
}: {
  workshop: Workshop;
  setup: Setup;
  sources: number;
  workspaceId: string;
  workshopId: string;
  busy: boolean;
  act: (fn: () => Promise<unknown>) => Promise<void>;
  base: string;
  onWorkshopChange: (updated: Workshop) => void;
}) {
  const [scheduleOpen, setScheduleOpen] = useState(false);

  const checks = [
    { done: Boolean(setup.focus), label: "Research focus set" },
    {
      done: sources > 0,
      label: sources > 0 ? `${sources} source${sources === 1 ? "" : "s"} added` : "Material (optional)",
    },
    { done: setup.research_status === "succeeded", label: "Deep research complete" },
    { done: setup.has_experience, label: "Experience built" },
  ];

  const nextAction =
    setup.step === "focus"
      ? "Set the research focus"
      : setup.step === "research"
        ? "Run the deep research"
        : setup.step === "experience"
          ? "Build the experience"
          : null;

  return (
    <aside className="lg:sticky lg:top-10 lg:self-start">
      <div className="border border-line bg-surface-2 p-7">
        <p className="meta uppercase text-text-mute">Workshop</p>
        <p className="display-3 mt-3 text-text-hi">{workshop.title}</p>

        <dl className="mt-6 space-y-3 border-t border-line pt-6">
          <Row label="Join code" value={workshop.join_code} />
          <Row label="Versions" value={String(setup.versions)} />
        </dl>

        {/* The schedule is here, not only on step 03, because it is the one
            thing an organizer wants to check or change without walking back
            through the steps — and it has to be settable before launch.

            It gets its own boxed block rather than another hairline row: an
            11.5px mono "SET" beneath two metadata rows reads as a label, not
            a control, and people scanned straight past it. */}
        <section className="mt-6 border border-line bg-surface p-5">
          <p className="kicker text-text-mute">Schedule</p>
          <p className="mt-3 text-[15px] text-text-hi">{formatWindow(workshop)}</p>
          <div className="mt-3">
            <AdmissionState workshop={workshop} />
          </div>

          <Button
            variant="ghost"
            className="mt-5 w-full justify-center"
            onClick={() => setScheduleOpen((v) => !v)}
          >
            {/* Short enough not to wrap in the 320px sidebar — a wrapped label
                orphans the arrow on its own line. */}
            {scheduleOpen ? "Close" : workshop.scheduled_at ? "Change time →" : "Set a time →"}
          </Button>

          {scheduleOpen ? (
            <div className="mt-6 border-t border-line pt-6">
              <ScheduleForm
                layout="stacked"
                workshop={workshop}
                onChange={(updated) => {
                  onWorkshopChange(updated);
                  setScheduleOpen(false);
                }}
              />
            </div>
          ) : null}

          {workshop.status === "live" ? (
            <div className="mt-6 border-t border-line pt-6">
              <p className="kicker mb-3 text-text-mute">Attendee access</p>
              <AdmissionSwitch layout="full" workshop={workshop} onChange={onWorkshopChange} />
            </div>
          ) : null}
        </section>

        <ul className="mt-6 space-y-2 border-t border-line pt-6">
          {checks.map((check) => (
            <li key={check.label} className="flex items-baseline gap-3 text-[14px]">
              <span className={check.done ? "text-telemetry" : "text-text-mute"}>
                {check.done ? "✓" : "○"}
              </span>
              <span className={check.done ? "text-text-hi" : "text-text-mute"}>
                {check.label}
              </span>
            </li>
          ))}
        </ul>

        <div className="mt-8">
          {nextAction ? (
            <p className="meta text-text-mute">Next: {nextAction}</p>
          ) : (
            <Link
              href={`/w/${workspaceId}/workshops/${workshopId}/run`}
              className="meta block text-center uppercase text-text-lo hover:text-signal"
            >
              Open run console →
            </Link>
          )}
        </div>
      </div>

      {setup.step === "done" ? (
        <Link
          href={`/w/${workspaceId}/workshops/${workshopId}/stage`}
          className="meta mt-4 block text-center uppercase text-text-mute hover:text-signal"
        >
          Open stage ↗
        </Link>
      ) : null}
    </aside>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <dt className="meta uppercase text-text-mute">{label}</dt>
      <dd className="meta text-text-hi">{value}</dd>
    </div>
  );
}
