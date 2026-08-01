"use client";

/**
 * Step 03 — the workshop experience.
 *
 * Preview on the left, chat on the right, and three controls above them:
 *
 *   Launch workshop  — makes it reachable by attendees, then becomes Copy link
 *   Versions         — every earlier version, and a way back to one
 *   Attendee view    — opens what an attendee actually sees, live
 *
 * Attendee view opens the real join flow rather than a mock. A mock of the
 * participant chrome would drift from the thing it depicts, and the one question
 * the organizer is asking — "what will they see?" — deserves the real answer.
 */

import { useCallback, useEffect, useState } from "react";
import { DocumentFrame } from "@/components/DocumentFrame";
import { EditChat } from "@/components/EditChat";
import { Button, ErrorNote, cx } from "@/components/ui";
import {
  type ContentUrl,
  type Setup,
  type Workshop,
  type WorkshopVersion,
  api,
} from "@/lib/api";

export function ExperienceStep({
  base,
  setup,
  workshop,
  busy,
  act,
}: {
  base: string;
  setup: Setup;
  workshop: Workshop;
  busy: boolean;
  act: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const [versions, setVersions] = useState<WorkshopVersion[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [contentUrl, setContentUrl] = useState<string | null>(null);
  const [versionsOpen, setVersionsOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const rows = await api.get<WorkshopVersion[]>(`${base}/versions`).catch(() => []);
    setVersions(rows);
    setSelectedId((current) => current ?? rows.at(-1)?.id ?? null);
  }, [base]);

  useEffect(() => {
    void load();
  }, [load, setup.versions]);

  useEffect(() => {
    if (!selectedId) return;
    api
      .get<ContentUrl>(`${base}/versions/${selectedId}/content-url`)
      .then((d) => setContentUrl(d.url))
      .catch(() => setContentUrl(null));
  }, [base, selectedId]);

  if (!setup.has_experience) {
    return (
      <section className="border border-paper-line bg-paper-2 p-8 sm:p-10">
        <p className="meta uppercase text-text-mute-light">03</p>
        <h2 className="display-2 mt-3 text-text-hi-light">Build the workshop experience</h2>
        <p className="measure-lede mt-4">
          A web-native workshop built from the research — not slides. You shape it afterwards by
          asking for changes.
        </p>
        <Button
          className="mt-10"
          disabled={setup.research_status !== "succeeded" || busy}
          onClick={() => act(() => api.post(`${base}/experience/generate`))}
        >
          Generate the experience →
        </Button>
        {setup.research_status !== "succeeded" ? (
          <p className="meta mt-4 text-text-mute-light">Run the research in step 02 first.</p>
        ) : null}
      </section>
    );
  }

  const live = workshop.status === "live";
  const joinUrl =
    typeof window === "undefined" ? "" : `${window.location.origin}/join?code=${workshop.join_code}`;

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(joinUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Could not copy. The link is in the field below.");
    }
  }

  return (
    <div>
      {/* --- the three controls --------------------------------------------- */}
      <div className="flex flex-wrap items-center gap-4 border-b border-paper-line pb-6">
        {live ? (
          <button
            onClick={copyLink}
            className="meta bg-signal px-5 py-3 uppercase tracking-[0.14em] text-white transition-colors hover:bg-signal-deep"
          >
            {copied ? "Link copied ✓" : "Copy attendee link"}
          </button>
        ) : (
          <button
            onClick={() => act(() => api.post(`${base}/live`))}
            disabled={busy}
            className="meta bg-signal px-5 py-3 uppercase tracking-[0.14em] text-white transition-colors hover:bg-signal-deep disabled:opacity-40"
          >
            Launch workshop →
          </button>
        )}

        <button
          onClick={() => setVersionsOpen(true)}
          className="meta border border-paper-line px-5 py-3 uppercase tracking-[0.14em] text-text-hi-light transition-colors hover:border-signal hover:text-signal"
        >
          Versions · {versions.length}
        </button>

        <a
          href={joinUrl}
          target="_blank"
          rel="noreferrer noopener"
          className={cx(
            "meta border px-5 py-3 uppercase tracking-[0.14em] transition-colors",
            live
              ? "border-paper-line text-text-hi-light hover:border-signal hover:text-signal"
              : "pointer-events-none border-paper-line text-text-mute-light opacity-45",
          )}
        >
          Attendee view ↗
        </a>

        {live ? (
          <span className="meta uppercase text-telemetry">
            Live · code {workshop.join_code}
          </span>
        ) : (
          <span className="meta uppercase text-text-mute-light">
            Attendees can join once you launch
          </span>
        )}
      </div>

      {error ? <ErrorNote>{error}</ErrorNote> : null}

      {/* --- preview beside the chat ---------------------------------------- */}
      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div>
          {contentUrl ? (
            <DocumentFrame
              src={contentUrl}
              title="Workshop Experience preview"
              className="w-full border border-paper-line bg-ink"
              style={{ aspectRatio: "16 / 10" }}
            />
          ) : (
            <div className="flex aspect-[16/10] items-center justify-center border border-dashed border-paper-line">
              <p className="meta text-text-mute-light">Loading the preview…</p>
            </div>
          )}
          <p className="meta mt-3 text-text-mute-light">
            Attendees see this with the polls, questions and AI Lab controls around it.
          </p>
        </div>

        <div className="border border-paper-line bg-paper-2 p-6 text-text-lo-light">
          <EditChat
            base={base}
            versionId={selectedId}
            onNewVersion={(id) => {
              setSelectedId(id);
              void load();
            }}
          />
        </div>
      </div>

      {versionsOpen ? (
        <VersionsDialog
          versions={versions}
          selectedId={selectedId}
          onClose={() => setVersionsOpen(false)}
          onSelect={(id) => {
            setSelectedId(id);
            setVersionsOpen(false);
          }}
          onMakeLive={(id) =>
            act(async () => {
              await api.post(`${base}/versions/${id}/enable`);
              setVersionsOpen(false);
            })
          }
          busy={busy}
        />
      ) : null}
    </div>
  );
}

function VersionsDialog({
  versions,
  selectedId,
  onClose,
  onSelect,
  onMakeLive,
  busy,
}: {
  versions: WorkshopVersion[];
  selectedId: string | null;
  onClose: () => void;
  onSelect: (id: string) => void;
  onMakeLive: (id: string) => void;
  busy: boolean;
}) {
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Versions"
      className="fixed inset-0 z-40 flex items-center justify-center bg-ink/60 p-6"
    >
      <div className="max-h-[80dvh] w-full max-w-[560px] overflow-y-auto border border-paper-line bg-paper p-8">
        <div className="flex items-baseline justify-between">
          <h3 className="display-3 text-text-hi-light">Versions</h3>
          <button onClick={onClose} className="meta uppercase text-text-mute-light hover:text-signal">
            Close
          </button>
        </div>
        <p className="measure-lede mt-3">
          Nothing is ever overwritten. Go back to any earlier version, and make it the one
          attendees see.
        </p>

        <ul className="mt-8 border-t border-paper-line">
          {[...versions].reverse().map((version) => (
            <li key={version.id} className="border-b border-paper-line py-5">
              <div className="flex flex-wrap items-baseline justify-between gap-4">
                <div>
                  <p className="display-3 text-text-hi-light">
                    v{version.ordinal}
                    {version.enabled_at ? (
                      <span className="meta ml-3 uppercase text-telemetry">live</span>
                    ) : null}
                    {version.id === selectedId ? (
                      <span className="meta ml-3 uppercase text-text-mute-light">previewing</span>
                    ) : null}
                  </p>
                  <p className="meta mt-1 text-text-mute-light">
                    {new Date(version.created_at).toLocaleString()} · {version.kind}
                  </p>
                </div>
                <div className="flex items-center gap-5">
                  <button
                    onClick={() => onSelect(version.id)}
                    className="meta uppercase text-text-lo-light hover:text-signal"
                  >
                    Preview
                  </button>
                  {version.enabled_at ? null : (
                    <button
                      onClick={() => onMakeLive(version.id)}
                      disabled={busy}
                      className="meta uppercase text-text-lo-light hover:text-signal"
                    >
                      Make live
                    </button>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
