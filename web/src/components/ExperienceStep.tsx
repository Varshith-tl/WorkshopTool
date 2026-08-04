"use client";

/**
 * Step 03 — the workshop experience.
 *
 * Preview on the left, chat on the right, and the controls above them:
 *
 *   Launch workshop  — while it is a draft. Once live this becomes a
 *                      "Launched" state marker, and Copy attendee link
 *                      appears beside it as a separate control.
 *   Versions         — every earlier version, and a way back to one
 *   Attendee view    — opens what an attendee actually sees, live
 *
 * The preview has a role toggle — spec §5 step 6 asks for both. It answers one
 * question quickly: does an attendee have a Next yet, given the gate. The
 * chrome it draws is explicitly a picture, and it says so on screen.
 *
 * "Attendee view ↗" is still here and still opens the real join flow, because
 * the toggle's chrome can drift from the thing it depicts and the real one
 * cannot. The two answer different questions: the toggle is a glance, the link
 * is the truth. If the toggle ever grows working controls, delete it — at that
 * point it is a second implementation of the session, and the second one will
 * be wrong.
 */

import { useCallback, useEffect, useState } from "react";
import {
  AdmissionState,
  AdmissionSwitch,
  ScheduleForm,
  formatWindow,
} from "@/components/Admission";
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

/** Whose view the preview is drawn as — spec §5 step 6. */
export type PreviewRole = "organizer" | "attendee";

export function ExperienceStep({
  base,
  setup,
  workshop,
  busy,
  act,
  onWorkshopChange,
}: {
  base: string;
  setup: Setup;
  workshop: Workshop;
  busy: boolean;
  act: (fn: () => Promise<unknown>) => Promise<void>;
  onWorkshopChange: (updated: Workshop) => void;
}) {
  const [versions, setVersions] = useState<WorkshopVersion[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [contentUrl, setContentUrl] = useState<string | null>(null);
  const [versionsOpen, setVersionsOpen] = useState(false);
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [previewRole, setPreviewRole] = useState<PreviewRole>("organizer");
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
      <section className="border border-line bg-surface-2 p-8 sm:p-10">
        <p className="meta uppercase text-text-mute">03</p>
        <h2 className="display-2 mt-3 text-text-hi">Build the workshop experience</h2>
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
          <p className="meta mt-4 text-text-mute">Run the research in step 02 first.</p>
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
      <div className="flex flex-wrap items-center gap-4 border-b border-line pb-6">
        {/* Launch does not turn into Copy. A primary action that silently
            becomes a different action leaves no trace of what happened, and
            the first question from the live side is "where did Launch go?".
            Once live there is no primary action left, so nothing is red —
            the red moment belonged to launching. */}
        {live ? (
          <span className="meta inline-flex items-center gap-3 border border-telemetry px-5 py-3 uppercase tracking-[0.14em] text-telemetry">
            <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-telemetry" />
            Launched
          </span>
        ) : (
          <button
            onClick={() => act(() => api.post(`${base}/live`))}
            disabled={busy}
            className="meta bg-signal px-5 py-3 uppercase tracking-[0.14em] text-white transition-colors hover:bg-signal-deep disabled:opacity-40"
          >
            Launch workshop →
          </button>
        )}

        {live ? (
          <button
            onClick={copyLink}
            className="meta border border-line px-5 py-3 uppercase tracking-[0.14em] text-text-hi transition-colors hover:border-signal hover:text-signal-ink"
          >
            {copied ? "Link copied ✓" : "Copy attendee link"}
          </button>
        ) : null}

        <button
          onClick={() => setVersionsOpen(true)}
          className="meta border border-line px-5 py-3 uppercase tracking-[0.14em] text-text-hi transition-colors hover:border-signal hover:text-signal-ink"
        >
          Versions · {versions.length}
        </button>

        {/* The way into presenting, from the screen the organizer is already
            on. It was only reachable from the run console, which is a screen
            you go to on the day — not the one you finish building on. */}
        <a
          href={`/w/${workshop.workspace_id}/workshops/${workshop.id}/present`}
          target="_blank"
          rel="noreferrer noopener"
          className="meta border border-line px-5 py-3 uppercase tracking-[0.14em] text-text-hi transition-colors hover:border-signal hover:text-signal-ink"
        >
          Present ↗
        </a>

        <a
          href={joinUrl}
          target="_blank"
          rel="noreferrer noopener"
          className={cx(
            "meta border px-5 py-3 uppercase tracking-[0.14em] transition-colors",
            live
              ? "border-line text-text-hi hover:border-signal hover:text-signal-ink"
              : "pointer-events-none border-line text-text-mute opacity-45",
          )}
        >
          Attendee view ↗
        </a>

        {live ? (
          <span className="meta uppercase text-text-mute">
            Code <span className="text-text-hi">{workshop.join_code}</span>
          </span>
        ) : (
          <span className="meta uppercase text-text-mute">
            Attendees can join once you launch
          </span>
        )}
      </div>

      {/* Launching publishes it; admission decides when the door is actually
          open. They are separate because a workshop is usually built days
          before anyone is meant to walk in — which is also why the schedule
          is settable here BEFORE launch, not only after it. */}
      <div className="mt-6 flex flex-wrap items-center gap-6 border-b border-line pb-6">
        {live ? <AdmissionSwitch workshop={workshop} onChange={onWorkshopChange} /> : null}
        <AdmissionState workshop={workshop} />
        <span className="meta uppercase text-text-mute">{formatWindow(workshop)}</span>
        <button
          onClick={() => setScheduleOpen((v) => !v)}
          className="meta uppercase text-text-lo hover:text-signal"
        >
          {scheduleOpen ? "Done" : workshop.scheduled_at ? "Change time →" : "Set a time →"}
        </button>
      </div>

      {scheduleOpen ? (
        <div className="mt-6 border border-line bg-surface-2 p-6">
          <ScheduleForm
            workshop={workshop}
            onChange={(updated) => {
              onWorkshopChange(updated);
              setScheduleOpen(false);
            }}
          />
        </div>
      ) : null}

      {error ? <ErrorNote>{error}</ErrorNote> : null}

      {/* Launched and open still means nothing if no version is published:
          the room would join and be told the facilitator has not published
          anything. The first version publishes itself, so this only shows if
          someone has since unpublished — but "attendees can join" must never
          be the only thing on screen when there is nothing for them to see. */}
      {live && versions.length > 0 && !workshop.live_version_id ? (
        <p role="alert" className="meta mt-6 border-l-2 border-signal pl-3 text-signal-ink">
          No version is published, so attendees who join see an empty room. Open Versions and
          make one live.
        </p>
      ) : null}

      {/* --- preview beside the chat ---------------------------------------- */}
      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1fr)_360px]">
        <ExperiencePreview
          contentUrl={contentUrl}
          workshop={workshop}
          role={previewRole}
          onRole={setPreviewRole}
        />

        <div className="border border-line bg-surface-2 p-6 text-text-lo">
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
          liveVersionId={workshop.live_version_id}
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

export function VersionsDialog({
  versions,
  selectedId,
  // Which version the room is on. NOT `enabled_at` — that marks every version
  // that was ever published, so after a revert more than one carries it.
  liveVersionId,
  onClose,
  onSelect,
  onMakeLive,
  busy,
}: {
  versions: WorkshopVersion[];
  selectedId: string | null;
  liveVersionId: string | null;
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
      className="fixed inset-0 z-40 flex items-center justify-center bg-scrim p-6"
    >
      <div className="max-h-[80dvh] w-full max-w-[560px] overflow-y-auto border border-line bg-surface p-8">
        <div className="flex items-baseline justify-between">
          <h3 className="display-3 text-text-hi">Versions</h3>
          <button onClick={onClose} className="meta uppercase text-text-mute hover:text-signal">
            Close
          </button>
        </div>
        <p className="measure-lede mt-3">
          Nothing is ever overwritten. Go back to any earlier version, and make it the one
          attendees see.
        </p>

        <ul className="mt-8 border-t border-line">
          {[...versions].reverse().map((version) => (
            <li key={version.id} className="border-b border-line py-5">
              <div className="flex flex-wrap items-baseline justify-between gap-4">
                <div>
                  <p className="display-3 text-text-hi">
                    v{version.ordinal}
                    {version.id === liveVersionId ? (
                      <span className="meta ml-3 uppercase text-telemetry">live</span>
                    ) : null}
                    {version.id === selectedId ? (
                      <span className="meta ml-3 uppercase text-text-mute">previewing</span>
                    ) : null}
                  </p>
                  <p className="meta mt-1 text-text-mute">
                    {new Date(version.created_at).toLocaleString()} · {version.kind}
                  </p>
                </div>
                <div className="flex items-center gap-5">
                  <button
                    onClick={() => onSelect(version.id)}
                    className="meta uppercase text-text-lo hover:text-signal"
                  >
                    Preview
                  </button>
                  {version.id === liveVersionId ? null : (
                    <button
                      onClick={() => onMakeLive(version.id)}
                      disabled={busy}
                      className="meta uppercase text-text-lo hover:text-signal"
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

/**
 * The document, wrapped in whichever chrome the chosen role would see.
 *
 * The spec asks for two preview modes and the reason is a real failure: an
 * organizer approves a workshop having only ever seen it with their own
 * controls on screen, and finds out in the room that the attendee view has no
 * Next on it because nobody pressed Allow.
 *
 * The chrome here is a picture, not working controls — the real ones live in
 * the presenter view and the session. Making them work would mean two
 * implementations of every surface, and the second one would drift.
 */
export function ExperiencePreview({
  contentUrl,
  workshop,
  role,
  onRole,
}: {
  contentUrl: string | null;
  workshop: Workshop;
  role: PreviewRole;
  onRole: (role: PreviewRole) => void;
}) {
  const attendeeSeesNext =
    Boolean(workshop.analysis_version_id) && workshop.stage_gate === "allowed";

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-5">
        <div className="flex">
          {(
            [
              ["organizer", "As organiser"],
              ["attendee", "As attendee"],
            ] as [PreviewRole, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => onRole(key)}
              aria-pressed={role === key}
              className={cx(
                "meta border px-4 py-2.5 uppercase tracking-[0.1em] transition-colors",
                role === key
                  ? "border-text-hi text-text-hi"
                  : "border-line-strong text-text-mute hover:text-text-hi",
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <p className="meta text-text-mute">
          Preview only — the controls below are a picture of what they see.
        </p>
      </div>

      <div className="border border-line bg-surface">
        {role === "organizer" ? (
          <div className="flex flex-wrap items-center justify-end gap-4 border-b border-line px-4 py-3">
            <span className="meta uppercase text-text-mute">Next →</span>
            {/* Always both, whatever the gate says. That is the point of the
                organizer view: they go first. */}
            <span className="meta border border-line px-3 py-1.5 uppercase text-text-mute">
              Allow
            </span>
          </div>
        ) : null}

        {contentUrl ? (
          <DocumentFrame
            src={contentUrl}
            title="Workshop Experience preview"
            className="w-full border-0"
            style={{ aspectRatio: "16 / 10" }}
          />
        ) : (
          <div className="flex aspect-[16/10] items-center justify-center border-b border-dashed border-line">
            <p className="meta text-text-mute">Loading the preview…</p>
          </div>
        )}

        {role === "attendee" ? (
          <div>
            {attendeeSeesNext ? (
              <p className="meta bg-signal py-3 text-center uppercase tracking-[0.14em] text-white">
                Next →
              </p>
            ) : null}
            <div className="flex border-t border-line bg-surface-2">
              {["Vote", "Ask", "Lab", "Score"].map((label) => (
                <span
                  key={label}
                  className="meta flex-1 py-4 text-center uppercase tracking-[0.14em] text-text-mute"
                >
                  {label}
                </span>
              ))}
              <span className="meta flex-1 bg-signal py-4 text-center uppercase tracking-[0.14em] text-white">
                + Add
              </span>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
