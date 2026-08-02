"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { AdmissionState, AdmissionSwitch, formatWindow } from "@/components/Admission";
import { AddWorkshop } from "@/components/AddWorkshop";
import { ApiError, api, type Workshop, type Workspace } from "@/lib/api";
import { AccentRule, EmptyState, ErrorNote, Kicker, StatusPill } from "@/components/ui";

export default function WorkspacePage({ params }: { params: Promise<{ workspaceId: string }> }) {
  const { workspaceId } = use(params);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [workshops, setWorkshops] = useState<Workshop[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<Workspace>(`/api/v1/workspaces/${workspaceId}`).then(setWorkspace).catch(() => {});
    api
      .get<Workshop[]>(`/api/v1/workspaces/${workspaceId}/workshops`)
      .then(setWorkshops)
      .catch((e: ApiError) => {
        setError(e.message);
        setWorkshops([]);
      });
  }, [workspaceId]);

  return (
    <main>
      <section className="shell pt-[78px] pb-[var(--spacing-section-sm)] md:pt-[116px]">
        <Link href="/" className="meta uppercase text-text-mute hover:text-signal">
          ← All workspaces
        </Link>
        <Kicker>
          <span className="mt-10 block">Workspace</span>
        </Kicker>
        <h1 className="display-1 mt-4 text-text-hi">{workspace?.name ?? "…"}</h1>
        <AccentRule className="mt-8" />
        <nav className="mt-10 flex flex-wrap gap-8 border-t border-line pt-8">
          <Link
            href={`/w/${workspaceId}/intelligence`}
            className="meta uppercase text-text-mute hover:text-signal"
          >
            Company intelligence →
          </Link>
          <Link
            href={`/w/${workspaceId}/settings`}
            className="meta uppercase text-text-mute hover:text-signal"
          >
            Team →
          </Link>
        </nav>
      </section>

      <section className="shell pb-[var(--spacing-section-sm)]">
        <AddWorkshop
          workspaceId={workspaceId}
          existing={workshops ?? []}
          onCreated={(created) => setWorkshops((current) => [created, ...(current ?? [])])}
        />
        {error ? <ErrorNote>{error}</ErrorNote> : null}
      </section>

      <section className="shell pb-[var(--spacing-section)]">
        {workshops === null ? (
          <p className="meta border-t border-line py-20 text-text-mute">Loading…</p>
        ) : workshops.length === 0 ? (
          <EmptyState
            title="No workshops in this workspace"
            body="A workshop holds the generated experience, the participants and everything they contribute."
          />
        ) : (
          <ul className="border-t border-line">
            {workshops.map((workshop) => (
              // The controls cannot live inside the link — a button nested in
              // an anchor is invalid, and clicking Disable would navigate.
              <li key={workshop.id} className="wipe border-b border-line py-7 pl-6">
                <div className="flex flex-wrap items-baseline justify-between gap-4">
                  <Link
                    href={`/w/${workspaceId}/workshops/${workshop.id}`}
                    className="display-3 text-text-hi transition-colors hover:text-signal-ink"
                  >
                    {workshop.title}
                  </Link>
                  <span className="flex items-center gap-6">
                    {workshop.origin === "connected" ? (
                      <span className="meta uppercase text-text-mute">
                        builds on {workshop.source_workshop_ids.length}
                      </span>
                    ) : null}
                    <StatusPill status={workshop.status} />
                    <span className="meta uppercase tracking-[0.18em] text-text-mute">
                      {workshop.join_code}
                    </span>
                  </span>
                </div>

                <div className="mt-5 flex flex-wrap items-center gap-6">
                  <AdmissionSwitch
                    workshop={workshop}
                    onChange={(updated) =>
                      setWorkshops(
                        (current) =>
                          current?.map((w) => (w.id === updated.id ? updated : w)) ?? null,
                      )
                    }
                  />
                  <AdmissionState workshop={workshop} />
                  <span className="meta uppercase text-text-mute">
                    {formatWindow(workshop)}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
