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
  api,
} from "@/lib/api";
import { Button, ErrorNote, Field, Kicker, cx, inputStylesDark } from "@/components/ui";

export type PanelKey = "polls" | "ask" | "lab" | "score";

export function ParticipantPanel({
  panel,
  onClose,
}: {
  panel: PanelKey;
  onClose: () => void;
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
    <div className="fixed inset-0 z-30 flex items-end justify-center bg-ink/85 sm:items-center">
      <div className="max-h-[85dvh] w-full max-w-[560px] overflow-y-auto border-t border-white/10 bg-ink-2 p-7 sm:border">
        <div className="flex items-baseline justify-between">
          <Kicker>{titles[panel]}</Kicker>
          <button onClick={onClose} className="meta uppercase text-text-mute-dark hover:text-signal">
            Close
          </button>
        </div>
        <div className="mt-8">
          {panel === "polls" ? <PollsPanel /> : null}
          {panel === "ask" ? <AskPanel onDone={onClose} /> : null}
          {panel === "lab" ? <LabPanel /> : null}
          {panel === "score" ? <ScorePanel /> : null}
        </div>
      </div>
    </div>
  );
}

// --- polls ------------------------------------------------------------------

function PollsPanel() {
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
    const id = setInterval(load, 4000);
    return () => clearInterval(id);
  }, [load]);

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
    return <p className="measure-lede text-text-mute-dark">No polls are open right now.</p>;
  }

  return (
    <div className="space-y-10">
      {polls.map((poll) => {
        const total = poll.options.reduce((sum, o) => sum + (o.votes ?? 0), 0);
        const revealed = poll.status === "revealed";
        return (
          <div key={poll.id}>
            <p className="display-3 text-text-hi-dark">{poll.question}</p>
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
                        ? "border-text-hi-dark text-text-hi-dark"
                        : "border-white/15 text-text-lo-dark hover:border-white/30",
                    )}
                  >
                    <span className="flex items-baseline justify-between gap-4">
                      <span className="text-[15px]">{option.label}</span>
                      {revealed ? <span className="meta text-text-mute-dark">{share}%</span> : null}
                    </span>
                    {revealed ? (
                      <span className="mt-2 block h-[2px] bg-white/10">
                        <span className="block h-full bg-white/40" style={{ width: `${share}%` }} />
                      </span>
                    ) : null}
                  </button>
                );
              })}
            </div>
            <p className="meta mt-3 uppercase text-text-mute-dark">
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

function AskPanel({ onDone }: { onDone: () => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await api.post("/api/v1/questions", { text: text.trim() });
      setSent(true);
      setText("");
      setTimeout(onDone, 900);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not send that.");
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return <p className="display-3 text-telemetry">Sent to the facilitator.</p>;
  }

  return (
    <form onSubmit={submit}>
      <Field label="Your question" hint="The facilitator sees it immediately." tone="dark">
        <textarea
          className={`${inputStylesDark} min-h-[110px] resize-none`}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="How would this handle data residency?"
          autoFocus
        />
      </Field>
      <Button type="submit" className="mt-8" disabled={busy || !text.trim()}>
        {busy ? "Sending…" : "Send →"}
      </Button>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </form>
  );
}

// --- lab --------------------------------------------------------------------

function LabPanel() {
  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [active, setActive] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<Exercise[]>("/api/v1/session/exercises")
      .then(setExercises)
      .catch(() => setExercises([]));
  }, []);

  if (exercises.length === 0) {
    return (
      <p className="measure-lede text-text-mute-dark">
        No exercise is running yet. The facilitator will start one.
      </p>
    );
  }

  return (
    <div className="space-y-8">
      {exercises.map((exercise) => (
        <div key={exercise.id} className="border-b border-white/10 pb-8 last:border-0">
          <p className="display-3 text-text-hi-dark">{exercise.title}</p>
          <p className="measure mt-3 text-[15px] text-text-lo-dark">{exercise.instructions}</p>
          {exercise.suggested_prompt ? (
            <p className="mt-4 border-l-2 border-white/15 pl-4 font-mono text-[13px] text-text-lo-dark">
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
              className="meta uppercase text-text-mute-dark hover:text-signal"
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
    <form onSubmit={submit} className="mt-6 space-y-6 border-t border-white/10 pt-6">
      <Field label="What you tried" tone="dark">
        <input className={inputStylesDark} value={tried} onChange={(e) => setTried(e.target.value)} />
      </Field>
      <Field label="What you noticed" tone="dark">
        <textarea
          className={`${inputStylesDark} min-h-[80px] resize-none`}
          value={noticed}
          onChange={(e) => setNoticed(e.target.value)}
        />
      </Field>
      <Field label="Where it would apply" hint="Optional — this feeds the opportunity backlog." tone="dark">
        <input className={inputStylesDark} value={applies} onChange={(e) => setApplies(e.target.value)} />
      </Field>
      <Button type="submit" disabled={!tried.trim() || !noticed.trim()}>
        {saved ? "Saved · update →" : "Save →"}
      </Button>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </form>
  );
}

// --- scoring ----------------------------------------------------------------

function ScorePanel() {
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
  }, []);

  if (opportunities.length === 0) {
    return (
      <p className="measure-lede text-text-mute-dark">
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
      <p className="meta uppercase text-text-mute-dark">
        {index + 1} of {opportunities.length}
      </p>
      <p className="display-3 mt-3 text-text-hi-dark">{current.title}</p>
      {current.summary ? (
        <p className="measure mt-2 text-[15px] text-text-lo-dark">{current.summary}</p>
      ) : null}

      <div className="mt-8 space-y-4">
        {DIMENSIONS.map((dimension) => (
          <div key={dimension.value}>
            <span className="meta uppercase text-text-mute-dark">{dimension.label}</span>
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

      <Button className="mt-8" onClick={submit}>
        {index + 1 === opportunities.length ? "Finish →" : "Next opportunity →"}
      </Button>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </div>
  );
}
