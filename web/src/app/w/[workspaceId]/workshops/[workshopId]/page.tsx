"use client";

/**
 * Inside a workshop.
 *
 * This used to open an editor with no sense of what to do first. It now walks
 * three steps — ask one question, take whatever material exists, run the
 * research — and only then offers the experience.
 *
 * Two rules keep it legible: one section is shown at a time, and the sticky
 * summary always states exactly one next action. It sits on the paper surface
 * because this is preparation; ink is for Stage and Participant modes.
 */

import Link from "next/link";
import { use, useCallback, useEffect, useRef, useState } from "react";
import { ExperienceStep } from "@/components/ExperienceStep";
import { Button, ErrorNote, StatusPill, cx } from "@/components/ui";
import {
  ApiError,
  type ResearchField,
  type Setup,
  type Workshop,
  type WorkshopDocument,
  api,
  uploadWorkshopSource,
} from "@/lib/api";

type OpenStep = "focus" | "research" | "experience";

const STEPS: { key: OpenStep; label: string }[] = [
  { key: "focus", label: "Focus" },
  { key: "research", label: "Research" },
  { key: "experience", label: "Experience" },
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

  const act = useCallback(
    async (fn: () => Promise<unknown>) => {
      setBusy(true);
      setError(null);
      try {
        await fn();
        const next = await refresh();
        setOpen(next.step === "done" ? "experience" : next.step);
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "That did not work.");
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );

  if (!setup || !workshop) {
    return (
      <main className="shell py-[116px]">
        <p className="meta text-text-mute-light">{error ?? "Loading…"}</p>
      </main>
    );
  }

  const reached = setup.step === "done" ? 3 : STEPS.findIndex((s) => s.key === setup.step);

  return (
    <main className="pb-[116px]">
      <header className="shell pt-[78px]">
        <Link
          href={`/w/${workspaceId}`}
          className="meta uppercase text-text-mute-light hover:text-signal"
        >
          ← Workspace
        </Link>
        <div className="mt-6 flex flex-wrap items-end justify-between gap-6">
          <h1 className="display-1 text-text-hi-light">{workshop.title}</h1>
          <StatusPill status={workshop.status} />
        </div>

        <nav className="mt-12 flex flex-wrap gap-10 border-t border-paper-line pt-6">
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
                  current ? "text-text-hi-light" : "text-text-mute-light hover:text-signal",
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
          open === "experience" && setup.has_experience ? "" : "lg:grid-cols-[1fr_320px]",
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
          {open === "experience" ? (
            <ExperienceStep
              base={base}
              setup={setup}
              workshop={workshop}
              busy={busy}
              act={act}
            />
          ) : null}
          {error ? <ErrorNote>{error}</ErrorNote> : null}
        </div>

        {open === "experience" && setup.has_experience ? null : (
        <Summary
          workshop={workshop}
          setup={setup}
          sources={sources.length}
          workspaceId={workspaceId}
          workshopId={workshopId}
          busy={busy}
          act={act}
          base={base}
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
    <section className="border border-paper-line bg-paper-2 p-8 sm:p-10">
      <p className="meta uppercase text-text-mute-light">{number}</p>
      <h2 className="display-2 mt-3 text-text-hi-light">{title}</h2>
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
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => setFocus(setup.focus ?? ""), [setup.focus]);

  return (
    <Section
      number="01"
      title="What should the research cover?"
      lede="One sentence is enough. Add anything you already have — notes you can paste, or files the customer sent."
    >
      <label className="sr-only" htmlFor="focus">
        Research focus
      </label>
      <textarea
        id="focus"
        className="w-full border-b border-paper-line bg-transparent py-3 text-[18px] text-text-hi-light outline-none transition-colors placeholder:text-text-mute-light focus:border-signal"
        rows={3}
        value={focus}
        onChange={(e) => setFocus(e.target.value)}
        placeholder="Where AI could shorten their order-to-cash cycle"
      />

      <div className="mt-10 border-t border-paper-line pt-8">
        <p className="meta uppercase text-text-mute-light">
          Material {sources.length > 0 ? `· ${sources.length}` : "· optional"}
        </p>

        {sources.length > 0 ? (
          <ul className="mt-4">
            {sources.map((source) => (
              <li
                key={source.id}
                className="flex items-baseline justify-between gap-4 border-b border-paper-line py-3"
              >
                <span className="text-[15px] text-text-hi-light">{source.filename}</span>
                <button
                  onClick={() => act(() => api.del(`${base}/sources/${source.id}`))}
                  className="meta uppercase text-text-mute-light hover:text-signal"
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        ) : null}

        <div className="mt-6 flex flex-wrap gap-6">
          <input
            ref={fileInput}
            type="file"
            className="hidden"
            accept=".pdf,.docx,.txt,.md,text/plain,text/markdown,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              void act(async () => {
                await uploadWorkshopSource(workspaceId, workshopId, file);
                if (fileInput.current) fileInput.current.value = "";
              });
            }}
          />
          <button
            onClick={() => fileInput.current?.click()}
            className="meta uppercase text-text-lo-light hover:text-signal"
            disabled={busy}
          >
            Upload a file →
          </button>
          <button
            onClick={() => setPasteOpen((v) => !v)}
            className="meta uppercase text-text-lo-light hover:text-signal"
          >
            {pasteOpen ? "Cancel" : "Paste text →"}
          </button>
        </div>

        {pasteOpen ? (
          <div className="mt-6">
            <textarea
              className="w-full border border-paper-line bg-paper p-4 text-[15px] text-text-hi-light outline-none focus:border-signal"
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
            <li key={field.path} className="border-b border-paper-line py-5">
              <p className="meta uppercase text-text-mute-light">
                {field.path.replace(/_/g, " ")}
                {field.source === "human" ? (
                  <span className="ml-3 text-signal-deep">edited</span>
                ) : null}
              </p>
              <p className="measure mt-2 text-[16px] text-text-hi-light">{field.value}</p>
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
        <p className="display-3 text-text-hi-light">Researching…</p>
      ) : (
        <>
          {setup.research_error ? <ErrorNote>{setup.research_error}</ErrorNote> : null}
          <p className="measure-lede text-text-lo-light">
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
}: {
  workshop: Workshop;
  setup: Setup;
  sources: number;
  workspaceId: string;
  workshopId: string;
  busy: boolean;
  act: (fn: () => Promise<unknown>) => Promise<void>;
  base: string;
}) {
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
      <div className="border border-paper-line bg-paper-2 p-7">
        <p className="meta uppercase text-text-mute-light">Workshop</p>
        <p className="display-3 mt-3 text-text-hi-light">{workshop.title}</p>

        <dl className="mt-6 space-y-3 border-t border-paper-line pt-6">
          <Row label="Join code" value={workshop.join_code} />
          <Row
            label="Scheduled"
            value={
              workshop.scheduled_at
                ? new Date(workshop.scheduled_at).toLocaleDateString(undefined, {
                    day: "numeric",
                    month: "short",
                  })
                : "Not set"
            }
          />
          <Row label="Versions" value={String(setup.versions)} />
        </dl>

        <ul className="mt-6 space-y-2 border-t border-paper-line pt-6">
          {checks.map((check) => (
            <li key={check.label} className="flex items-baseline gap-3 text-[14px]">
              <span className={check.done ? "text-telemetry" : "text-text-mute-light"}>
                {check.done ? "✓" : "○"}
              </span>
              <span className={check.done ? "text-text-hi-light" : "text-text-mute-light"}>
                {check.label}
              </span>
            </li>
          ))}
        </ul>

        <div className="mt-8">
          {nextAction ? (
            <p className="meta text-text-mute-light">Next: {nextAction}</p>
          ) : (
            <Link
              href={`/w/${workspaceId}/workshops/${workshopId}/run`}
              className="meta block text-center uppercase text-text-lo-light hover:text-signal"
            >
              Open run console →
            </Link>
          )}
        </div>
      </div>

      {setup.step === "done" ? (
        <Link
          href={`/w/${workspaceId}/workshops/${workshopId}/stage`}
          className="meta mt-4 block text-center uppercase text-text-mute-light hover:text-signal"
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
      <dt className="meta uppercase text-text-mute-light">{label}</dt>
      <dd className="meta text-text-hi-light">{value}</dd>
    </div>
  );
}
