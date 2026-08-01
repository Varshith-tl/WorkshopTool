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
import {
  AccentRule,
  Button,
  ErrorNote,
  Field,
  cx,
  inputStylesDark,
} from "@/components/ui";
import {
  ApiError,
  PAIN_POINT_CATEGORIES,
  api,
  type PainPoint,
  type PainPointCategory,
  type Participant,
} from "@/lib/api";

type Stage = "gate" | "workshop";

export default function SessionPage() {
  const [stage, setStage] = useState<Stage>("gate");
  const [participant, setParticipant] = useState<Participant | null>(null);
  const [html, setHtml] = useState<string | null>(null);
  const [documentError, setDocumentError] = useState<string | null>(null);
  const [captureOpen, setCaptureOpen] = useState(false);
  const [mine, setMine] = useState<PainPoint[]>([]);

  useEffect(() => {
    api.get<Participant>("/api/v1/me").then(setParticipant).catch(() => {});
    api.get<PainPoint[]>("/api/v1/pain-points/mine").then(setMine).catch(() => {});
  }, []);

  useEffect(() => {
    if (stage !== "workshop") return;
    api
      .get<{ html: string }>("/api/v1/session/document")
      .then((d) => setHtml(d.html))
      .catch((e: ApiError) =>
        setDocumentError(
          e.status === 404 ? "The facilitator has not published anything yet." : e.message,
        ),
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

  if (stage === "gate") {
    return (
      <PainPointGate
        name={participant?.name}
        onSubmitted={onSubmitted}
        onContinue={() => setStage("workshop")}
      />
    );
  }

  return (
    <main className="relative min-h-dvh bg-ink">
      {html ? (
        <DocumentFrame
          html={html}
          title="Workshop Experience"
          onMessage={onFrameMessage}
          className="h-dvh w-full border-0"
        />
      ) : (
        <div className="flex min-h-dvh items-center px-7">
          <div>
            <p className="kicker text-text-mute-dark">Standing by</p>
            <p className="display-2 mt-4 text-text-hi-dark">
              {documentError ?? "Loading the workshop…"}
            </p>
            <AccentRule className="mt-8" />
          </div>
        </div>
      )}

      <button
        onClick={() => setCaptureOpen(true)}
        className="fixed bottom-7 right-7 z-20 flex h-14 items-center gap-3 bg-signal px-6 text-white transition-colors hover:bg-signal-deep"
      >
        <span className="text-[22px] leading-none">+</span>
        <span className="meta uppercase tracking-[0.14em]">Add</span>
      </button>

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
    <main className="min-h-dvh bg-ink text-text-lo-dark">
      <div className="shell flex min-h-dvh max-w-[560px] flex-col justify-center py-[78px]">
        <p className="kicker text-text-mute-dark">Before we start{name ? `, ${name}` : ""}</p>
        <h1 className="display-1 mt-6 text-text-hi-dark">
          What takes too long where you sit?
        </h1>
        <AccentRule className="mt-8" />
        <p className="measure-lede mt-8">
          Anything slow, manual, repetitive, or simply annoying. There are no wrong answers, and
          you can add more at any point during the session.
        </p>

        <div className="mt-12">
          <PainPointForm
            onSubmitted={(p) => {
              onSubmitted(p);
              setAdded((n) => n + 1);
            }}
          />
        </div>

        <div className="mt-12 flex flex-wrap items-center gap-6 border-t border-white/10 pt-8">
          <Button onClick={onContinue} variant={added > 0 ? "primary" : "ghost"} tone="dark">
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
    <div className="fixed inset-0 z-30 flex items-end justify-center bg-ink/80 sm:items-center">
      <div className="w-full max-w-[520px] border-t border-white/10 bg-ink-2 p-7 sm:border">
        <div className="flex items-baseline justify-between">
          <p className="kicker text-text-mute-dark">Add to the backlog</p>
          <button onClick={onClose} className="meta uppercase text-text-mute-dark hover:text-signal">
            Close
          </button>
        </div>
        <p className="meta mt-2 text-text-mute-dark">
          {count} contribution{count === 1 ? "" : "s"} from you so far
        </p>
        <div className="mt-8">
          <PainPointForm onSubmitted={onSubmitted} autoFocus />
        </div>
      </div>
    </div>
  );
}

function PainPointForm({
  onSubmitted,
  autoFocus,
}: {
  onSubmitted: (point: PainPoint) => void;
  autoFocus?: boolean;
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
        source: "floating",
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
      <Field label="What is it?" tone="dark">
        <textarea
          className={`${inputStylesDark} min-h-[92px] resize-none`}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Month-end close takes nine days and three spreadsheets"
          autoFocus={autoFocus}
          aria-label="Describe it"
        />
      </Field>

      <fieldset className="mt-8">
        <legend className="kicker mb-3 text-text-mute-dark">Type</legend>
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
                  ? "border-text-hi-dark text-text-hi-dark"
                  : "border-white/15 text-text-mute-dark hover:border-white/30",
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
