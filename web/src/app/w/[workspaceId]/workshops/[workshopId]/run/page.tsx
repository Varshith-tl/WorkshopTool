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
import { Button, ErrorNote, Field, Kicker, cx, inputStylesDark } from "@/components/ui";
import {
  ApiError,
  DIMENSIONS,
  type Exercise,
  type ExerciseProgress,
  LAB_SURFACES,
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
  const [questions, setQuestions] = useState<Question[]>([]);
  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [progress, setProgress] = useState<ExerciseProgress[]>([]);
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [painPoints, setPainPoints] = useState<PainPoint[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const [p, q, e, pr, o, pp] = await Promise.all([
      api.get<Poll[]>(`${base}/polls`).catch(() => []),
      api.get<Question[]>(`${base}/questions`).catch(() => []),
      api.get<Exercise[]>(`${base}/exercises`).catch(() => []),
      api.get<ExerciseProgress[]>(`${base}/exercises/progress`).catch(() => []),
      api.get<Opportunity[]>(`${base}/opportunities`).catch(() => []),
      api.get<PainPoint[]>(`${base}/pain-points`).catch(() => []),
    ]);
    setPolls(p);
    setQuestions(q);
    setExercises(e);
    setProgress(pr);
    setOpportunities(o);
    setPainPoints(pp);
  }, [base]);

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
    <main className="min-h-dvh bg-ink text-text-lo-dark">
      <header className="border-b border-white/10">
        <div className="shell flex flex-wrap items-center justify-between gap-6 py-6">
          <div>
            <Link
              href={`/w/${workspaceId}/workshops/${workshopId}`}
              className="meta uppercase text-text-mute-dark hover:text-signal"
            >
              ← Edit mode
            </Link>
            <h1 className="display-3 mt-3 text-text-hi-dark">Run console</h1>
          </div>
          <div className="flex flex-wrap items-center gap-8">
            <Stat label="Contributions" value={painPoints.length} />
            <Stat label="Open questions" value={openQuestions.length} accent={openQuestions.length > 0} />
            <Link
              href={`/w/${workspaceId}/workshops/${workshopId}/stage`}
              className="meta border border-signal bg-signal px-5 py-3 uppercase tracking-[0.14em] text-white hover:bg-signal-deep"
            >
              Stage ↗
            </Link>
          </div>
        </div>
      </header>

      <nav className="border-b border-white/10">
        <div className="shell flex gap-8">
          {TABS.map((entry) => (
            <button
              key={entry.key}
              onClick={() => setTab(entry.key)}
              aria-pressed={tab === entry.key}
              className={cx(
                "kicker relative py-5 transition-colors",
                tab === entry.key
                  ? "text-text-hi-dark"
                  : "text-text-mute-dark hover:text-text-lo-dark",
              )}
            >
              {entry.label}
              {tab === entry.key ? (
                <span className="absolute inset-x-0 bottom-0 h-[2px] bg-text-hi-dark" />
              ) : null}
            </button>
          ))}
        </div>
      </nav>

      <div className="shell py-12">
        {error ? <ErrorNote>{error}</ErrorNote> : null}
        {tab === "room" ? <RoomTab painPoints={painPoints} /> : null}
        {tab === "polls" ? <PollsTab base={base} polls={polls} act={act} /> : null}
        {tab === "questions" ? <QuestionsTab base={base} questions={questions} act={act} /> : null}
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
    <p className="meta uppercase text-text-mute-dark">
      {label}{" "}
      <span className={cx("ml-2 text-[16px]", accent ? "text-telemetry" : "text-text-hi-dark")}>
        {value}
      </span>
    </p>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <Kicker>{title}</Kicker>
      <div className="mt-6">{children}</div>
    </section>
  );
}

// --- room -------------------------------------------------------------------

function RoomTab({ painPoints }: { painPoints: PainPoint[] }) {
  const byCategory = painPoints.reduce<Record<string, number>>((acc, point) => {
    acc[point.category] = (acc[point.category] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <Panel title="What the room has contributed">
      {painPoints.length === 0 ? (
        <p className="measure-lede text-text-mute-dark">
          Nothing yet. Contributions appear here the moment someone submits.
        </p>
      ) : (
        <>
          <div className="flex flex-wrap gap-8 border-b border-white/10 pb-6">
            {Object.entries(byCategory).map(([category, count]) => (
              <Stat key={category} label={category.replace(/_/g, " ")} value={count} />
            ))}
          </div>
          <ul className="mt-2">
            {painPoints.map((point) => (
              <li key={point.id} className="border-b border-white/10 py-5">
                <p className="text-[15px] text-text-lo-dark">{point.text}</p>
                <p className="meta mt-2 uppercase text-text-mute-dark">
                  {point.category.replace(/_/g, " ")}
                </p>
              </li>
            ))}
          </ul>
        </>
      )}
    </Panel>
  );
}

// --- polls ------------------------------------------------------------------

function PollsTab({
  base,
  polls,
  act,
}: {
  base: string;
  polls: Poll[];
  act: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState("");

  const create = () =>
    act(async () => {
      const parsed = options
        .split("\n")
        .map((o) => o.trim())
        .filter(Boolean);
      await api.post(`${base}/polls`, { question: question.trim(), options: parsed });
      setQuestion("");
      setOptions("");
    });

  const parsedCount = options.split("\n").filter((o) => o.trim()).length;

  return (
    <div className="grid gap-12 lg:grid-cols-[1fr_360px]">
      <Panel title="Polls">
        {polls.length === 0 ? (
          <p className="measure-lede text-text-mute-dark">No polls yet.</p>
        ) : (
          <ul>
            {polls.map((poll) => {
              const total = poll.options.reduce((sum, o) => sum + (o.votes ?? 0), 0);
              return (
                <li key={poll.id} className="border-b border-white/10 py-6">
                  <div className="flex flex-wrap items-baseline justify-between gap-4">
                    <p className="display-3 text-text-hi-dark">{poll.question}</p>
                    <div className="flex items-center gap-4">
                      <span className="meta uppercase text-text-mute-dark">{poll.status}</span>
                      {poll.status === "draft" ? (
                        <button
                          onClick={() => act(() => api.post(`${base}/polls/${poll.id}/launch`))}
                          className="meta uppercase text-telemetry hover:text-signal"
                        >
                          Launch
                        </button>
                      ) : poll.status === "open" ? (
                        <button
                          onClick={() => act(() => api.post(`${base}/polls/${poll.id}/reveal`))}
                          className="meta uppercase text-telemetry hover:text-signal"
                        >
                          Reveal
                        </button>
                      ) : null}
                    </div>
                  </div>
                  <ul className="mt-4 space-y-2">
                    {poll.options.map((option) => {
                      const votes = option.votes ?? 0;
                      const share = total ? Math.round((votes / total) * 100) : 0;
                      return (
                        <li key={option.id}>
                          <div className="flex items-baseline justify-between gap-4">
                            <span className="text-[15px] text-text-lo-dark">{option.label}</span>
                            <span className="meta text-text-mute-dark">
                              {votes} · {share}%
                            </span>
                          </div>
                          <div className="mt-1 h-[2px] bg-white/10">
                            <div className="h-full bg-white/40" style={{ width: `${share}%` }} />
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      <aside>
        <Kicker>New poll</Kicker>
        <div className="mt-6 space-y-8">
          <Field label="Question" tone="dark">
            <input
              className={inputStylesDark}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Where would AI help most?"
            />
          </Field>
          <Field label="Options" hint="One per line. At least two." tone="dark">
            <textarea
              className={`${inputStylesDark} min-h-[120px] resize-none`}
              value={options}
              onChange={(e) => setOptions(e.target.value)}
              placeholder={"Finance\nOperations\nCustomer support"}
            />
          </Field>
          <Button variant="ghost" tone="dark" onClick={create} disabled={!question.trim() || parsedCount < 2}>
            Create poll →
          </Button>
        </div>
      </aside>
    </div>
  );
}

// --- questions --------------------------------------------------------------

function QuestionsTab({
  base,
  questions,
  act,
}: {
  base: string;
  questions: Question[];
  act: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const setStatus = (id: string, status: string) =>
    act(() => api.post(`${base}/questions/${id}/status`, { status }));

  return (
    <Panel title="Questions from the room">
      {questions.length === 0 ? (
        <p className="measure-lede text-text-mute-dark">Nothing asked yet.</p>
      ) : (
        <ul>
          {questions.map((question) => (
            <li key={question.id} className="border-b border-white/10 py-5">
              <div className="flex flex-wrap items-baseline justify-between gap-4">
                <p
                  className={cx(
                    "measure text-[15px]",
                    question.status === "open" ? "text-text-hi-dark" : "text-text-mute-dark",
                  )}
                >
                  {question.text}
                </p>
                <div className="flex shrink-0 items-center gap-4">
                  {question.status === "open" ? (
                    <>
                      <button
                        onClick={() => setStatus(question.id, "answered")}
                        className="meta uppercase text-telemetry hover:text-signal"
                      >
                        Answered
                      </button>
                      <button
                        onClick={() => setStatus(question.id, "dismissed")}
                        className="meta uppercase text-text-mute-dark hover:text-signal"
                      >
                        Dismiss
                      </button>
                    </>
                  ) : (
                    <span className="meta uppercase text-text-mute-dark">{question.status}</span>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

// --- lab --------------------------------------------------------------------

function LabTab({
  base,
  exercises,
  progress,
  act,
}: {
  base: string;
  exercises: Exercise[];
  progress: ExerciseProgress[];
  act: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [surface, setSurface] = useState<(typeof LAB_SURFACES)[number]["value"]>("gemini");
  const [prompt, setPrompt] = useState("");

  const create = () =>
    act(async () => {
      const chosen = LAB_SURFACES.find((s) => s.value === surface)!;
      await api.post(`${base}/exercises`, {
        title: title.trim(),
        instructions: instructions.trim(),
        surface,
        deep_link: chosen.host,
        suggested_prompt: prompt.trim() || null,
      });
      setTitle("");
      setInstructions("");
      setPrompt("");
    });

  const progressFor = (id: string) => progress.find((p) => p.exercise_id === id);

  return (
    <div className="grid gap-12 lg:grid-cols-[1fr_360px]">
      <Panel title="Exercises">
        <p className="measure-lede mb-6 text-text-mute-dark">
          Participants use Google&apos;s own products signed in as themselves. The platform holds
          the task and their reflection — it never sends their prompts anywhere.
        </p>
        {exercises.length === 0 ? (
          <p className="measure-lede text-text-mute-dark">No exercises yet.</p>
        ) : (
          <ul>
            {exercises.map((exercise) => {
              const stats = progressFor(exercise.id);
              return (
                <li key={exercise.id} className="border-b border-white/10 py-6">
                  <div className="flex flex-wrap items-baseline justify-between gap-4">
                    <p className="display-3 text-text-hi-dark">{exercise.title}</p>
                    <div className="flex items-center gap-4">
                      {stats ? (
                        <span className="meta uppercase text-text-mute-dark">
                          {stats.completed}/{stats.participants} done
                        </span>
                      ) : null}
                      <button
                        onClick={() =>
                          act(() =>
                            api.post(
                              `${base}/exercises/${exercise.id}/${
                                exercise.is_active ? "deactivate" : "activate"
                              }`,
                            ),
                          )
                        }
                        className={cx(
                          "meta uppercase hover:text-signal",
                          exercise.is_active ? "text-telemetry" : "text-text-mute-dark",
                        )}
                      >
                        {exercise.is_active ? "Live · stop" : "Start"}
                      </button>
                    </div>
                  </div>
                  <p className="measure mt-3 text-[15px] text-text-lo-dark">
                    {exercise.instructions}
                  </p>
                  <p className="meta mt-3 uppercase text-text-mute-dark">{exercise.surface}</p>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      <aside>
        <Kicker>New exercise</Kicker>
        <div className="mt-6 space-y-8">
          <Field label="Title" tone="dark">
            <input
              className={inputStylesDark}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Build a meeting summariser"
            />
          </Field>
          <Field label="Instructions" tone="dark">
            <textarea
              className={`${inputStylesDark} min-h-[100px] resize-none`}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="Paste a transcript and ask for decisions and owners."
            />
          </Field>
          <fieldset>
            <legend className="kicker mb-3 text-text-mute-dark">Google surface</legend>
            <div className="flex flex-wrap gap-2">
              {LAB_SURFACES.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  onClick={() => setSurface(option.value)}
                  aria-pressed={surface === option.value}
                  className={cx(
                    "meta border px-4 py-2.5 uppercase tracking-[0.1em] transition-colors",
                    surface === option.value
                      ? "border-text-hi-dark text-text-hi-dark"
                      : "border-white/15 text-text-mute-dark hover:border-white/30",
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </fieldset>
          <Field label="Suggested prompt" tone="dark">
            <textarea
              className={`${inputStylesDark} min-h-[80px] resize-none`}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Summarise the decisions and owners in this transcript."
            />
          </Field>
          <Button variant="ghost" tone="dark" onClick={create} disabled={!title.trim() || !instructions.trim()}>
            Add exercise →
          </Button>
        </div>
      </aside>
    </div>
  );
}

// --- opportunities ----------------------------------------------------------

function OpportunitiesTab({
  base,
  opportunities,
  act,
}: {
  base: string;
  opportunities: Opportunity[];
  act: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [editing, setEditing] = useState<string | null>(null);

  return (
    <div className="grid gap-12 lg:grid-cols-[1fr_360px]">
      <Panel title="Ranked backlog">
        {opportunities.length === 0 ? (
          <p className="measure-lede text-text-mute-dark">
            No opportunities yet. The clustering agent will create these from contributions; until
            then, add them by hand.
          </p>
        ) : (
          <ul>
            {opportunities.map((opportunity, index) => (
              <li key={opportunity.id} className="border-b border-white/10 py-6">
                <div className="flex flex-wrap items-baseline justify-between gap-4">
                  <p className="display-3 text-text-hi-dark">
                    <span className="meta mr-4 text-text-mute-dark">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    {opportunity.title}
                  </p>
                  <div className="flex items-center gap-4">
                    <span className="meta uppercase text-text-mute-dark">
                      {opportunity.score === null
                        ? "unscored"
                        : `${opportunity.score.toFixed(1)} · ${opportunity.score_source}`}
                    </span>
                    <button
                      onClick={() =>
                        setEditing(editing === opportunity.id ? null : opportunity.id)
                      }
                      className="meta uppercase text-text-mute-dark hover:text-signal"
                    >
                      {editing === opportunity.id ? "Close" : "Score"}
                    </button>
                  </div>
                </div>
                {opportunity.summary ? (
                  <p className="measure mt-2 text-[15px] text-text-lo-dark">
                    {opportunity.summary}
                  </p>
                ) : null}
                {editing === opportunity.id ? (
                  <ScoreForm
                    onSubmit={(scores) =>
                      act(async () => {
                        await api.post(`${base}/opportunities/${opportunity.id}/scores`, {
                          scores,
                        });
                        setEditing(null);
                      })
                    }
                  />
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Panel>

      <aside>
        <Kicker>New opportunity</Kicker>
        <div className="mt-6 space-y-8">
          <Field label="Title" tone="dark">
            <input
              className={inputStylesDark}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Automate quote generation"
            />
          </Field>
          <Field label="Summary" tone="dark">
            <textarea
              className={`${inputStylesDark} min-h-[90px] resize-none`}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
            />
          </Field>
          <Button
            variant="ghost"
            tone="dark"
            onClick={() =>
              act(async () => {
                await api.post(`${base}/opportunities`, {
                  title: title.trim(),
                  summary: summary.trim() || null,
                });
                setTitle("");
                setSummary("");
              })
            }
            disabled={!title.trim()}
          >
            Add opportunity →
          </Button>
        </div>
      </aside>
    </div>
  );
}

/** All six dimensions, 1-5. Partial scoring would make rankings incomparable.
 *  Local to this page — Next.js only allows specific exports from a page file. */
function ScoreForm({
  onSubmit,
  initial = 3,
}: {
  onSubmit: (scores: Record<string, number>) => void;
  initial?: number;
}) {
  const [scores, setScores] = useState<Record<string, number>>(
    Object.fromEntries(DIMENSIONS.map((d) => [d.value, initial])),
  );

  return (
    <div className="mt-6 border-t border-white/10 pt-6">
      <div className="space-y-4">
        {DIMENSIONS.map((dimension) => (
          <div key={dimension.value} className="flex flex-wrap items-center justify-between gap-4">
            <span className="meta uppercase text-text-mute-dark">{dimension.label}</span>
            <div className="flex gap-1">
              {[1, 2, 3, 4, 5].map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-label={`${dimension.label}: ${value}`}
                  aria-pressed={scores[dimension.value] === value}
                  onClick={() => setScores((s) => ({ ...s, [dimension.value]: value }))}
                  className={cx(
                    "meta h-9 w-9 border transition-colors",
                    scores[dimension.value] === value
                      ? "border-text-hi-dark text-text-hi-dark"
                      : "border-white/15 text-text-mute-dark hover:border-white/30",
                  )}
                >
                  {value}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
      <Button variant="ghost" tone="dark" className="mt-6" onClick={() => onSubmit(scores)}>
        Save scores →
      </Button>
    </div>
  );
}
