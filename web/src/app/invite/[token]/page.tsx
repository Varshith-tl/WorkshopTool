"use client";

/** Accepting an invitation. The token in the URL is the credential. */

import { use, useState } from "react";
import { useRouter } from "next/navigation";
import { AccentRule, Button, ErrorNote, Field, inputStylesDark } from "@/components/ui";
import { ApiError, api } from "@/lib/api";

export default function AcceptInvitePage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const router = useRouter();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function accept(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<{ workspace_id: string }>("/api/v1/invitations/accept", {
        token,
        name: name.trim(),
      });
      router.push(`/w/${result.workspace_id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "That invitation could not be accepted.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-dvh bg-ink text-text-lo-dark">
      <div className="shell flex min-h-dvh max-w-[560px] flex-col justify-center py-[78px]">
        <p className="kicker text-text-mute-dark">Tilicho Labs</p>
        <h1 className="display-1 mt-6 text-text-hi-dark">You have been invited</h1>
        <AccentRule className="mt-8" />
        <p className="measure-lede mt-8">
          Accept to join this customer workspace. Your email came from the invitation, so there is
          nothing to type but your name.
        </p>

        <form onSubmit={accept} className="mt-12">
          <Field label="Your name" tone="dark">
            <input
              className={inputStylesDark}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Dana Okafor"
              autoComplete="name"
              autoFocus
            />
          </Field>
          <Button type="submit" className="mt-8" disabled={busy || !name.trim()}>
            {busy ? "Joining…" : "Accept invitation →"}
          </Button>
          {error ? <ErrorNote>{error}</ErrorNote> : null}
        </form>
      </div>
    </main>
  );
}
