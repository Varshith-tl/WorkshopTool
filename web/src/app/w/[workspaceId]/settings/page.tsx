"use client";

/**
 * Workspace settings — who else can work in this engagement.
 *
 * The invite token is shown exactly once, at creation. Only its hash is stored,
 * so there is no "resend" that recovers it: revoke and invite again.
 */

import Link from "next/link";
import { use, useCallback, useEffect, useState } from "react";
import { AccentRule, Button, ErrorNote, Field, Kicker, cx, inputStyles } from "@/components/ui";
import { ApiError, type Invitation, api } from "@/lib/api";

export default function SettingsPage({ params }: { params: Promise<{ workspaceId: string }> }) {
  const { workspaceId } = use(params);
  const base = `/api/v1/workspaces/${workspaceId}`;

  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"facilitator" | "admin">("facilitator");
  const [link, setLink] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setInvitations(await api.get<Invitation[]>(`${base}/invitations`).catch(() => []));
  }, [base]);

  useEffect(() => {
    refresh().catch((e: ApiError) => setError(e.message));
  }, [refresh]);

  async function invite(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const created = await api.post<Invitation>(`${base}/invitations`, {
        email: email.trim(),
        role,
      });
      setLink(`${window.location.origin}/invite/${created.token}`);
      setEmail("");
      await refresh();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not create that invitation.");
    }
  }

  return (
    <main>
      <section className="shell pt-[78px] md:pt-[116px]">
        <Link
          href={`/w/${workspaceId}`}
          className="meta uppercase text-text-mute-light hover:text-signal"
        >
          ← Workspace
        </Link>
        <h1 className="display-1 mt-8 text-text-hi-light">Team</h1>
        <AccentRule className="mt-8" />
        <p className="measure-lede mt-8">
          Invite the people running this engagement. Facilitators run workshops; admins can also
          invite others.
        </p>
      </section>

      <section className="shell pt-[78px]">
        <form onSubmit={invite} className="max-w-xl">
          <Field label="Email address" tone="light">
            <input
              type="email"
              className={inputStyles}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="colleague@tilicho.in"
            />
          </Field>
          <fieldset className="mt-8">
            <legend className="kicker mb-3 text-text-mute-light">Role</legend>
            <div className="flex gap-2">
              {(["facilitator", "admin"] as const).map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => setRole(option)}
                  aria-pressed={role === option}
                  className={cx(
                    "meta border px-4 py-2.5 uppercase tracking-[0.1em] transition-colors",
                    role === option
                      ? "border-text-hi-light text-text-hi-light"
                      : "border-paper-line text-text-mute-light hover:border-text-mute-light",
                  )}
                >
                  {option}
                </button>
              ))}
            </div>
          </fieldset>
          <Button type="submit" className="mt-8" disabled={!email.trim()}>
            Create invite link →
          </Button>
          {error ? <ErrorNote>{error}</ErrorNote> : null}
        </form>

        {link ? (
          <div className="mt-10 max-w-xl border-l-2 border-signal bg-paper-2 p-6">
            <p className="kicker text-text-mute-light">Send this link</p>
            <p className="mt-3 break-all font-mono text-[13px] text-text-hi-light">{link}</p>
            <p className="meta mt-4 text-text-mute-light">
              Shown once. It is not recoverable — revoke and re-invite if it is lost.
            </p>
            <Button
              variant="ghost"
              className="mt-6"
              onClick={() => void navigator.clipboard?.writeText(link)}
            >
              Copy link
            </Button>
          </div>
        ) : null}
      </section>

      <section className="shell py-[116px]">
        <Kicker tone="light">Invitations</Kicker>
        <ul className="mt-8 border-t border-paper-line">
          {invitations.length === 0 ? (
            <li className="py-10">
              <p className="meta text-text-mute-light">No invitations yet.</p>
            </li>
          ) : (
            invitations.map((invitation) => {
              const state = invitation.revoked_at
                ? "revoked"
                : invitation.accepted_at
                  ? "accepted"
                  : "pending";
              return (
                <li key={invitation.id} className="border-b border-paper-line py-6">
                  <div className="flex flex-wrap items-baseline justify-between gap-4">
                    <p className="display-3 text-text-hi-light">{invitation.email}</p>
                    <div className="flex items-center gap-6">
                      <span className="meta uppercase text-text-mute-light">
                        {invitation.role} · {state}
                      </span>
                      {state === "pending" ? (
                        <button
                          onClick={async () => {
                            await api.post(`${base}/invitations/${invitation.id}/revoke`);
                            await refresh();
                          }}
                          className="meta uppercase text-text-mute-light hover:text-signal"
                        >
                          Revoke
                        </button>
                      ) : null}
                    </div>
                  </div>
                </li>
              );
            })
          )}
        </ul>
      </section>
    </main>
  );
}
