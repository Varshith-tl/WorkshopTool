"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, api, type Workspace } from "@/lib/api";
import { AccentRule, Button, EmptyState, ErrorNote, Field, Kicker, inputStyles } from "@/components/ui";

export default function WorkspacesPage() {
  const [workspaces, setWorkspaces] = useState<Workspace[] | null>(null);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api
      .get<Workspace[]>("/api/v1/workspaces")
      .then(setWorkspaces)
      .catch((e: ApiError) => {
        setError(e.message);
        setWorkspaces([]);
      });
  }, []);

  async function createWorkspace(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const created = await api.post<Workspace>("/api/v1/workspaces", { name: name.trim() });
      setWorkspaces((current) => [...(current ?? []), created]);
      setName("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not create the workspace.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main>
      <section className="shell pt-[78px] pb-[var(--spacing-section-sm)] md:pt-[116px]">
        <Kicker>Tilicho Labs</Kicker>
        <h1 className="display-1 mt-6 text-text-hi">Customer workspaces</h1>
        <AccentRule className="mt-8" />
        <p className="measure-lede mt-8">
          Every engagement gets one workspace. Research, the workshop experience, participant
          contributions and the executive proposal all live in it.
        </p>
      </section>

      <section className="shell pb-[var(--spacing-section-sm)]">
        <form onSubmit={createWorkspace} className="max-w-xl border-t border-line pt-10">
          <Field label="New workspace" hint="Use the customer's company name.">
            <input
              className={inputStyles}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Acme Manufacturing"
              aria-label="Workspace name"
            />
          </Field>
          <Button type="submit" className="mt-8" disabled={saving || !name.trim()}>
            {saving ? "Creating…" : "Create workspace →"}
          </Button>
          {error ? <ErrorNote>{error}</ErrorNote> : null}
        </form>
      </section>

      <section className="shell pb-[var(--spacing-section)]">
        {workspaces === null ? (
          <p className="meta border-t border-line py-20 text-text-mute">Loading…</p>
        ) : workspaces.length === 0 ? (
          <EmptyState
            title="No workspaces yet"
            body="Create the first one above. You will be added to it as an admin."
          />
        ) : (
          <ul className="border-t border-line">
            {workspaces.map((workspace) => (
              <li key={workspace.id} className="wipe border-b border-line">
                <Link
                  href={`/w/${workspace.id}`}
                  className="flex items-baseline justify-between gap-6 py-7 pl-6 transition-colors hover:bg-surface-2"
                >
                  <span className="display-3 text-text-hi">{workspace.name}</span>
                  <span className="meta shrink-0 uppercase text-text-mute">
                    {workspace.slug} →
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
