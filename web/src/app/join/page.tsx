"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { ApiError, api, type Participant } from "@/lib/api";
import { AccentRule, Button, ErrorNote, Field, inputStylesDark } from "@/components/ui";

function JoinForm() {
  const router = useRouter();
  const prefilled = useSearchParams().get("code") ?? "";
  const [code, setCode] = useState(prefilled.toUpperCase().slice(0, 6));
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function join(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post<Participant>("/api/v1/join", {
        join_code: code.toUpperCase(),
        name: name.trim(),
        email: email.trim(),
      });
      router.push("/session");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not join the workshop.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-dvh bg-ink text-text-lo-dark">
      <div className="shell flex min-h-dvh max-w-[560px] flex-col justify-center py-[78px]">
        <p className="kicker text-text-mute-dark">Enterprise AI Workshop</p>
        <h1 className="display-1 mt-6 text-text-hi-dark">Join the room</h1>
        <AccentRule className="mt-8" />

        <form onSubmit={join} className="mt-14 space-y-10">
          <Field label="Workshop code" hint="Six characters, shown on the screen." tone="dark">
            <input
              className={`${inputStylesDark} font-mono text-[24px] uppercase tracking-[0.3em]`}
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase().slice(0, 6))}
              placeholder="AB3K9Z"
              autoComplete="off"
              autoCapitalize="characters"
              aria-label="Workshop code"
            />
          </Field>

          <Field label="Your name" tone="dark">
            <input
              className={inputStylesDark}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Dana Okafor"
              autoComplete="name"
            />
          </Field>

          <Field
            label="Work email"
            hint="So you can pick up where you left off from another device."
            tone="dark"
          >
            <input
              type="email"
              className={inputStylesDark}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="dana@company.com"
              autoComplete="email"
            />
          </Field>

          <Button type="submit" disabled={busy || code.length < 6 || !name.trim() || !email.trim()}>
            {busy ? "Joining…" : "Join workshop →"}
          </Button>
          {error ? <ErrorNote>{error}</ErrorNote> : null}
        </form>
      </div>
    </main>
  );
}

/** useSearchParams needs a Suspense boundary in the App Router. */
export default function JoinPage() {
  return (
    <Suspense fallback={<main className="min-h-dvh bg-ink" />}>
      <JoinForm />
    </Suspense>
  );
}
