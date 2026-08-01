"use client";

/**
 * Edit mode.
 *
 * The signature of this product: one source of content, three frames. Switching
 * mode does not navigate anywhere and does not re-fetch. The document stays
 * mounted and the frame around it morphs, because that is literally what the
 * architecture does.
 */

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import { DocumentFrame, type HostMessage } from "@/components/DocumentFrame";
import { EditChat } from "@/components/EditChat";
import {
  Button,
  ErrorNote,
  Kicker,
  StatusPill,
  cx,
} from "@/components/ui";
import {
  ApiError,
  api,
  type ContentUrl,
  type PainPoint,
  type Workshop,
  type WorkshopVersion,
} from "@/lib/api";
import { starterDocument } from "@/lib/starter-document";

type Mode = "edit" | "stage" | "participant";

const FRAMES: Record<Mode, { label: string; width: string; ratio: string; note: string }> = {
  edit: { label: "Edit", width: "100%", ratio: "16 / 10", note: "1440 — authoring" },
  stage: { label: "Stage", width: "100%", ratio: "16 / 9", note: "1920 — projected" },
  participant: { label: "Participant", width: "390px", ratio: "390 / 760", note: "390 — phone" },
};

export default function EditModePage({
  params,
}: {
  params: Promise<{ workspaceId: string; workshopId: string }>;
}) {
  const { workspaceId, workshopId } = use(params);
  const base = `/api/v1/workspaces/${workspaceId}/workshops/${workshopId}`;

  const [workshop, setWorkshop] = useState<Workshop | null>(null);
  const [versions, setVersions] = useState<WorkshopVersion[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [contentUrl, setContentUrl] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>("edit");
  const [painPoints, setPainPoints] = useState<PainPoint[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    const [w, v, p] = await Promise.all([
      api.get<Workshop>(base),
      api.get<WorkshopVersion[]>(`${base}/versions`),
      api.get<PainPoint[]>(`${base}/pain-points`).catch(() => [] as PainPoint[]),
    ]);
    setWorkshop(w);
    setVersions(v);
    setPainPoints(p);
    setSelectedId((current) => current ?? v.at(-1)?.id ?? null);
  }, [base]);

  useEffect(() => {
    refresh().catch((e: ApiError) => setError(e.message));
  }, [refresh]);

  useEffect(() => {
    if (!selectedId) return;
    // The document comes from the content host, not from us: a different origin
    // with no session auth, reached with a capability token.
    api
      .get<ContentUrl>(`${base}/versions/${selectedId}/content-url`)
      .then((d) => setContentUrl(d.url))
      .catch((e: ApiError) => setError(e.message));
  }, [base, selectedId]);

  async function act(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await refresh();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "That did not work.");
    } finally {
      setBusy(false);
    }
  }

  const createVersion = () =>
    act(async () => {
      const created = await api.post<WorkshopVersion>(`${base}/versions`, {
        html: starterDocument(workshop?.title ?? "Workshop"),
        kind: "primary",
      });
      setSelectedId(created.id);
    });

  const onFrameMessage = useCallback((message: HostMessage) => {
    // The document cannot call the API. Anything it wants, it asks the host for.
    if (message.type === "SUBMIT_PAIN_POINT") {
      // Facilitators do not submit pain points from Edit mode — ignored by design.
      return;
    }
  }, []);

  const liveVersion = versions.filter((v) => v.enabled_at).at(-1) ?? null;
  const frame = FRAMES[mode];

  return (
    <main className="min-h-dvh bg-ink text-text-lo-dark">
      <header className="border-b border-white/10">
        <div className="shell flex flex-wrap items-center justify-between gap-6 py-6">
          <div>
            <Link
              href={`/w/${workspaceId}`}
              className="meta uppercase text-text-mute-dark hover:text-signal"
            >
              ← Workspace
            </Link>
            <h1 className="display-3 mt-3 text-text-hi-dark">{workshop?.title ?? "…"}</h1>
          </div>
          <div className="flex flex-wrap items-center gap-6">
            <span className="meta uppercase tracking-[0.18em] text-text-mute-dark">
              Join code <span className="ml-2 text-text-hi-dark">{workshop?.join_code}</span>
            </span>
            <StatusPill status={workshop?.status ?? "draft"} />
            {workshop?.status !== "live" ? (
              <Button
                variant="ghost"
                tone="dark"
                disabled={busy}
                onClick={() => act(() => api.post(`${base}/live`))}
              >
                Take live →
              </Button>
            ) : (
              <>
              <Link
                href={`/w/${workspaceId}/workshops/${workshopId}/run`}
                className="meta border border-white/20 px-5 py-3 uppercase tracking-[0.14em] text-text-hi-dark hover:border-signal"
              >
                Run console →
              </Link>
              <Link
                href={`/w/${workspaceId}/workshops/${workshopId}/stage`}
                className="meta border border-signal bg-signal px-5 py-3 uppercase tracking-[0.14em] text-white hover:bg-signal-deep"
              >
                Open stage ↗
              </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <div className="shell grid gap-12 py-12 lg:grid-cols-[1fr_340px]">
        {/* ---- the reframe ---- */}
        <div>
          <div className="mb-6 flex items-center gap-8 border-b border-white/10 pb-4">
            {(Object.keys(FRAMES) as Mode[]).map((key) => (
              <button
                key={key}
                onClick={() => setMode(key)}
                aria-pressed={mode === key}
                className={cx(
                  "kicker relative pb-4 transition-colors",
                  mode === key ? "text-text-hi-dark" : "text-text-mute-dark hover:text-text-lo-dark",
                )}
              >
                {FRAMES[key].label}
                {/* Not red: the one red moment on this view is the primary action. */}
                {mode === key ? (
                  <span className="absolute inset-x-0 -bottom-[1px] h-[2px] bg-text-hi-dark" />
                ) : null}
              </button>
            ))}
            <span className="meta ml-auto text-text-mute-dark">{frame.note}</span>
          </div>

          <div className="flex justify-center">
            <div
              className="w-full transition-all duration-500 ease-[cubic-bezier(0.2,0,0,1)]"
              style={{ maxWidth: frame.width }}
            >
              {contentUrl ? (
                <DocumentFrame
                  src={contentUrl}
                  title="Workshop Experience preview"
                  onMessage={onFrameMessage}
                  className={cx(
                    "w-full border border-white/10 bg-ink transition-all duration-500 ease-[cubic-bezier(0.2,0,0,1)]",
                    mode === "participant" && "rounded-[2px]",
                  )}
                  // The aspect ratio drives the morph. The iframe never remounts,
                  // so the document keeps its scroll position across modes —
                  // you watch the same content get reframed.
                  style={{ aspectRatio: frame.ratio }}
                />
              ) : (
                <div className="border border-dashed border-white/15 px-8 py-24">
                  <p className="display-3 text-text-hi-dark">No version yet</p>
                  <p className="measure-lede mt-3 text-text-lo-dark">
                    The generator agent is not wired up yet. Create a placeholder version to see
                    how the three modes frame it.
                  </p>
                  <Button className="mt-8" onClick={createVersion} disabled={busy}>
                    Create placeholder version →
                  </Button>
                </div>
              )}
            </div>
          </div>
          {error ? <ErrorNote>{error}</ErrorNote> : null}
        </div>

        {/* ---- versions + contributions ---- */}
        <aside className="space-y-12">
          <div className="h-[420px]">
            <EditChat
              base={base}
              versionId={selectedId}
              onNewVersion={(id) => {
                setSelectedId(id);
                void refresh();
              }}
            />
          </div>

          <section>
            <Kicker>Versions</Kicker>
            <p className="meta mt-4 text-text-mute-dark">
              Versions are immutable. Editing creates a new one; enabling makes it live.
            </p>
            <ul className="mt-6 border-t border-white/10">
              {versions.map((version) => (
                <li key={version.id} className="wipe border-b border-white/10">
                  <div className="flex items-center justify-between gap-4 py-4 pl-4">
                    <button
                      onClick={() => setSelectedId(version.id)}
                      className={cx(
                        "meta uppercase",
                        selectedId === version.id ? "text-text-hi-dark" : "text-text-mute-dark",
                      )}
                    >
                      v{version.ordinal} · {version.kind}
                    </button>
                    {version.id === liveVersion?.id ? (
                      <span className="meta uppercase text-telemetry">Live</span>
                    ) : (
                      <button
                        disabled={busy}
                        onClick={() => act(() => api.post(`${base}/versions/${version.id}/enable`))}
                        className="meta uppercase text-text-mute-dark hover:text-signal"
                      >
                        {version.enabled_at ? "Roll back" : "Enable"}
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
            {versions.length > 0 ? (
              <Button variant="ghost" tone="dark" className="mt-6" onClick={createVersion} disabled={busy}>
                New version →
              </Button>
            ) : null}
          </section>

          <section>
            <Kicker>From the room</Kicker>
            <p className="meta mt-4 text-text-mute-dark">
              {painPoints.length} contribution{painPoints.length === 1 ? "" : "s"}
            </p>
            <ul className="mt-6 border-t border-white/10">
              {painPoints.slice(0, 12).map((point) => (
                <li key={point.id} className="border-b border-white/10 py-4">
                  <p className="text-[15px] text-text-lo-dark">{point.text}</p>
                  <p className="meta mt-2 uppercase text-text-mute-dark">
                    {point.category.replace(/_/g, " ")}
                  </p>
                </li>
              ))}
              {painPoints.length === 0 ? (
                <li className="py-6">
                  <p className="meta text-text-mute-dark">
                    Nothing yet. Contributions appear here as participants add them.
                  </p>
                </li>
              ) : null}
            </ul>
          </section>
        </aside>
      </div>
    </main>
  );
}
