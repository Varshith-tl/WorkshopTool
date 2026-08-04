"use client";

/**
 * Presenter view — the website and the room, on one screen.
 *
 * The gap this fills: Stage mode is the projector and shows only the document;
 * the run console has every control and no document. A facilitator mid-session
 * had to switch between them to see a question or launch a poll, which is a
 * thing you cannot do while talking.
 *
 * So this is the laptop screen: the same document the room is looking at, with
 * a rail beside it carrying the three things you actually do while presenting —
 * answer a question, run a poll, start an exercise. Stage mode stays exactly as
 * it was, for the projector.
 *
 * Arrow keys move the document here too, and the section index is sent into the
 * frame the same way Stage does it, so the two agree about where you are.
 */

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import { DocumentFrame, type HostMessage } from "@/components/DocumentFrame";
import { FullscreenButton } from "@/components/Fullscreen";
import {
  RAIL_TABS,
  RailCapture,
  RailLab,
  RailPolls,
  RailQuestions,
  StageControl,
  type RailTab,
} from "@/components/PresenterRail";
import { ErrorNote, cx } from "@/components/ui";
import {
  ApiError,
  type ContentUrl,
  type Exercise,
  type Poll,
  type Question,
  type Workshop,
  api,
  subscribeToEvents,
} from "@/lib/api";

export default function PresenterPage({
  params,
}: {
  params: Promise<{ workspaceId: string; workshopId: string }>;
}) {
  const { workspaceId, workshopId } = use(params);
  const base = `/api/v1/workspaces/${workspaceId}/workshops/${workshopId}`;

  const [workshop, setWorkshop] = useState<Workshop | null>(null);
  const [contentUrl, setContentUrl] = useState<string | null>(null);
  const [sections, setSections] = useState(1);
  const [index, setIndex] = useState(0);
  const [tab, setTab] = useState<RailTab>("questions");
  const [stage, setStage] = useState<"presentation" | "analysis">("presentation");
  const [questions, setQuestions] = useState<Question[]>([]);
  const [polls, setPolls] = useState<Poll[]>([]);
  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<Workshop>(base).then(setWorkshop).catch(() => {});
  }, [base]);

  // The organizer's own document. Never gated — walking into the analysis
  // ahead of the room is the reason Next and Allow are separate buttons.
  useEffect(() => {
    if (!workshop) return;
    const versionId =
      stage === "analysis" ? workshop.analysis_version_id : workshop.live_version_id;
    if (!versionId) {
      setContentUrl(null);
      setError("Publish a version before presenting — Versions, then Make live.");
      return;
    }
    api
      .get<ContentUrl>(`${base}/versions/${versionId}/content-url`)
      .then((d) => {
        setContentUrl(d.url);
        setError(null);
      })
      .catch((e: ApiError) => setError(e.message));
  }, [base, workshop, stage]);

  const refresh = useCallback(async () => {
    const [q, p, e] = await Promise.all([
      api.get<Question[]>(`${base}/questions`).catch(() => []),
      api.get<Poll[]>(`${base}/polls`).catch(() => []),
      api.get<Exercise[]>(`${base}/exercises`).catch(() => []),
    ]);
    setQuestions(q);
    setPolls(p);
    setExercises(e);
  }, [base]);

  useEffect(() => {
    void refresh();
    // A question asked from the floor has to appear without anyone touching
    // the laptop — the whole reason this screen exists.
    return subscribeToEvents(`${base}/events/stream`, () => void refresh());
  }, [base, refresh]);

  const act = useCallback(
    async (fn: () => Promise<unknown>) => {
      const result = await fn();
      await refresh();
      return result;
    },
    [refresh],
  );

  const onMessage = useCallback((message: HostMessage) => {
    if (message.type === "READY") setSections(Math.max(1, message.payload.sections));
  }, []);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      // Not while someone is typing a poll question into the rail.
      const target = event.target as HTMLElement | null;
      if (target && /^(INPUT|TEXTAREA)$/.test(target.tagName)) return;
      if (event.key === "ArrowRight" || event.key === "PageDown") {
        event.preventDefault();
        setIndex((i) => Math.min(i + 1, sections - 1));
      } else if (event.key === "ArrowLeft" || event.key === "PageUp") {
        event.preventDefault();
        setIndex((i) => Math.max(i - 1, 0));
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sections]);

  const openQuestions = questions.filter((q) => q.status === "open").length;
  const livePoll = polls.find((p) => p.status === "open");

  return (
    <main className="flex h-dvh flex-col bg-surface text-text-lo">
      <header className="shrink-0 border-b border-line">
        <div className="flex flex-wrap items-center justify-between gap-6 px-7 py-4">
          <div className="flex items-baseline gap-6">
            <Link
              href={`/w/${workspaceId}/workshops/${workshopId}/run`}
              className="meta uppercase text-text-mute hover:text-signal-ink"
            >
              ← Console
            </Link>
            <p className="display-3 text-text-hi">{workshop?.title ?? "Presenting"}</p>
          </div>
          <div className="flex flex-wrap items-center gap-7">
            <span className="meta uppercase text-text-mute">
              Section {index + 1} / {sections}
            </span>
            {livePoll ? (
              <span className="meta uppercase text-telemetry">Poll open</span>
            ) : null}
            <span
              className={cx(
                "meta uppercase",
                openQuestions > 0 ? "text-signal-ink" : "text-text-mute",
              )}
            >
              {openQuestions} open question{openQuestions === 1 ? "" : "s"}
            </span>
            {workshop ? (
              <StageControl
                base={base}
                workshop={workshop}
                stage={stage}
                onStage={setStage}
                onWorkshopChange={setWorkshop}
              />
            ) : null}
            {/* The whole page, not the document pane. Filling only the pane
                puts this header — and the way back out — outside the
                fullscreen element, where the browser stops rendering it: you
                would be stuck with Escape as the only exit. It also removes
                the rail, which is the reason to be on this screen instead of
                Stage. */}
            <FullscreenButton className="border border-line px-4 py-2.5 text-text-mute hover:text-text-hi" />
            <Link
              href={`/w/${workspaceId}/workshops/${workshopId}/stage`}
              target="_blank"
              rel="noreferrer noopener"
              className="meta border border-signal bg-signal px-4 py-2.5 uppercase tracking-[0.14em] text-white hover:bg-signal-deep"
            >
              Projector ↗
            </Link>
          </div>
        </div>
      </header>

      <div className="grid min-h-0 flex-1 lg:grid-cols-[minmax(0,1fr)_400px]">
        <section className="min-h-0 border-r border-line bg-surface">
          {contentUrl ? (
            <DocumentFrame
              src={contentUrl}
              title="Workshop Experience — presenter"
              goToSection={index}
              onMessage={onMessage}
              className="h-full w-full border-0"
            />
          ) : (
            <div className="flex h-full items-center px-7">
              <div>
                <p className="kicker text-text-mute">Nothing to present</p>
                <p className="display-2 mt-4 text-text-hi">
                  {error ?? "Loading the workshop…"}
                </p>
              </div>
            </div>
          )}
        </section>

        <aside className="flex min-h-0 flex-col">
          <nav className="flex shrink-0 gap-6 border-b border-line px-6 py-4">
            {RAIL_TABS.map((entry) => (
              <button
                key={entry.key}
                onClick={() => setTab(entry.key)}
                aria-current={entry.key === tab ? "true" : undefined}
                className={cx(
                  "meta uppercase tracking-[0.14em] transition-colors",
                  entry.key === tab ? "text-text-hi" : "text-text-mute hover:text-text-hi",
                )}
              >
                {entry.label}
                {entry.key === "questions" && openQuestions > 0 ? (
                  <span className="ml-2 text-signal-ink">{openQuestions}</span>
                ) : null}
              </button>
            ))}
          </nav>

          <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
            {tab === "questions" ? (
              <RailQuestions base={base} questions={questions} act={act} />
            ) : null}
            {tab === "polls" ? <RailPolls base={base} polls={polls} act={act} /> : null}
            {tab === "lab" ? <RailLab base={base} exercises={exercises} act={act} /> : null}
            {tab === "capture" ? <RailCapture base={base} act={act} /> : null}
            {error && contentUrl ? <ErrorNote>{error}</ErrorNote> : null}
          </div>
        </aside>
      </div>
    </main>
  );
}
