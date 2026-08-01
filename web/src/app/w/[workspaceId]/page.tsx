"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { ApiError, api, type Workshop, type Workspace } from "@/lib/api";
import {
  AccentRule,
  Button,
  EmptyState,
  ErrorNote,
  Field,
  Kicker,
  StatusPill,
  inputStyles,
} from "@/components/ui";

export default function WorkspacePage({ params }: { params: Promise<{ workspaceId: string }> }) {
  const { workspaceId } = use(params);
  const [workspace, setWorkspace] = useState<Workspace | null>(null);
  const [workshops, setWorkshops] = useState<Workshop[] | null>(null);
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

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

  async function createWorkshop(event: React.FormEvent) {
    event.preventDefault();
    if (!title.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const created = await api.post<Workshop>(`/api/v1/workspaces/${workspaceId}/workshops`, {
        title: title.trim(),
      });
      setWorkshops((current) => [created, ...(current ?? [])]);
      setTitle("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not create the workshop.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main>
      <section className="shell pt-[78px] pb-[var(--spacing-section-sm)] md:pt-[116px]">
        <Link href="/" className="meta uppercase text-text-mute-light hover:text-signal">
          ← All workspaces
        </Link>
        <Kicker tone="light">
          <span className="mt-10 block">Workspace</span>
        </Kicker>
        <h1 className="display-1 mt-4 text-text-hi-light">{workspace?.name ?? "…"}</h1>
        <AccentRule className="mt-8" />
        <nav className="mt-10 flex flex-wrap gap-8 border-t border-paper-line pt-8">
          <Link
            href={`/w/${workspaceId}/intelligence`}
            className="meta uppercase text-text-mute-light hover:text-signal"
          >
            Company intelligence →
          </Link>
          <Link
            href={`/w/${workspaceId}/settings`}
            className="meta uppercase text-text-mute-light hover:text-signal"
          >
            Team →
          </Link>
        </nav>
      </section>

      <section className="shell pb-[var(--spacing-section-sm)]">
        <form onSubmit={createWorkshop} className="max-w-xl border-t border-paper-line pt-10">
          <Field label="New workshop" hint="You can rename it later.">
            <input
              className={inputStyles}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Enterprise AI Discovery — October"
              aria-label="Workshop title"
            />
          </Field>
          <Button type="submit" className="mt-8" disabled={saving || !title.trim()}>
            {saving ? "Creating…" : "Create workshop →"}
          </Button>
          {error ? <ErrorNote>{error}</ErrorNote> : null}
        </form>
      </section>

      <section className="shell pb-[var(--spacing-section)]">
        {workshops === null ? (
          <p className="meta border-t border-paper-line py-20 text-text-mute-light">Loading…</p>
        ) : workshops.length === 0 ? (
          <EmptyState
            title="No workshops in this workspace"
            body="A workshop holds the generated experience, the participants and everything they contribute."
          />
        ) : (
          <ul className="border-t border-paper-line">
            {workshops.map((workshop) => (
              <li key={workshop.id} className="wipe border-b border-paper-line">
                <Link
                  href={`/w/${workspaceId}/workshops/${workshop.id}`}
                  className="flex flex-wrap items-baseline justify-between gap-4 py-7 pl-6 transition-colors hover:bg-paper-2"
                >
                  <span className="display-3 text-text-hi-light">{workshop.title}</span>
                  <span className="flex items-center gap-6">
                    <StatusPill status={workshop.status} />
                    <span className="meta uppercase tracking-[0.18em] text-text-mute-light">
                      {workshop.join_code}
                    </span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
