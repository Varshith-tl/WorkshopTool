/**
 * The facilitator's polls and questions panels.
 *
 * The attendee side of the same two surfaces is in SessionPanels.test.tsx. The
 * pair matters: the whole design of a poll is that the two sides see different
 * things at the same moment. The facilitator has the counts from the first
 * vote; the room does not get them until Reveal.
 *
 * These panels are presentational — the page owns loading and `act` — so the
 * assertions are about what is on screen and which call a click makes.
 */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PollsTab, QuestionsTab } from "./RunPanels";
import type { Poll, Question } from "@/lib/api";

const BASE = "/api/v1/workspaces/ws1/workshops/wk1";

/** Stands in for the page's act(): run the write, then reload. */
function makeAct() {
  const calls: unknown[] = [];
  const act = async (fn: () => Promise<unknown>) => {
    calls.push(await fn());
  };
  return { act, calls };
}

function poll(overrides: Partial<Poll> = {}): Poll {
  return {
    id: "p1",
    question: "Where would AI help most?",
    status: "draft",
    created_at: "2026-08-01T00:00:00Z",
    options: [
      { id: "o1", label: "Finance", votes: 0 },
      { id: "o2", label: "Operations", votes: 0 },
    ],
    ...overrides,
  } as Poll;
}

function question(overrides: Partial<Question> = {}): Question {
  return {
    id: "q1",
    text: "How does this handle our SAP data?",
    status: "open",
    created_at: "2026-08-01T00:00:00Z",
    ...overrides,
  } as Question;
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ success: true, data: {}, error: null }),
    } as Response),
  );
});

afterEach(() => vi.unstubAllGlobals());

// --- polls ------------------------------------------------------------------

describe("the facilitator's poll list", () => {
  it("says so when there are none", () => {
    render(<PollsTab base={BASE} polls={[]} act={makeAct().act} />);

    expect(screen.getByText(/no polls yet/i)).toBeInTheDocument();
  });

  it("offers Launch on a draft, and nothing else", () => {
    render(<PollsTab base={BASE} polls={[poll()]} act={makeAct().act} />);

    expect(screen.getByRole("button", { name: /launch/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /reveal/i })).not.toBeInTheDocument();
  });

  it("offers Reveal once it is open", () => {
    render(<PollsTab base={BASE} polls={[poll({ status: "open" })]} act={makeAct().act} />);

    expect(screen.getByRole("button", { name: /reveal/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /launch/i })).not.toBeInTheDocument();
  });

  it("offers neither once it is revealed — a poll is not reopened", () => {
    render(<PollsTab base={BASE} polls={[poll({ status: "revealed" })]} act={makeAct().act} />);

    expect(screen.queryByRole("button", { name: /launch|reveal/i })).not.toBeInTheDocument();
  });

  it("shows the facilitator the counts while the poll is still open", async () => {
    // The point of the asymmetry: they can read the room mid-vote.
    render(
      <PollsTab
        base={BASE}
        polls={[
          poll({
            status: "open",
            options: [
              { id: "o1", label: "Finance", votes: 3 },
              { id: "o2", label: "Operations", votes: 1 },
            ],
          }),
        ]}
        act={makeAct().act}
      />,
    );

    expect(screen.getByText("3 · 75%")).toBeInTheDocument();
    expect(screen.getByText("1 · 25%")).toBeInTheDocument();
  });

  it("does not divide by zero before anyone has voted", () => {
    render(<PollsTab base={BASE} polls={[poll({ status: "open" })]} act={makeAct().act} />);

    expect(screen.getAllByText("0 · 0%")).toHaveLength(2);
  });

  it("launches the poll the button belongs to", async () => {
    const { act } = makeAct();
    render(
      <PollsTab
        base={BASE}
        polls={[poll({ id: "pA" }), poll({ id: "pB", question: "Second?" })]}
        act={act}
      />,
    );

    const second = screen.getByText("Second?").closest("li")!;
    await userEvent.click(within(second).getByRole("button", { name: /launch/i }));

    expect(String(vi.mocked(fetch).mock.calls[0][0])).toContain("/polls/pB/launch");
  });

  it("reveals the poll the button belongs to", async () => {
    const { act } = makeAct();
    render(<PollsTab base={BASE} polls={[poll({ id: "pX", status: "open" })]} act={act} />);

    await userEvent.click(screen.getByRole("button", { name: /reveal/i }));

    expect(String(vi.mocked(fetch).mock.calls[0][0])).toContain("/polls/pX/reveal");
  });
});

describe("writing a poll", () => {
  it("will not create one without a question", async () => {
    render(<PollsTab base={BASE} polls={[]} act={makeAct().act} />);

    await userEvent.type(screen.getByLabelText(/options/i), "Finance\nOperations");

    expect(screen.getByRole("button", { name: /create poll/i })).toBeDisabled();
  });

  it("will not create one with a single option", async () => {
    render(<PollsTab base={BASE} polls={[]} act={makeAct().act} />);

    await userEvent.type(screen.getByLabelText(/question/i), "Where?");
    await userEvent.type(screen.getByLabelText(/options/i), "Only one");

    expect(screen.getByRole("button", { name: /create poll/i })).toBeDisabled();
  });

  it("sends one option per line, trimmed, with the blanks dropped", async () => {
    render(<PollsTab base={BASE} polls={[]} act={makeAct().act} />);
    await userEvent.type(screen.getByLabelText(/question/i), "  Where would AI help most?  ");
    await userEvent.type(screen.getByLabelText(/options/i), "  Finance  \n\n Operations \n");

    await userEvent.click(screen.getByRole("button", { name: /create poll/i }));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    const body = JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body));
    expect(body).toEqual({
      question: "Where would AI help most?",
      options: ["Finance", "Operations"],
    });
  });

  it("clears the form after creating, so the next poll starts empty", async () => {
    render(<PollsTab base={BASE} polls={[]} act={makeAct().act} />);
    await userEvent.type(screen.getByLabelText(/question/i), "Where?");
    await userEvent.type(screen.getByLabelText(/options/i), "A\nB");

    await userEvent.click(screen.getByRole("button", { name: /create poll/i }));

    await waitFor(() => expect(screen.getByLabelText(/question/i)).toHaveValue(""));
    expect(screen.getByLabelText(/options/i)).toHaveValue("");
  });
});

// --- questions --------------------------------------------------------------

describe("the questions panel", () => {
  it("says so when nothing has been asked", () => {
    render(<QuestionsTab base={BASE} questions={[]} act={makeAct().act} />);

    expect(screen.getByText(/nothing asked yet/i)).toBeInTheDocument();
  });

  it("shows an open question with both ways to deal with it", () => {
    render(<QuestionsTab base={BASE} questions={[question()]} act={makeAct().act} />);

    expect(screen.getByText(/how does this handle our SAP data/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /answered/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /dismiss/i })).toBeInTheDocument();
  });

  it("marks it answered", async () => {
    render(<QuestionsTab base={BASE} questions={[question({ id: "qZ" })]} act={makeAct().act} />);

    await userEvent.click(screen.getByRole("button", { name: /answered/i }));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(String(url)).toContain("/questions/qZ/status");
    expect(JSON.parse(String(init?.body))).toEqual({ status: "answered" });
  });

  it("dismisses it", async () => {
    render(<QuestionsTab base={BASE} questions={[question({ id: "qY" })]} act={makeAct().act} />);

    await userEvent.click(screen.getByRole("button", { name: /dismiss/i }));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body))).toEqual({
      status: "dismissed",
    });
  });

  it("stops offering actions on a question already dealt with", () => {
    render(
      <QuestionsTab
        base={BASE}
        questions={[question({ status: "answered" })]}
        act={makeAct().act}
      />,
    );

    expect(screen.queryByRole("button", { name: /answered|dismiss/i })).not.toBeInTheDocument();
    expect(screen.getByText("answered")).toBeInTheDocument();
  });

  it("keeps handled questions visible but stepped back", () => {
    render(
      <QuestionsTab
        base={BASE}
        questions={[question({ id: "q1", text: "Still open" }),
                    question({ id: "q2", text: "Already answered", status: "answered" })]}
        act={makeAct().act}
      />,
    );

    // Both readable — a facilitator glancing down needs the whole thread.
    expect(screen.getByText("Still open")).toBeInTheDocument();
    expect(screen.getByText("Already answered")).toBeInTheDocument();
  });
});
