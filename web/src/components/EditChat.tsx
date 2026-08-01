"use client";

/**
 * The chat edit loop.
 *
 * The organizer says what to change; a job runs the edit agent; a new version
 * appears beside the preview. Nothing is mutated, so every turn is a rollback
 * point — which is why "undo" here is just selecting an earlier version.
 *
 * The request is accepted (202), not performed, so this polls the job. When it
 * succeeds the parent switches the preview to the new version; when it fails
 * the reason is shown in the transcript rather than swallowed.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { Button, ErrorNote, Kicker, cx, inputStylesDark } from "@/components/ui";
import { ApiError, type EditTurn, type Job, api } from "@/lib/api";

export function EditChat({
  base,
  versionId,
  onNewVersion,
}: {
  base: string;
  versionId: string | null;
  onNewVersion: (versionId: string) => void;
}) {
  const [turns, setTurns] = useState<EditTurn[]>([]);
  const [instruction, setInstruction] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const loadTurns = useCallback(async () => {
    setTurns(await api.get<EditTurn[]>(`${base}/edit-turns`).catch(() => []));
  }, [base]);

  useEffect(() => {
    void loadTurns();
  }, [loadTurns]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns.length, pending]);

  async function send(event: React.FormEvent) {
    event.preventDefault();
    const text = instruction.trim();
    if (!text || !versionId) return;

    setPending(text);
    setInstruction("");
    setError(null);

    try {
      const { job_id } = await api.post<{ job_id: string }>(`${base}/edit`, {
        version_id: versionId,
        instruction: text,
      });

      const job = await waitForJob(job_id);
      await loadTurns();

      if (job.status === "succeeded" && job.result?.version_id) {
        onNewVersion(job.result.version_id as string);
      } else if (job.status === "failed") {
        setError(job.error ?? "The edit could not be applied.");
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not send that instruction.");
      await loadTurns();
    } finally {
      setPending(null);
    }
  }

  return (
    <section className="flex h-full flex-col">
      <Kicker>Edit by asking</Kicker>
      <p className="meta mt-3 text-text-mute-dark">
        Every instruction makes a new version. Nothing is overwritten, so you can always go back.
      </p>

      <div className="mt-6 flex-1 space-y-5 overflow-y-auto border-t border-white/10 pt-6">
        {turns.length === 0 && !pending ? (
          <p className="measure-lede text-text-mute-dark">
            Try &ldquo;shorten the opening headline&rdquo; or &ldquo;add a section on their
            depot network&rdquo;.
          </p>
        ) : null}

        {turns.map((turn) => (
          <div key={turn.id}>
            <p className="text-[15px] text-text-hi-dark">{turn.instruction}</p>
            <p
              className={cx(
                "meta mt-1 uppercase",
                turn.resulting_version_id ? "text-telemetry" : "text-signal",
              )}
            >
              {turn.resulting_version_id ? "applied" : "not applied"}
            </p>
          </div>
        ))}

        {pending ? (
          <div>
            <p className="text-[15px] text-text-lo-dark">{pending}</p>
            <p className="meta mt-1 uppercase text-text-mute-dark">Working…</p>
          </div>
        ) : null}
        <div ref={endRef} />
      </div>

      <form onSubmit={send} className="mt-6 border-t border-white/10 pt-6">
        <label className="sr-only" htmlFor="edit-instruction">
          What should change?
        </label>
        <textarea
          id="edit-instruction"
          className={`${inputStylesDark} min-h-[80px] resize-none`}
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          onKeyDown={(e) => {
            // Enter sends; Shift+Enter is a newline. A chat box that needs a
            // mouse to submit is a form pretending to be a conversation.
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send(e as unknown as React.FormEvent);
            }
          }}
          placeholder={versionId ? "What should change?" : "Create a version first"}
          disabled={!versionId || pending !== null}
        />
        <Button
          type="submit"
          variant="ghost"
          tone="dark"
          className="mt-4"
          disabled={!versionId || !instruction.trim() || pending !== null}
        >
          {pending ? "Working…" : "Send →"}
        </Button>
        {error ? <ErrorNote>{error}</ErrorNote> : null}
      </form>
    </section>
  );
}

/** Poll until the job settles. Edits are agent work, so they take as long as they take. */
async function waitForJob(jobId: string, timeoutMs = 120_000): Promise<Job> {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const job = await api.get<Job>(`/api/v1/jobs/${jobId}`);
    if (job.status === "succeeded" || job.status === "failed") return job;
    if (Date.now() > deadline) {
      return { ...job, status: "failed", error: "Timed out waiting for the edit." };
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
}
