"use client";

/**
 * The facilitator's live-session panels.
 *
 * Lifted out of the run console page so they can be tested. Next.js forbids
 * arbitrary exports from a page file, so anything defined there is unreachable
 * from a test — and the poll reveal rule is the single most consequential piece
 * of behaviour in a live session to get wrong.
 *
 * These are presentational: the page owns loading, the event stream and `act`,
 * which reloads everything after a write. That is what makes them testable.
 */

import { useState } from "react";
import { Button, Field, Kicker, LoadMore, cx, inputStyles } from "@/components/ui";
import {
  DIMENSIONS,
  type Exercise,
  type ExerciseProgress,
  LAB_SURFACES,
  type Opportunity,
  type Poll,
  type Question,
  api,
} from "@/lib/api";

export function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <Kicker>{title}</Kicker>
      <div className="mt-6">{children}</div>
    </section>
  );
}


export function PollsTab({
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
          <p className="measure-lede text-text-mute">No polls yet.</p>
        ) : (
          <ul>
            {polls.map((poll) => {
              const total = poll.options.reduce((sum, o) => sum + (o.votes ?? 0), 0);
              return (
                <li key={poll.id} className="border-b border-line py-6">
                  <div className="flex flex-wrap items-baseline justify-between gap-4">
                    <p className="display-3 text-text-hi">{poll.question}</p>
                    <div className="flex items-center gap-4">
                      <span className="meta uppercase text-text-mute">{poll.status}</span>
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
                            <span className="text-[15px] text-text-lo">{option.label}</span>
                            <span className="meta text-text-mute">
                              {votes} · {share}%
                            </span>
                          </div>
                          <div className="mt-1 h-[2px] bg-line">
                            <div className="h-full bg-line-strong" style={{ width: `${share}%` }} />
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
          <Field label="Question">
            <input
              className={inputStyles}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Where would AI help most?"
            />
          </Field>
          <Field label="Options" hint="One per line. At least two.">
            <textarea
              className={`${inputStyles} min-h-[120px] resize-none`}
              value={options}
              onChange={(e) => setOptions(e.target.value)}
              placeholder={"Finance\nOperations\nCustomer support"}
            />
          </Field>
          <Button variant="ghost" onClick={create} disabled={!question.trim() || parsedCount < 2}>
            Create poll →
          </Button>
        </div>
      </aside>
    </div>
  );
}

// --- questions --------------------------------------------------------------

export function QuestionsTab({
  base,
  questions,
  act,
  hasMore = false,
  loading = false,
  onLoadMore,
}: {
  base: string;
  questions: Question[];
  act: (fn: () => Promise<unknown>) => Promise<void>;
  hasMore?: boolean;
  loading?: boolean;
  onLoadMore?: () => void;
}) {
  const setStatus = (id: string, status: string) =>
    act(() => api.post(`${base}/questions/${id}/status`, { status }));

  return (
    <Panel title="Questions from the room">
      {questions.length === 0 ? (
        <p className="measure-lede text-text-mute">Nothing asked yet.</p>
      ) : (
        <ul>
          {questions.map((question) => (
            <li key={question.id} className="border-b border-line py-5">
              <div className="flex flex-wrap items-baseline justify-between gap-4">
                <p
                  className={cx(
                    "measure text-[15px]",
                    question.status === "open" ? "text-text-hi" : "text-text-mute",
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
                        className="meta uppercase text-text-mute hover:text-signal"
                      >
                        Dismiss
                      </button>
                    </>
                  ) : (
                    <span className="meta uppercase text-text-mute">{question.status}</span>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      {hasMore && onLoadMore ? (
        <LoadMore onClick={onLoadMore} loading={loading} count={questions.length} />
      ) : null}
    </Panel>
  );
}

// --- lab and prioritization -------------------------------------------------

export function LabTab({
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
  const [editing, setEditing] = useState<string | null>(null);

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
        <p className="measure-lede mb-6 text-text-mute">
          Participants use Google&apos;s own products signed in as themselves. The platform holds
          the task and their reflection — it never sends their prompts anywhere.
        </p>
        {exercises.length === 0 ? (
          <p className="measure-lede text-text-mute">No exercises yet.</p>
        ) : (
          <ul>
            {exercises.map((exercise) => {
              const stats = progressFor(exercise.id);
              return (
                <li key={exercise.id} className="border-b border-line py-6">
                  <div className="flex flex-wrap items-baseline justify-between gap-4">
                    <p className="display-3 text-text-hi">{exercise.title}</p>
                    <div className="flex items-center gap-4">
                      {stats ? (
                        <span className="meta uppercase text-text-mute">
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
                          exercise.is_active ? "text-telemetry" : "text-text-mute",
                        )}
                      >
                        {exercise.is_active ? "Live · stop" : "Start"}
                      </button>
                      {/* A typo in a prompt in front of forty people needs a
                          fix, not a second exercise — spec 6.5. */}
                      <button
                        onClick={() =>
                          setEditing(editing === exercise.id ? null : exercise.id)
                        }
                        className="meta uppercase text-text-mute hover:text-signal"
                      >
                        {editing === exercise.id ? "Close" : "Edit"}
                      </button>
                    </div>
                  </div>
                  {editing === exercise.id ? (
                    <ExerciseForm
                      exercise={exercise}
                      onCancel={() => setEditing(null)}
                      onSave={(body) =>
                        act(async () => {
                          await api.put(`${base}/exercises/${exercise.id}`, body);
                          setEditing(null);
                        })
                      }
                    />
                  ) : (
                    <>
                      <p className="measure mt-3 text-[15px] text-text-lo">
                        {exercise.instructions}
                      </p>
                      <p className="meta mt-3 uppercase text-text-mute">{exercise.surface}</p>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      <aside>
        <Kicker>New exercise</Kicker>
        <div className="mt-6 space-y-8">
          <Field label="Title">
            <input
              className={inputStyles}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Build a meeting summariser"
            />
          </Field>
          <Field label="Instructions">
            <textarea
              className={`${inputStyles} min-h-[100px] resize-none`}
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder="Paste a transcript and ask for decisions and owners."
            />
          </Field>
          <fieldset>
            <legend className="kicker mb-3 text-text-mute">Google surface</legend>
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
                      ? "border-text-hi text-text-hi"
                      : "border-line-strong text-text-mute hover:border-line-strong",
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </fieldset>
          <Field label="Suggested prompt">
            <textarea
              className={`${inputStyles} min-h-[80px] resize-none`}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Summarise the decisions and owners in this transcript."
            />
          </Field>
          <Button variant="ghost" onClick={create} disabled={!title.trim() || !instructions.trim()}>
            Add exercise →
          </Button>
        </div>
      </aside>
    </div>
  );
}

// --- opportunities ----------------------------------------------------------

function money(value: number): string {
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: "GBP",
    maximumFractionDigits: 0,
  }).format(value);
}

export function OpportunitiesTab({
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
        {/* The two steps that turn what the room said into something a CXO
            reads. Grouping can be run again as more people speak — it
            replaces, so nothing is ever counted twice. */}
        <div className="mb-8 flex flex-wrap items-center gap-6 border-b border-line pb-6">
          <Button variant="ghost" onClick={() => act(() => api.post(`${base}/cluster`))}>
            Group what the room said →
          </Button>
          <Button
            variant="ghost"
            disabled={opportunities.length === 0}
            onClick={() => act(() => api.post(`${base}/experience/opportunities`))}
          >
            Build the opportunities website →
          </Button>
          <p className="meta text-text-mute">
            Then publish it from Versions and the room gets a Next button.
          </p>
        </div>
        {opportunities.length === 0 ? (
          <p className="measure-lede text-text-mute">
            No opportunities yet. The clustering agent will create these from contributions; until
            then, add them by hand.
          </p>
        ) : (
          <ul>
            {opportunities.map((opportunity, index) => (
              <li key={opportunity.id} className="border-b border-line py-6">
                <div className="flex flex-wrap items-baseline justify-between gap-4">
                  <p className="display-3 text-text-hi">
                    <span className="meta mr-4 text-text-mute">
                      {String(index + 1).padStart(2, "0")}
                    </span>
                    {opportunity.title}
                  </p>
                  <div className="flex items-center gap-4">
                    <span className="meta uppercase text-text-mute">
                      {opportunity.score === null
                        ? "unscored"
                        : `${opportunity.score.toFixed(1)} · ${opportunity.score_source}`}
                    </span>
                    <button
                      onClick={() =>
                        setEditing(editing === opportunity.id ? null : opportunity.id)
                      }
                      className="meta uppercase text-text-mute hover:text-signal"
                    >
                      {editing === opportunity.id ? "Close" : "Score"}
                    </button>
                  </div>
                </div>
                {opportunity.summary ? (
                  <p className="measure mt-2 text-[15px] text-text-lo">
                    {opportunity.summary}
                  </p>
                ) : null}
                {opportunity.economics ? (
                  <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2">
                    <Figure
                      label="Costs today"
                      value={money(opportunity.economics.cost_today)}
                    />
                    <Figure
                      label="Saved a year"
                      value={money(opportunity.economics.annual_saving)}
                      good
                    />
                    <Figure
                      label="Pays back in"
                      value={
                        opportunity.economics.payback_months === null
                          ? "never"
                          : `${Math.ceil(opportunity.economics.payback_months)} months`
                      }
                    />
                    <Figure label="Voices" value={String(opportunity.voices)} />
                    {opportunity.priority_score !== null ? (
                      <Figure
                        label="Priority"
                        value={opportunity.priority_score.toFixed(0)}
                      />
                    ) : null}
                    {opportunity.importance_score !== null ? (
                      <Figure
                        label="Importance"
                        value={opportunity.importance_score.toFixed(0)}
                      />
                    ) : null}
                  </dl>
                ) : null}
                {/* What the facilitator says standing next to the bar. It is
                    the part of the analysis that survives the meeting. */}
                {opportunity.explainer ? (
                  <p className="measure mt-4 text-[15px] text-text-lo">
                    {opportunity.explainer}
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
          <Field label="Title">
            <input
              className={inputStyles}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Automate quote generation"
            />
          </Field>
          <Field label="Summary">
            <textarea
              className={`${inputStyles} min-h-[90px] resize-none`}
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
            />
          </Field>
          <Button
            variant="ghost"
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
    <div className="mt-6 border-t border-line pt-6">
      <div className="space-y-4">
        {DIMENSIONS.map((dimension) => (
          <div key={dimension.value} className="flex flex-wrap items-center justify-between gap-4">
            <span className="meta uppercase text-text-mute">{dimension.label}</span>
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
                      ? "border-text-hi text-text-hi"
                      : "border-line-strong text-text-mute hover:border-line-strong",
                  )}
                >
                  {value}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
      <Button variant="ghost" className="mt-6" onClick={() => onSubmit(scores)}>
        Save scores →
      </Button>
    </div>
  );
}


function Figure({ label, value, good }: { label: string; value: string; good?: boolean }) {
  return (
    <div>
      <dt className="meta uppercase text-text-mute">{label}</dt>
      <dd className={cx("mt-1 text-[15px]", good ? "text-telemetry" : "text-text-hi")}>{value}</dd>
    </div>
  );
}

/**
 * Correcting an exercise the room already has open.
 *
 * The deep link is never typed — it comes from whichever Google surface is
 * selected. The server refuses anything else, and a form that could send
 * something else would only ever produce a 422 the facilitator has to read.
 */
function ExerciseForm({
  exercise,
  onSave,
  onCancel,
}: {
  exercise: Exercise;
  onSave: (body: Record<string, unknown>) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(exercise.title);
  const [instructions, setInstructions] = useState(exercise.instructions);
  const [surface, setSurface] = useState(exercise.surface);
  const [prompt, setPrompt] = useState(exercise.suggested_prompt ?? "");

  const chosen = LAB_SURFACES.find((s) => s.value === surface) ?? LAB_SURFACES[0];

  return (
    <div className="mt-5 border-l-2 border-line pl-5">
      <Field label="Title">
        <input
          className={inputStyles}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </Field>
      <div className="mt-6">
        <Field label="Instructions">
          <textarea
            className={`${inputStyles} min-h-[90px] resize-none`}
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
          />
        </Field>
      </div>
      <fieldset className="mt-6">
        <legend className="kicker mb-3 text-text-mute">Google surface</legend>
        <div className="flex flex-wrap gap-2">
          {LAB_SURFACES.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => setSurface(option.value)}
              aria-pressed={surface === option.value}
              className={cx(
                "meta border px-4 py-2.5 uppercase tracking-[0.1em]",
                surface === option.value
                  ? "border-text-hi text-text-hi"
                  : "border-line-strong text-text-mute",
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
      </fieldset>
      <div className="mt-6">
        <Field label="Suggested prompt" hint="Optional.">
          <textarea
            className={`${inputStyles} min-h-[70px] resize-none`}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
          />
        </Field>
      </div>
      <div className="mt-6 flex items-center gap-5">
        <Button
          disabled={!title.trim() || !instructions.trim()}
          onClick={() =>
            onSave({
              title: title.trim(),
              instructions: instructions.trim(),
              surface,
              deep_link: chosen.host,
              suggested_prompt: prompt.trim() || null,
            })
          }
        >
          Save →
        </Button>
        <button onClick={onCancel} className="meta uppercase text-text-mute hover:text-signal">
          Cancel
        </button>
      </div>
    </div>
  );
}
