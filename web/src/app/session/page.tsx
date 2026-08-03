"use client";

/**
 * Participant mode.
 *
 * The pain-point gate comes before the Workshop Experience and is skippable, per
 * the product requirement. Once inside, the floating button keeps capture
 * available without taking anyone out of the workshop.
 */

import { useCallback, useEffect, useState } from "react";
import { DocumentFrame, type HostMessage } from "@/components/DocumentFrame";
import { FullscreenButton } from "@/components/Fullscreen";
import { ParticipantPanel, type PanelKey } from "@/components/SessionPanels";
import {
  AccentRule,
  Button,
  ErrorNote,
  Field,
  cx,
  inputStyles,
} from "@/components/ui";
import {
  ApiError,
  PAIN_POINT_CATEGORIES,
  api,
  type PainPoint,
  type PainPointCategory,
  type Participant,
  subscribeToEvents,
} from "@/lib/api";

type Stage = "gate" | "workshop" | "closed";

/** Per participant, so a shared device does not carry one person's place to the next. */
const enteredKey = (participantId: string) => `tilicho-entered-${participantId}`;

function hasEntered(participantId: string): boolean {
  try {
    return localStorage.getItem(enteredKey(participantId)) === "1";
  } catch {
    return false; // private mode: the gate is skippable in one tap anyway
  }
}

function rememberEntered(participantId: string): void {
  try {
    localStorage.setItem(enteredKey(participantId), "1");
  } catch {
    /* nothing to do — worst case they see the gate again */
  }
}

export default function SessionPage() {
  const [stage, setStage] = useState<Stage>("gate");
  const [participant, setParticipant] = useState<Participant | null>(null);
  const [contentUrl, setContentUrl] = useState<string | null>(null);
  const [documentError, setDocumentError] = useState<string | null>(null);
  const [captureOpen, setCaptureOpen] = useState(false);
  const [panel, setPanel] = useState<PanelKey | null>(null);
  const [hasNext, setHasNext] = useState(false);
  // Which of the two parts of the workshop this person is on. Everyone lands
  // on the presentation, including someone who joins after the room moved —
  // arriving late should not mean skipping the workshop.
  const [part, setPart] = useState<"presentation" | "analysis">("presentation");
  const [mine, setMine] = useState<PainPoint[]>([]);
  // Bumped on every event the room produces. The panels read it and reload,
  // so a question asked, a poll released or a lab corrected reaches an open
  // panel without anyone touching their phone.
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    api
      .get<Participant>("/api/v1/me")
      .then((p) => {
        setParticipant(p);
        // Someone who is already through the gate and reloads — a phone waking
        // up, a dropped connection — belongs back in the workshop, not at the
        // "before we start" screen they answered ten minutes ago.
        if (hasEntered(p.id)) setStage("workshop");
      })
      .catch(() => {});
    api.get<PainPoint[]>("/api/v1/pain-points/mine").then(setMine).catch(() => {});
  }, []);

  useEffect(() => {
    if (stage !== "workshop") return;
    let stopped = false;
    async function load() {
      try {
        const d = await api.get<{
          url: string;
          ordinal: number;
          has_next: boolean;
        }>(`/api/v1/session/content-url?stage=${part}`);
        if (stopped) return;
        setContentUrl(d.url);
        setHasNext(d.has_next);
      } catch (e) {
        if (stopped || !(e instanceof ApiError)) return;
        // The organizer disabled it, or the scheduled time ran out. That is a
        // normal ending, not an error to leave the room staring at.
        if (e.code === "workshop_not_open") {
          setStage("closed");
          return;
        }
        setDocumentError(
          e.status === 404 ? "The facilitator has not published anything yet." : e.message,
        );
      }
    }
    void load();
    // The facilitator opens the gate mid-session; "Next" must appear without
    // anyone reloading the page.
    const timer = setInterval(load, 5000);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [stage, part, revision]);

  useEffect(() => {
    if (stage !== "workshop") return;
    // The server has published these all along; nothing was listening.
    return subscribeToEvents("/api/v1/session/events/stream", () =>
      setRevision((n) => n + 1),
    );
  }, [stage]);

  const onSubmitted = useCallback((point: PainPoint) => {
    setMine((current) => [point, ...current]);
  }, []);

  const onFrameMessage = useCallback(
    async (message: HostMessage) => {
      // Generated code cannot reach the API. It asks; the host decides and calls.
      if (message.type !== "SUBMIT_PAIN_POINT") return;
      const { text, category } = message.payload;
      if (typeof text !== "string" || !text.trim()) return;
      const valid = PAIN_POINT_CATEGORIES.some((c) => c.value === category);
      try {
        const created = await api.post<PainPoint>("/api/v1/pain-points", {
          text: text.slice(0, 2000),
          category: valid ? category : "pain_point",
          source: "floating",
        });
        onSubmitted(created);
      } catch {
        /* the document is not told whether this worked — it has no error surface */
      }
    },
    [onSubmitted],
  );

  if (stage === "closed") {
    return (
      <main className="min-h-dvh bg-surface text-text-lo">
        <div className="shell flex min-h-dvh max-w-[560px] flex-col justify-center py-[78px]">
          <p className="kicker text-text-mute">This session</p>
          <h1 className="display-1 mt-6 text-text-hi">The workshop is closed.</h1>
          <AccentRule className="mt-8" />
          <p className="measure-lede mt-8">
            Everything you contributed has been saved and goes into the opportunity backlog.
            If this is a mistake, ask the facilitator to open it again.
          </p>
        </div>
      </main>
    );
  }

  if (stage === "gate") {
    return (
      <PainPointGate
        name={participant?.name}
        onSubmitted={onSubmitted}
        onContinue={() => {
          if (participant) rememberEntered(participant.id);
          setStage("workshop");
        }}
      />
    );
  }

  return (
    <main className="relative min-h-dvh bg-surface">
      {contentUrl ? (
        <DocumentFrame
          src={contentUrl}
          title="Workshop Experience"
          onMessage={onFrameMessage}
          className="h-dvh w-full border-0"
        />
      ) : (
        <div className="flex min-h-dvh items-center px-7">
          <div>
            <p className="kicker text-text-mute">Standing by</p>
            <p className="display-2 mt-4 text-text-hi">
              {documentError ?? "Loading the workshop…"}
            </p>
            <AccentRule className="mt-8" />
          </div>
        </div>
      )}

      {/* Over the document, out of the way of the bar. On a phone this gives
          back the third of the screen the browser chrome was using. */}
      <FullscreenButton
        className="fixed right-5 top-5 z-20 border border-line bg-surface-2/90 px-4 py-2.5 text-text-mute hover:text-text-hi"
      />

      {hasNext ? (
        <button
          onClick={() => {
            setPart("analysis");
            setHasNext(false);
          }}
          className="fixed inset-x-0 bottom-[76px] z-20 mx-auto flex w-[calc(100%-56px)] max-w-[420px] items-center justify-center gap-3 bg-signal py-4 text-white transition-colors hover:bg-signal-deep"
        >
          <span className="meta uppercase tracking-[0.14em]">Next →</span>
        </button>
      ) : null}

      <nav className="fixed inset-x-0 bottom-0 z-20 flex border-t border-line bg-surface-2">
        {(
          [
            ["polls", "Vote"],
            ["ask", "Ask"],
            ["lab", "Lab"],
            ["score", "Score"],
          ] as [PanelKey, string][]
        ).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setPanel(key)}
            className="meta flex-1 py-5 uppercase tracking-[0.14em] text-text-mute transition-colors hover:text-text-hi"
          >
            {label}
          </button>
        ))}
        <button
          onClick={() => setCaptureOpen(true)}
          className="meta flex-1 bg-signal py-5 uppercase tracking-[0.14em] text-white transition-colors hover:bg-signal-deep"
        >
          + Add
        </button>
      </nav>

      {panel ? (
        <ParticipantPanel
          panel={panel}
          onClose={() => setPanel(null)}
          revision={revision}
        />
      ) : null}

      {captureOpen ? (
        <CaptureSheet
          onClose={() => setCaptureOpen(false)}
          onSubmitted={(p) => {
            onSubmitted(p);
            setCaptureOpen(false);
          }}
          count={mine.length}
        />
      ) : null}
    </main>
  );
}

function PainPointGate({
  name,
  onSubmitted,
  onContinue,
}: {
  name?: string;
  onSubmitted: (point: PainPoint) => void;
  onContinue: () => void;
}) {
  const [added, setAdded] = useState(0);

  return (
    <main className="min-h-dvh bg-surface text-text-lo">
      <div className="shell flex min-h-dvh max-w-[560px] flex-col justify-center py-[78px]">
        <p className="kicker text-text-mute">Before we start{name ? `, ${name}` : ""}</p>
        <h1 className="display-1 mt-6 text-text-hi">
          What takes too long where you sit?
        </h1>
        <AccentRule className="mt-8" />
        <p className="measure-lede mt-8">
          Anything slow, manual, repetitive, or simply annoying. There are no wrong answers, and
          you can add more at any point during the session.
        </p>

        <div className="mt-12">
          <PainPointForm
            source="pre_gate"
            onSubmitted={(p) => {
              onSubmitted(p);
              setAdded((n) => n + 1);
            }}
          />
        </div>

        <div className="mt-12 flex flex-wrap items-center gap-6 border-t border-line pt-8">
          <Button onClick={onContinue} variant={added > 0 ? "primary" : "ghost"}>
            {added > 0 ? "Continue to the workshop →" : "Skip for now →"}
          </Button>
          {added > 0 ? (
            <p className="meta uppercase text-telemetry">
              {added} added
            </p>
          ) : null}
        </div>
      </div>
    </main>
  );
}

function CaptureSheet({
  onClose,
  onSubmitted,
  count,
}: {
  onClose: () => void;
  onSubmitted: (point: PainPoint) => void;
  count: number;
}) {
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-30 flex items-end justify-center bg-scrim sm:items-center">
      <div className="w-full max-w-[520px] border-t border-line bg-surface-2 p-7 sm:border">
        <div className="flex items-baseline justify-between">
          <p className="kicker text-text-mute">Add to the backlog</p>
          <button onClick={onClose} className="meta uppercase text-text-mute hover:text-signal">
            Close
          </button>
        </div>
        <p className="meta mt-2 text-text-mute">
          {count} contribution{count === 1 ? "" : "s"} from you so far
        </p>
        <div className="mt-8">
          <PainPointForm source="floating" onSubmitted={onSubmitted} autoFocus />
        </div>
      </div>
    </div>
  );
}

function PainPointForm({
  onSubmitted,
  autoFocus,
  // Whether this was said before the room saw any of our content, or during
  // the session. The backlog reads differently depending on the answer, and
  // recording everything as "floating" throws that away.
  source,
}: {
  onSubmitted: (point: PainPoint) => void;
  autoFocus?: boolean;
  source: "pre_gate" | "floating";
}) {
  const [text, setText] = useState("");
  const [category, setCategory] = useState<PainPointCategory>("pain_point");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<PainPoint>("/api/v1/pain-points", {
        text: text.trim(),
        category,
        source,
      });
      onSubmitted(created);
      setText("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not save that.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <Field label="What is it?">
        <textarea
          className={`${inputStyles} min-h-[92px] resize-none`}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Month-end close takes nine days and three spreadsheets"
          autoFocus={autoFocus}
          aria-label="Describe it"
        />
      </Field>

      <fieldset className="mt-8">
        <legend className="kicker mb-3 text-text-mute">Type</legend>
        <div className="flex flex-wrap gap-2">
          {PAIN_POINT_CATEGORIES.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => setCategory(option.value)}
              aria-pressed={category === option.value}
              className={cx(
                "meta border px-4 py-2.5 uppercase tracking-[0.1em] transition-colors",
                // Selection reads as white, not red — the one red moment on this
                // view is the primary action.
                category === option.value
                  ? "border-text-hi text-text-hi"
                  : "border-line-strong text-text-mute hover:border-line-strong",
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
      </fieldset>

      <Button type="submit" className="mt-8" disabled={busy || !text.trim()}>
        {busy ? "Adding…" : "Add →"}
      </Button>
      {error ? <ErrorNote>{error}</ErrorNote> : null}
    </form>
  );
}
