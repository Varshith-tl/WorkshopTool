"use client";

/**
 * The run console — what the facilitator drives the session from.
 *
 * Separate from Edit mode on purpose: preparing a workshop and running one are
 * different jobs with different urgency. This screen is built for someone
 * standing in front of a room, so every control is one click and the live
 * numbers are always on screen.
 */

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import {
  LabTab,
  OpportunitiesTab,
  Panel,
  PollsTab,
  QuestionsTab,
} from "@/components/RunPanels";
import { ErrorNote, LoadMore, cx } from "@/components/ui";
import { usePagedList } from "@/lib/usePagedList";
import {
  ApiError,
  type Exercise,
  type ExerciseProgress,
  type Opportunity,
  type PainPoint,
  type Poll,
  type Question,
  api,
  subscribeToEvents,
} from "@/lib/api";

type Tab = "polls" | "questions" | "lab" | "opportunities" | "room";

const TABS: { key: Tab; label: string }[] = [
  { key: "room", label: "Room" },
  { key: "polls", label: "Polls" },
  { key: "questions", label: "Questions" },
  { key: "lab", label: "AI Lab" },
  { key: "opportunities", label: "Opportunities" },
];

export default function RunConsole({
  params,
}: {
  params: Promise<{ workspaceId: string; workshopId: string }>;
}) {
  const { workspaceId, workshopId } = use(params);
  const base = `/api/v1/workspaces/${workspaceId}/workshops/${workshopId}`;

  const [tab, setTab] = useState<Tab>("room");
  const [polls, setPolls] = useState<Poll[]>([]);
  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [progress, setProgress] = useState<ExerciseProgress[]>([]);
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [error, setError] = useState<string | null>(null);

  // The two lists that grow with the room. Everything else is bounded by what
  // the facilitator authored, so it loads whole.
  const contributions = usePagedList<PainPoint>(`${base}/pain-points`);
  // First asked, first served — the queue reads top to bottom, so Load more
  // walks forward rather than back.
  const asked = usePagedList<Question>(`${base}/questions`, { oldestFirst: true });
  const questions = asked.items;
  // Pulled out so the dependency array below names them — the hook objects are
  // new each render, the callbacks inside them are not.
  const { reload: reloadContributions } = contributions;
  const { reload: reloadAsked } = asked;

  const refresh = useCallback(async () => {
    const [p, e, pr, o] = await Promise.all([
      api.get<Poll[]>(`${base}/polls`).catch(() => []),
      api.get<Exercise[]>(`${base}/exercises`).catch(() => []),
      api.get<ExerciseProgress[]>(`${base}/exercises/progress`).catch(() => []),
      api.get<Opportunity[]>(`${base}/opportunities`).catch(() => []),
    ]);
    setPolls(p);
    setExercises(e);
    setProgress(pr);
    setOpportunities(o);
    await Promise.all([reloadContributions(), reloadAsked()]);
  }, [base, reloadContributions, reloadAsked]);

  useEffect(() => {
    refresh().catch((e: ApiError) => setError(e.message));
    // Anything happening in the room refreshes the console — pushed, not polled.
    return subscribeToEvents(`${base}/events/stream`, () => void refresh());
  }, [base, refresh]);

  async function act(fn: () => Promise<unknown>) {
    setError(null);
    try {
      await fn();
      await refresh();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "That did not work.");
    }
  }

  const openQuestions = questions.filter((q) => q.status === "open");

  return (
    <main className="min-h-dvh bg-surface text-text-lo">
      <header className="border-b border-line">
        <div className="shell flex flex-wrap items-center justify-between gap-6 py-6">
          <div>
            <Link
              href={`/w/${workspaceId}/workshops/${workshopId}`}
              className="meta uppercase text-text-mute hover:text-signal"
            >
              ← Edit mode
            </Link>
            <h1 className="display-3 mt-3 text-text-hi">Run console</h1>
          </div>
          <div className="flex flex-wrap items-center gap-8">
            <Stat label="Contributions" value={contributions.items.length} />
            <Stat label="Open questions" value={openQuestions.length} accent={openQuestions.length > 0} />
            <Link
              href={`/w/${workspaceId}/workshops/${workshopId}/present`}
              className="meta border border-line px-5 py-3 uppercase tracking-[0.14em] text-text-hi hover:border-signal hover:text-signal-ink"
            >
              Present →
            </Link>
            <Link
              href={`/w/${workspaceId}/workshops/${workshopId}/stage`}
              className="meta border border-signal bg-signal px-5 py-3 uppercase tracking-[0.14em] text-white hover:bg-signal-deep"
            >
              Stage ↗
            </Link>
          </div>
        </div>
      </header>

      <nav className="border-b border-line">
        <div className="shell flex gap-8">
          {TABS.map((entry) => (
            <button
              key={entry.key}
              onClick={() => setTab(entry.key)}
              aria-pressed={tab === entry.key}
              className={cx(
                "kicker relative py-5 transition-colors",
                tab === entry.key
                  ? "text-text-hi"
                  : "text-text-mute hover:text-text-lo",
              )}
            >
              {entry.label}
              {tab === entry.key ? (
                <span className="absolute inset-x-0 bottom-0 h-[2px] bg-text-hi" />
              ) : null}
            </button>
          ))}
        </div>
      </nav>

      <div className="shell py-12">
        {error ? <ErrorNote>{error}</ErrorNote> : null}
        {tab === "room" ? (
          <RoomTab
            painPoints={contributions.items}
            hasMore={contributions.hasMore}
            loading={contributions.loading}
            onLoadMore={contributions.loadMore}
          />
        ) : null}
        {tab === "polls" ? <PollsTab base={base} polls={polls} act={act} /> : null}
        {tab === "questions" ? (
          <QuestionsTab
            base={base}
            questions={questions}
            act={act}
            hasMore={asked.hasMore}
            loading={asked.loading}
            onLoadMore={asked.loadMore}
          />
        ) : null}
        {tab === "lab" ? (
          <LabTab base={base} exercises={exercises} progress={progress} act={act} />
        ) : null}
        {tab === "opportunities" ? (
          <OpportunitiesTab base={base} opportunities={opportunities} act={act} />
        ) : null}
      </div>
    </main>
  );
}

function Stat({ label, value, accent }: { label: string; value: number; accent?: boolean }) {
  return (
    <p className="meta uppercase text-text-mute">
      {label}{" "}
      <span className={cx("ml-2 text-[16px]", accent ? "text-telemetry" : "text-text-hi")}>
        {value}
      </span>
    </p>
  );
}

// --- room -------------------------------------------------------------------

function RoomTab({
  painPoints,
  hasMore,
  loading,
  onLoadMore,
}: {
  painPoints: PainPoint[];
  hasMore: boolean;
  loading: boolean;
  onLoadMore: () => void;
}) {
  const byCategory = painPoints.reduce<Record<string, number>>((acc, point) => {
    acc[point.category] = (acc[point.category] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <Panel title="What the room has contributed">
      {painPoints.length === 0 ? (
        <p className="measure-lede text-text-mute">
          Nothing yet. Contributions appear here the moment someone submits.
        </p>
      ) : (
        <>
          <div className="flex flex-wrap gap-8 border-b border-line pb-6">
            {Object.entries(byCategory).map(([category, count]) => (
              <Stat key={category} label={category.replace(/_/g, " ")} value={count} />
            ))}
          </div>
          <ul className="mt-2">
            {painPoints.map((point) => (
              <li key={point.id} className="border-b border-line py-5">
                <p className="text-[15px] text-text-lo">{point.text}</p>
                <p className="meta mt-2 uppercase text-text-mute">
                  {point.category.replace(/_/g, " ")}
                </p>
              </li>
            ))}
          </ul>
          {hasMore ? (
            <LoadMore onClick={onLoadMore} loading={loading} count={painPoints.length} />
          ) : null}
        </>
      )}
    </Panel>
  );
}

// --- polls ------------------------------------------------------------------

// --- lab --------------------------------------------------------------------
