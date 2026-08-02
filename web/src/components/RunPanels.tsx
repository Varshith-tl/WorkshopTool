"use client";

/**
 * The facilitator's live-session panels.
 *
 * Lifted out of the run console page so they can be tested. Next.js forbids
 * arbitrary exports from a page file, so anything defined there is unreachable
 * from a test — and the poll reveal rule is the single most consequential piece
 * of behaviour in a live session to get wrong.
 *
 * These are presentational: the page owns loading, the event stream and `act`,
 * which reloads everything after a write. That is what makes them testable.
 */

import { useState } from "react";
import { Button, Field, Kicker, cx, inputStyles } from "@/components/ui";
import { type Poll, type Question, api } from "@/lib/api";

export function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <Kicker>{title}</Kicker>
      <div className="mt-6">{children}</div>
    </section>
  );
}


export function PollsTab({
  base,
  polls,
  act,
}: {
  base: string;
  polls: Poll[];
  act: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const [question, setQuestion] = useState("");
  const [options, setOptions] = useState("");

  const create = () =>
    act(async () => {
      const parsed = options
        .split("\n")
        .map((o) => o.trim())
        .filter(Boolean);
      await api.post(`${base}/polls`, { question: question.trim(), options: parsed });
      setQuestion("");
      setOptions("");
    });

  const parsedCount = options.split("\n").filter((o) => o.trim()).length;

  return (
    <div className="grid gap-12 lg:grid-cols-[1fr_360px]">
      <Panel title="Polls">
        {polls.length === 0 ? (
          <p className="measure-lede text-text-mute">No polls yet.</p>
        ) : (
          <ul>
            {polls.map((poll) => {
              const total = poll.options.reduce((sum, o) => sum + (o.votes ?? 0), 0);
              return (
                <li key={poll.id} className="border-b border-line py-6">
                  <div className="flex flex-wrap items-baseline justify-between gap-4">
                    <p className="display-3 text-text-hi">{poll.question}</p>
                    <div className="flex items-center gap-4">
                      <span className="meta uppercase text-text-mute">{poll.status}</span>
                      {poll.status === "draft" ? (
                        <button
                          onClick={() => act(() => api.post(`${base}/polls/${poll.id}/launch`))}
                          className="meta uppercase text-telemetry hover:text-signal"
                        >
                          Launch
                        </button>
                      ) : poll.status === "open" ? (
                        <button
                          onClick={() => act(() => api.post(`${base}/polls/${poll.id}/reveal`))}
                          className="meta uppercase text-telemetry hover:text-signal"
                        >
                          Reveal
                        </button>
                      ) : null}
                    </div>
                  </div>
                  <ul className="mt-4 space-y-2">
                    {poll.options.map((option) => {
                      const votes = option.votes ?? 0;
                      const share = total ? Math.round((votes / total) * 100) : 0;
                      return (
                        <li key={option.id}>
                          <div className="flex items-baseline justify-between gap-4">
                            <span className="text-[15px] text-text-lo">{option.label}</span>
                            <span className="meta text-text-mute">
                              {votes} · {share}%
                            </span>
                          </div>
                          <div className="mt-1 h-[2px] bg-line">
                            <div className="h-full bg-line-strong" style={{ width: `${share}%` }} />
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      <aside>
        <Kicker>New poll</Kicker>
        <div className="mt-6 space-y-8">
          <Field label="Question">
            <input
              className={inputStyles}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Where would AI help most?"
            />
          </Field>
          <Field label="Options" hint="One per line. At least two.">
            <textarea
              className={`${inputStyles} min-h-[120px] resize-none`}
              value={options}
              onChange={(e) => setOptions(e.target.value)}
              placeholder={"Finance\nOperations\nCustomer support"}
            />
          </Field>
          <Button variant="ghost" onClick={create} disabled={!question.trim() || parsedCount < 2}>
            Create poll →
          </Button>
        </div>
      </aside>
    </div>
  );
}

// --- questions --------------------------------------------------------------

export function QuestionsTab({
  base,
  questions,
  act,
}: {
  base: string;
  questions: Question[];
  act: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const setStatus = (id: string, status: string) =>
    act(() => api.post(`${base}/questions/${id}/status`, { status }));

  return (
    <Panel title="Questions from the room">
      {questions.length === 0 ? (
        <p className="measure-lede text-text-mute">Nothing asked yet.</p>
      ) : (
        <ul>
          {questions.map((question) => (
            <li key={question.id} className="border-b border-line py-5">
              <div className="flex flex-wrap items-baseline justify-between gap-4">
                <p
                  className={cx(
                    "measure text-[15px]",
                    question.status === "open" ? "text-text-hi" : "text-text-mute",
                  )}
                >
                  {question.text}
                </p>
                <div className="flex shrink-0 items-center gap-4">
                  {question.status === "open" ? (
                    <>
                      <button
                        onClick={() => setStatus(question.id, "answered")}
                        className="meta uppercase text-telemetry hover:text-signal"
                      >
                        Answered
                      </button>
                      <button
                        onClick={() => setStatus(question.id, "dismissed")}
                        className="meta uppercase text-text-mute hover:text-signal"
                      >
                        Dismiss
                      </button>
                    </>
                  ) : (
                    <span className="meta uppercase text-text-mute">{question.status}</span>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

