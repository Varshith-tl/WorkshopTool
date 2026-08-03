"use client";

/**
 * Stage mode — full-screen delivery.
 *
 * The keyboard controller lives here, in the parent chrome, and messages section
 * changes into the frame. The generated document never handles navigation itself,
 * so presenting behaves identically no matter what the model produced.
 */

import { use, useCallback, useEffect, useState } from "react";
import { DocumentFrame, type HostMessage } from "@/components/DocumentFrame";
import { FullscreenButton } from "@/components/Fullscreen";
import { ApiError, api, type ContentUrl, type Workshop, type WorkshopVersion } from "@/lib/api";
import { cx } from "@/components/ui";

export default function StagePage({
  params,
}: {
  params: Promise<{ workspaceId: string; workshopId: string }>;
}) {
  const { workspaceId, workshopId } = use(params);
  const base = `/api/v1/workspaces/${workspaceId}/workshops/${workshopId}`;

  const [workshop, setWorkshop] = useState<Workshop | null>(null);
  const [contentUrl, setContentUrl] = useState<string | null>(null);
  const [sections, setSections] = useState(1);
  const [index, setIndex] = useState(0);
  const [chromeVisible, setChromeVisible] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<Workshop>(base).then(setWorkshop).catch(() => {});
    api
      .get<WorkshopVersion>(`${base}/versions/live`)
      .then((v) => api.get<ContentUrl>(`${base}/versions/${v.id}/content-url`))
      .then((d) => setContentUrl(d.url))
      .catch((e: ApiError) =>
        setError(
          e.status === 404 ? "Enable a version in Edit mode before presenting." : e.message,
        ),
      );
  }, [base]);

  const onMessage = useCallback((message: HostMessage) => {
    if (message.type === "READY") setSections(Math.max(1, message.payload.sections));
  }, []);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "ArrowRight" || event.key === " " || event.key === "PageDown") {
        event.preventDefault();
        setIndex((i) => Math.min(i + 1, sections - 1));
      } else if (event.key === "ArrowLeft" || event.key === "PageUp") {
        event.preventDefault();
        setIndex((i) => Math.max(i - 1, 0));
      } else if (event.key === "Escape") {
        if (document.fullscreenElement) void document.exitFullscreen();
      } else if (event.key.toLowerCase() === "f") {
        void document.documentElement.requestFullscreen().catch(() => {});
      } else if (event.key.toLowerCase() === "c") {
        setChromeVisible((v) => !v);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sections]);

  return (
    <main className="relative min-h-dvh bg-surface">
      {contentUrl ? (
        <DocumentFrame
          src={contentUrl}
          title="Workshop Experience — stage"
          goToSection={index}
          onMessage={onMessage}
          className="h-dvh w-full border-0"
        />
      ) : (
        <div className="flex min-h-dvh items-center justify-center px-7">
          <div className="max-w-lg">
            <p className="kicker text-text-mute">Stage</p>
            <p className="display-2 mt-4 text-text-hi">
              {error ?? "Loading the workshop…"}
            </p>
            <div className="mt-8 h-[3px] w-16 bg-signal" />
          </div>
        </div>
      )}

      {/* Presenter chrome. Press C to hide it, F for full screen. */}
      <div
        className={cx(
          "pointer-events-none fixed inset-x-0 bottom-0 flex items-end justify-between gap-6 p-7 transition-opacity duration-300",
          chromeVisible ? "opacity-100" : "opacity-0",
        )}
      >
        <p className="meta uppercase text-text-mute">
          {workshop?.title}
          <span className="ml-4 text-text-lo">
            {String(index + 1).padStart(2, "0")} / {String(sections).padStart(2, "0")}
          </span>
        </p>
        {/* The keys still work; the button is for the laptop someone else is
            driving, and for anyone who never learns them. */}
        <div className="pointer-events-auto flex items-center gap-6">
          <FullscreenButton className="border border-line px-4 py-2.5 text-text-mute hover:text-text-hi" />
          <p className="meta uppercase text-text-mute">← → move · C hide</p>
        </div>
      </div>

      {/* Section progress. The one red element on this view. */}
      <div className="pointer-events-none fixed inset-x-0 bottom-0 h-[2px] bg-line">
        <div
          className="h-full bg-signal transition-[width] duration-300"
          style={{ width: `${((index + 1) / sections) * 100}%` }}
        />
      </div>
    </main>
  );
}
