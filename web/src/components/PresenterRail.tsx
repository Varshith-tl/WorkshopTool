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
import {
  ApiError,
  LAB_SURFACES,
  PAIN_POINT_CATEGORIES,
  type PainPointCategory,
  type Exercise,
  type Poll,
  type Question,
  type Workshop,
  api,
} from "@/lib/api";

export type RailTab = "questions" | "polls" | "lab" | "capture";

export const RAIL_TABS: { key: RailTab; label: string }[] = [
  { key: "questions", label: "Questions" },
  { key: "polls", label: "Polls" },
  { key: "lab", label: "Lab" },
  { key: "capture", label: "Capture" },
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

  return (
    <div>
      {/* The organizer putting a question to the room, rather than only
          triaging the room's — spec 2.1. */}
      <AskTheRoom base={base} act={act} />

      {questions.length === 0 ? (
        <p className="meta mt-6 text-text-mute">Nothing asked yet.</p>
      ) : null}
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

// --- the stage gate ---------------------------------------------------------

/**
 * Next, and Allow.
 *
 * Two buttons rather than one, because they are two decisions. The organizer
 * walks into the analysis first — to see what the room is about to see, and to
 * have the first number on screen before anyone asks about it. Allow is the
 * separate act of letting the room follow.
 *
 * Collapsing them into a single "publish" was the old behaviour, and it meant
 * the organizer could never be a step ahead of the room.
 */
export function StageControl({
  base,
  workshop,
  stage,
  onStage,
  onWorkshopChange,
}: {
  base: string;
  workshop: Workshop;
  stage: "presentation" | "analysis";
  onStage: (stage: "presentation" | "analysis") => void;
  onWorkshopChange: (workshop: Workshop) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Nothing to move to. Saying so belongs in the console, where it is built —
  // a disabled button here would just be a question with no answer on it.
  if (!workshop.analysis_version_id) return null;

  const allowed = workshop.stage_gate === "allowed";

  async function setGate(gate: "locked" | "allowed") {
    setBusy(true);
    setError(null);
    try {
      onWorkshopChange(await api.put<Workshop>(`${base}/stage-gate`, { gate }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "That did not work.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-5">
      {allowed ? (
        <span className="meta uppercase text-telemetry">Room can follow</span>
      ) : null}

      <button
        onClick={() => onStage(stage === "analysis" ? "presentation" : "analysis")}
        className="meta border border-line px-4 py-2.5 uppercase tracking-[0.14em] text-text-lo hover:text-text-hi"
      >
        {stage === "analysis" ? "← Presentation" : "Next →"}
      </button>

      <button
        onClick={() => setGate(allowed ? "locked" : "allowed")}
        disabled={busy}
        className={cx(
          "meta border px-4 py-2.5 uppercase tracking-[0.14em]",
          allowed
            ? "border-line text-text-mute hover:text-text-hi"
            : "border-signal bg-signal text-white hover:bg-signal-deep",
        )}
      >
        {allowed ? "Hold the room" : "Allow"}
      </button>

      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </div>
  );
}

/** One line, one button. Mid-sentence is not the time for a form. */
function AskTheRoom({
  base,
  act,
}: {
  base: string;
  act: (fn: () => Promise<unknown>) => Promise<unknown>;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function ask() {
    setBusy(true);
    setError(null);
    try {
      await act(() => api.post(`${base}/questions`, { text: text.trim() }));
      setText("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "That did not send.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mb-6 border-b border-line pb-6">
      <textarea
        className={`${inputStyles} min-h-[64px] resize-none`}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Put a question to the room"
        aria-label="Put a question to the room"
      />
      <Button className="mt-3" disabled={busy || !text.trim()} onClick={ask}>
        Ask the room →
      </Button>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </div>
  );
}

/**
 * Somebody says it out loud and never types it.
 *
 * It goes into the backlog like any other contribution, but with no
 * participant behind it — so it is grouped and costed, and counts as nobody's
 * voice. Voices are what every figure in the economics multiplies by.
 */
export function RailCapture({
  base,
  act,
}: {
  base: string;
  act: (fn: () => Promise<unknown>) => Promise<unknown>;
}) {
  const [text, setText] = useState("");
  const [category, setCategory] = useState<PainPointCategory>("pain_point");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function add() {
    setBusy(true);
    setError(null);
    try {
      await act(() => api.post(`${base}/pain-points`, { text: text.trim(), category }));
      setText("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "That did not save.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="meta mb-4 text-text-mute">
        For what the room says out loud. It joins the backlog, and counts as nobody&apos;s voice.
      </p>
      <textarea
        className={`${inputStyles} min-h-[80px] resize-none`}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Month-end close takes nine days"
        aria-label="What was said"
      />
      <div className="mt-3 flex flex-wrap gap-2">
        {PAIN_POINT_CATEGORIES.map((option) => (
          <button
            key={option.value}
            type="button"
            onClick={() => setCategory(option.value)}
            aria-pressed={category === option.value}
            className={cx(
              "meta border px-3 py-2 uppercase tracking-[0.1em]",
              category === option.value
                ? "border-text-hi text-text-hi"
                : "border-line-strong text-text-mute",
            )}
          >
            {option.label}
          </button>
        ))}
      </div>
      <Button className="mt-4" disabled={busy || !text.trim()} onClick={add}>
        Add to the backlog →
      </Button>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </div>
  );
}
