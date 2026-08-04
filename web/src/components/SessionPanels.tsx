"use client";

/**
 * Participant panels: vote, ask, the AI Lab, and scoring.
 *
 * These sit over the Workshop Experience rather than replacing it — a
 * participant should never lose their place in the workshop to answer a poll.
 */

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  DIMENSIONS,
  type Exercise,
  type Opportunity,
  type Poll,
  type Question,
  api,
} from "@/lib/api";
import { Button, ErrorNote, Field, Kicker, cx, inputStyles } from "@/components/ui";

export type PanelKey = "polls" | "ask" | "lab" | "score";

/**
 * `revision` is bumped by the page every time an event lands on the
 * participant stream. The panels used to load once, when opened, and never
 * again: a question asked while someone had Ask open never appeared for them,
 * a poll released mid-session only showed up if they happened to close and
 * reopen the sheet, and a lab the organizer corrected stayed wrong on every
 * phone. The server was publishing all of it — nothing was listening.
 */
export function ParticipantPanel({
  panel,
  onClose,
  revision = 0,
}: {
  panel: PanelKey;
  onClose: () => void;
  revision?: number;
}) {
  const titles: Record<PanelKey, string> = {
    polls: "Polls",
    ask: "Ask a question",
    lab: "Google AI Lab",
    score: "Score the opportunities",
  };

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-30 flex items-end justify-center bg-surface/85 sm:items-center">
      <div className="max-h-[85dvh] w-full max-w-[560px] overflow-y-auto border-t border-line bg-surface-2 p-7 sm:border">
        <div className="flex items-baseline justify-between">
          <Kicker>{titles[panel]}</Kicker>
          <button onClick={onClose} className="meta uppercase text-text-mute hover:text-signal">
            Close
          </button>
        </div>
        <div className="mt-8">
          {panel === "polls" ? <PollsPanel revision={revision} /> : null}
          {panel === "ask" ? <AskPanel onDone={onClose} revision={revision} /> : null}
          {panel === "lab" ? <LabPanel revision={revision} /> : null}
          {panel === "score" ? <ScorePanel revision={revision} /> : null}
        </div>
      </div>
    </div>
  );
}

// --- polls ------------------------------------------------------------------

function PollsPanel({ revision }: { revision: number }) {
  const [polls, setPolls] = useState<Poll[]>([]);
  const [voted, setVoted] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .get<Poll[]>("/api/v1/session/polls")
      .then(setPolls)
      .catch((e: ApiError) => setError(e.message));
  }, []);

  useEffect(() => {
    load();
    // The stream is the fast path; the interval is the safety net for a
    // dropped connection on a phone that went to sleep.
    const id = setInterval(load, 4000);
    return () => clearInterval(id);
  }, [load, revision]);

  async function vote(pollId: string, optionId: string) {
    setError(null);
    try {
      await api.post(`/api/v1/polls/${pollId}/vote`, { option_id: optionId });
      setVoted((v) => ({ ...v, [pollId]: optionId }));
      load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not record that vote.");
    }
  }

  if (polls.length === 0) {
    // "No polls are open" and "we could not ask" are different facts. Showing
    // the first when the second is true tells the room to stop looking.
    return error ? (
      <ErrorNote>{error}</ErrorNote>
    ) : (
      <p className="measure-lede text-text-mute">No polls are open right now.</p>
    );
  }

  return (
    <div className="space-y-10">
      {polls.map((poll) => {
        const total = poll.options.reduce((sum, o) => sum + (o.votes ?? 0), 0);
        const revealed = poll.status === "revealed";
        return (
          <div key={poll.id}>
            <p className="display-3 text-text-hi">{poll.question}</p>
            <div className="mt-4 space-y-2">
              {poll.options.map((option) => {
                const chosen = voted[poll.id] === option.id;
                const share = revealed && total ? Math.round(((option.votes ?? 0) / total) * 100) : 0;
                return (
                  <button
                    key={option.id}
                    onClick={() => vote(poll.id, option.id)}
                    disabled={revealed}
                    className={cx(
                      "block w-full border px-4 py-3 text-left transition-colors disabled:cursor-default",
                      chosen
                        ? "border-text-hi text-text-hi"
                        : "border-line-strong text-text-lo hover:border-line-strong",
                    )}
                  >
                    <span className="flex items-baseline justify-between gap-4">
                      <span className="text-[15px]">{option.label}</span>
                      {revealed ? <span className="meta text-text-mute">{share}%</span> : null}
                    </span>
                    {revealed ? (
                      <span className="mt-2 block h-[2px] bg-line">
                        <span className="block h-full bg-line-strong" style={{ width: `${share}%` }} />
                      </span>
                    ) : null}
                  </button>
                );
              })}
            </div>
            <p className="meta mt-3 uppercase text-text-mute">
              {revealed ? "Results" : chosenLabel(voted[poll.id], poll)}
            </p>
          </div>
        );
      })}
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </div>
  );
}

function chosenLabel(optionId: string | undefined, poll: Poll) {
  if (!optionId) return "Tap an option to vote";
  const option = poll.options.find((o) => o.id === optionId);
  return option ? `You chose ${option.label}` : "Vote recorded";
}

// --- ask --------------------------------------------------------------------

/**
 * The room's queue, and a box to add to it.
 *
 * This was write-only: you asked, saw "sent to the facilitator", and the panel
 * closed itself. Nobody could tell whether a question had already been asked,
 * so the same one arrived four times. It is answered first-asked-first, so the
 * list reads top to bottom.
 */
function AskPanel({ onDone, revision }: { onDone: () => void; revision: number }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [justAsked, setJustAsked] = useState(false);
  const [asked, setAsked] = useState<Question[] | null>(null);

  const load = useCallback(async () => {
    try {
      setAsked(await api.get<Question[]>("/api/v1/session/questions"));
    } catch {
      /* the form still works; an empty queue is not worth an error banner */
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, revision]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api.post("/api/v1/questions", { text: text.trim() });
      setText("");
      setJustAsked(true);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not send that.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <form onSubmit={submit}>
        <Field label="Your question" hint="Everyone in the room sees it, and the facilitator.">
          <textarea
            className={`${inputStyles} min-h-[110px] resize-none`}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="How would this handle data residency?"
            autoFocus
          />
        </Field>
        <div className="mt-8 flex flex-wrap items-center gap-6">
          <Button type="submit" disabled={busy || !text.trim()}>
            {busy ? "Sending…" : "Send →"}
          </Button>
          {justAsked ? (
            <p className="meta uppercase text-telemetry">Asked</p>
          ) : null}
        </div>
        {error ? <ErrorNote>{error}</ErrorNote> : null}
      </form>

      <div className="mt-12 border-t border-line pt-8">
        <Kicker>Asked so far</Kicker>
        {asked !== null && asked.length === 0 ? (
          <p className="measure-lede mt-4 text-text-mute">
            No questions yet. Yours would be the first.
          </p>
        ) : (
          <ul className="mt-4">
            {(asked ?? []).map((question) => (
              <li key={question.id} className="border-b border-line py-4">
                <div className="flex flex-wrap items-baseline justify-between gap-3">
                  <p
                    className={cx(
                      "measure text-[15px]",
                      question.status === "open" ? "text-text-hi" : "text-text-mute",
                    )}
                  >
                    {question.text}
                  </p>
                  {question.status === "answered" ? (
                    <span className="meta shrink-0 uppercase text-telemetry">Answered</span>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      <button
        onClick={onDone}
        className="meta mt-8 uppercase text-text-mute hover:text-signal"
      >
        Back to the workshop →
      </button>
    </div>
  );
}

// --- lab --------------------------------------------------------------------

function LabPanel({ revision }: { revision: number }) {
  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [active, setActive] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<Exercise[]>("/api/v1/session/exercises")
      .then(setExercises)
      .catch(() => setExercises([]));
  }, [revision]);

  if (exercises.length === 0) {
    return (
      <p className="measure-lede text-text-mute">
        No exercise is running yet. The facilitator will start one.
      </p>
    );
  }

  return (
    <div className="space-y-8">
      {exercises.map((exercise) => (
        <div key={exercise.id} className="border-b border-line pb-8 last:border-0">
          <p className="display-3 text-text-hi">{exercise.title}</p>
          <p className="measure mt-3 text-[15px] text-text-lo">{exercise.instructions}</p>
          {exercise.suggested_prompt ? (
            <p className="mt-4 border-l-2 border-line-strong pl-4 font-mono text-[13px] text-text-lo">
              {exercise.suggested_prompt}
            </p>
          ) : null}
          <div className="mt-6 flex flex-wrap items-center gap-4">
            <a
              href={exercise.deep_link}
              target="_blank"
              rel="noreferrer noopener"
              className="meta inline-flex items-center gap-2 bg-signal px-5 py-3 uppercase tracking-[0.14em] text-white hover:bg-signal-deep"
            >
              Open {exercise.surface.replace(/_/g, " ")} ↗
            </a>
            <button
              onClick={() => setActive(active === exercise.id ? null : exercise.id)}
              className="meta uppercase text-text-mute hover:text-signal"
            >
              {active === exercise.id ? "Hide" : "Record what you found"}
            </button>
          </div>
          {active === exercise.id ? <ReflectionForm exerciseId={exercise.id} /> : null}
        </div>
      ))}
    </div>
  );
}

function ReflectionForm({ exerciseId }: { exerciseId: string }) {
  const [tried, setTried] = useState("");
  const [noticed, setNoticed] = useState("");
  const [applies, setApplies] = useState("");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await api.post(`/api/v1/session/exercises/${exerciseId}/reflection`, {
        what_i_tried: tried.trim(),
        what_i_noticed: noticed.trim(),
        where_it_applies: applies.trim() || null,
      });
      setSaved(true);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not save that.");
    }
  }

  return (
    <form onSubmit={submit} className="mt-6 space-y-6 border-t border-line pt-6">
      <Field label="What you tried">
        <input className={inputStyles} value={tried} onChange={(e) => setTried(e.target.value)} />
      </Field>
      <Field label="What you noticed">
        <textarea
          className={`${inputStyles} min-h-[80px] resize-none`}
          value={noticed}
          onChange={(e) => setNoticed(e.target.value)}
        />
      </Field>
      <Field label="Where it would apply" hint="Optional — this feeds the opportunity backlog.">
        <input className={inputStyles} value={applies} onChange={(e) => setApplies(e.target.value)} />
      </Field>
      <Button type="submit" disabled={!tried.trim() || !noticed.trim()}>
        {saved ? "Saved · update →" : "Save →"}
      </Button>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </form>
  );
}

// --- scoring ----------------------------------------------------------------

function ScorePanel({ revision }: { revision: number }) {
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [index, setIndex] = useState(0);
  const [scores, setScores] = useState<Record<string, number>>(
    Object.fromEntries(DIMENSIONS.map((d) => [d.value, 3])),
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<Opportunity[]>("/api/v1/session/opportunities")
      .then(setOpportunities)
      .catch(() => setOpportunities([]));
  }, [revision]);

  if (opportunities.length === 0) {
    return (
      <p className="measure-lede text-text-mute">
        Nothing to score yet. Opportunities appear once the room&apos;s contributions have been
        grouped.
      </p>
    );
  }

  const current = opportunities[index];
  if (!current) {
    return <p className="display-3 text-telemetry">That&apos;s all of them. Thank you.</p>;
  }

  async function submit() {
    setError(null);
    try {
      await api.post(`/api/v1/session/opportunities/${current.id}/scores`, { scores });
      setIndex((i) => i + 1);
      setScores(Object.fromEntries(DIMENSIONS.map((d) => [d.value, 3])));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not save those scores.");
    }
  }

  return (
    <div>
      <p className="meta uppercase text-text-mute">
        {index + 1} of {opportunities.length}
      </p>
      <p className="display-3 mt-3 text-text-hi">{current.title}</p>
      {current.summary ? (
        <p className="measure mt-2 text-[15px] text-text-lo">{current.summary}</p>
      ) : null}

      <div className="mt-8 space-y-4">
        {DIMENSIONS.map((dimension) => (
          <div key={dimension.value}>
            <span className="meta uppercase text-text-mute">{dimension.label}</span>
            <div className="mt-2 flex gap-1">
              {[1, 2, 3, 4, 5].map((value) => (
                <button
                  key={value}
                  type="button"
                  aria-label={`${dimension.label}: ${value}`}
                  aria-pressed={scores[dimension.value] === value}
                  onClick={() => setScores((s) => ({ ...s, [dimension.value]: value }))}
                  className={cx(
                    "meta h-10 flex-1 border transition-colors",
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

      <Button className="mt-8" onClick={submit}>
        {index + 1 === opportunities.length ? "Finish →" : "Next opportunity →"}
      </Button>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </div>
  );
}
