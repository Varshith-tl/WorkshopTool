"use client";

/**
 * The controls a facilitator reaches for mid-sentence.
 *
 * The run console's panels are for authoring: two columns, a full-width form,
 * room to think. This is the other job — you are talking, the room is watching
 * the projector, and you need to launch a poll or answer a question without
 * losing your place.
 *
 * So: the same actions, one column, and every form collapsed to the fewest
 * fields that still make sense. Creating a poll here launches it in the same
 * press, because nobody writes a poll mid-session and then leaves it in draft.
 * Anything that needs more room than this stays in the console.
 */

import { useState } from "react";
import { Button, ErrorNote, cx, inputStyles } from "@/components/ui";
import { LAB_SURFACES, type Exercise, type Poll, type Question, api } from "@/lib/api";

export type RailTab = "questions" | "polls" | "lab";

export const RAIL_TABS: { key: RailTab; label: string }[] = [
  { key: "questions", label: "Questions" },
  { key: "polls", label: "Polls" },
  { key: "lab", label: "Lab" },
];

// --- questions --------------------------------------------------------------

export function RailQuestions({
  base,
  questions,
  act,
}: {
  base: string;
  questions: Question[];
  act: (fn: () => Promise<unknown>) => Promise<unknown>;
}) {
  const open = questions.filter((q) => q.status === "open");
  const handled = questions.filter((q) => q.status !== "open");

  if (questions.length === 0) {
    return <p className="meta text-text-mute">Nothing asked yet.</p>;
  }

  return (
    <div>
      {/* Open first, always. Answered ones are history and go underneath. */}
      <ul>
        {open.map((question) => (
          <li key={question.id} className="border-b border-line py-4">
            <p className="text-[15px] text-text-hi">{question.text}</p>
            <div className="mt-3 flex gap-5">
              <button
                onClick={() =>
                  act(() => api.post(`${base}/questions/${question.id}/status`, {
                    status: "answered",
                  }))
                }
                className="meta uppercase text-telemetry hover:text-signal-ink"
              >
                Answered
              </button>
              <button
                onClick={() =>
                  act(() => api.post(`${base}/questions/${question.id}/status`, {
                    status: "dismissed",
                  }))
                }
                className="meta uppercase text-text-mute hover:text-signal-ink"
              >
                Dismiss
              </button>
            </div>
          </li>
        ))}
      </ul>

      {handled.length > 0 ? (
        <details className="mt-5">
          <summary className="meta cursor-pointer uppercase text-text-mute">
            {handled.length} dealt with
          </summary>
          <ul className="mt-3">
            {handled.map((question) => (
              <li key={question.id} className="border-b border-line py-3">
                <p className="text-[14px] text-text-mute">{question.text}</p>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

// --- polls ------------------------------------------------------------------

export function RailPolls({
  base,
  polls,
  act,
}: {
  base: string;
  polls: Poll[];
  act: (fn: () => Promise<unknown>) => Promise<unknown>;
}) {
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const parsed = options
    .split("\n")
    .map((o) => o.trim())
    .filter(Boolean);

  async function createAndLaunch() {
    setBusy(true);
    setError(null);
    try {
      await act(async () => {
        const poll = await api.post<Poll>(`${base}/polls`, {
          question: question.trim(),
          options: parsed,
        });
        // Straight to open. A poll written while the room waits is a poll you
        // meant to ask, and a second click is a second thing to remember.
        await api.post(`${base}/polls/${poll.id}/launch`);
      });
      setQuestion("");
      setOptions("");
    } catch {
      setError("Could not start that poll.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <ul>
        {polls.map((poll) => {
          const total = poll.options.reduce((sum, o) => sum + (o.votes ?? 0), 0);
          return (
            <li key={poll.id} className="border-b border-line py-4">
              <div className="flex items-baseline justify-between gap-3">
                <p className="text-[15px] text-text-hi">{poll.question}</p>
                {poll.status === "draft" ? (
                  <button
                    onClick={() => act(() => api.post(`${base}/polls/${poll.id}/launch`))}
                    className="meta shrink-0 uppercase text-telemetry hover:text-signal-ink"
                  >
                    Launch
                  </button>
                ) : poll.status === "open" ? (
                  <button
                    onClick={() => act(() => api.post(`${base}/polls/${poll.id}/reveal`))}
                    className="meta shrink-0 uppercase text-telemetry hover:text-signal-ink"
                  >
                    Reveal
                  </button>
                ) : (
                  <span className="meta shrink-0 uppercase text-text-mute">revealed</span>
                )}
              </div>
              {/* Counts while it is open — reading the room is the point. */}
              <ul className="mt-3 space-y-1">
                {poll.options.map((option) => {
                  const votes = option.votes ?? 0;
                  const share = total ? Math.round((votes / total) * 100) : 0;
                  return (
                    <li key={option.id} className="flex items-baseline justify-between gap-3">
                      <span className="text-[13px] text-text-lo">{option.label}</span>
                      <span className="meta text-text-mute">
                        {votes} · {share}%
                      </span>
                    </li>
                  );
                })}
              </ul>
            </li>
          );
        })}
      </ul>

      <div className="mt-6 border-t border-line pt-5">
        <p className="kicker mb-3 text-text-mute">Ask the room now</p>
        <input
          className={inputStyles}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Where would AI help most?"
          aria-label="Poll question"
        />
        <textarea
          className={`${inputStyles} mt-3 min-h-[80px] resize-none`}
          value={options}
          onChange={(e) => setOptions(e.target.value)}
          placeholder={"Finance\nOperations"}
          aria-label="Poll options"
        />
        <Button
          variant="ghost"
          className="mt-3 w-full justify-center"
          disabled={busy || !question.trim() || parsed.length < 2}
          onClick={createAndLaunch}
        >
          {busy ? "Starting…" : "Create and launch →"}
        </Button>
        {error ? <ErrorNote>{error}</ErrorNote> : null}
      </div>
    </div>
  );
}

// --- lab --------------------------------------------------------------------

export function RailLab({
  base,
  exercises,
  act,
}: {
  base: string;
  exercises: Exercise[];
  act: (fn: () => Promise<unknown>) => Promise<unknown>;
}) {
  const [title, setTitle] = useState("");
  const [instructions, setInstructions] = useState("");
  const [surface, setSurface] = useState<(typeof LAB_SURFACES)[number]["value"]>("gemini");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function createAndStart() {
    setBusy(true);
    setError(null);
    try {
      await act(async () => {
        const chosen = LAB_SURFACES.find((s) => s.value === surface)!;
        const exercise = await api.post<Exercise>(`${base}/exercises`, {
          title: title.trim(),
          instructions: instructions.trim(),
          surface,
          deep_link: chosen.host,
          suggested_prompt: null,
        });
        await api.post(`${base}/exercises/${exercise.id}/activate`);
      });
      setTitle("");
      setInstructions("");
    } catch {
      setError("Could not start that exercise.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <ul>
        {exercises.map((exercise) => (
          <li key={exercise.id} className="border-b border-line py-4">
            <div className="flex items-baseline justify-between gap-3">
              <p className="text-[15px] text-text-hi">{exercise.title}</p>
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
                  "meta shrink-0 uppercase hover:text-signal-ink",
                  exercise.is_active ? "text-telemetry" : "text-text-mute",
                )}
              >
                {exercise.is_active ? "Live · stop" : "Start"}
              </button>
            </div>
            <p className="meta mt-1 uppercase text-text-mute">
              {exercise.surface.replace(/_/g, " ")}
            </p>
          </li>
        ))}
      </ul>

      <div className="mt-6 border-t border-line pt-5">
        <p className="kicker mb-3 text-text-mute">Send them to a tool now</p>
        <input
          className={inputStyles}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Summarise a meeting"
          aria-label="Exercise title"
        />
        <textarea
          className={`${inputStyles} mt-3 min-h-[70px] resize-none`}
          value={instructions}
          onChange={(e) => setInstructions(e.target.value)}
          placeholder="Paste a transcript and ask for decisions and owners."
          aria-label="Exercise instructions"
        />
        <div className="mt-3 flex flex-wrap gap-2">
          {LAB_SURFACES.map((option) => (
            <button
              key={option.value}
              onClick={() => setSurface(option.value)}
              aria-pressed={surface === option.value}
              className={cx(
                "meta border px-3 py-2 uppercase transition-colors",
                surface === option.value
                  ? "border-text-hi bg-text-hi text-surface"
                  : "border-line text-text-mute hover:text-text-hi",
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
        <Button
          variant="ghost"
          className="mt-3 w-full justify-center"
          disabled={busy || !title.trim() || !instructions.trim()}
          onClick={createAndStart}
        >
          {busy ? "Starting…" : "Create and start →"}
        </Button>
        {error ? <ErrorNote>{error}</ErrorNote> : null}
      </div>
    </div>
  );
}
