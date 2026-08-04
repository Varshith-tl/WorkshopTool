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
import { LabTab, OpportunitiesTab, PollsTab, QuestionsTab } from "./RunPanels";
import type { Exercise, Opportunity, Poll, Question } from "@/lib/api";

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

// --- the AI lab -------------------------------------------------------------

function exercise(overrides: Partial<Exercise> = {}): Exercise {
  return {
    id: "e1",
    title: "Summarise a meeting",
    instructions: "Paste a transcript into Gemini.",
    surface: "gemini",
    deep_link: "https://gemini.google.com/app",
    suggested_prompt: null,
    is_active: false,
    created_at: "2026-08-01T00:00:00Z",
    ...overrides,
  } as Exercise;
}

describe("the facilitator's lab", () => {
  it("says so when there are no exercises", () => {
    render(<LabTab base={BASE} exercises={[]} progress={[]} act={makeAct().act} />);

    expect(screen.getByText(/no exercises yet/i)).toBeInTheDocument();
  });

  it("states on screen that prompts are never proxied", () => {
    // The promise the lab is built on — it belongs where the facilitator
    // reads it, not only in the PRD.
    render(<LabTab base={BASE} exercises={[]} progress={[]} act={makeAct().act} />);

    expect(screen.getByText(/never sends their prompts anywhere/i)).toBeInTheDocument();
  });

  it("starts an exercise that is not yet running", async () => {
    render(
      <LabTab base={BASE} exercises={[exercise({ id: "eA" })]} progress={[]} act={makeAct().act} />,
    );

    await userEvent.click(screen.getByRole("button", { name: /start/i }));

    expect(String(vi.mocked(fetch).mock.calls[0][0])).toContain("/exercises/eA/activate");
  });

  it("stops one that is", async () => {
    render(
      <LabTab
        base={BASE}
        exercises={[exercise({ id: "eB", is_active: true })]}
        progress={[]}
        act={makeAct().act}
      />,
    );

    await userEvent.click(screen.getByRole("button", { name: /stop/i }));

    expect(String(vi.mocked(fetch).mock.calls[0][0])).toContain("/exercises/eB/deactivate");
  });

  it("shows how much of the room has finished", () => {
    render(
      <LabTab
        base={BASE}
        exercises={[exercise()]}
        progress={[
          { exercise_id: "e1", title: "Summarise a meeting", is_active: true, completed: 4, participants: 9 },
        ]}
        act={makeAct().act}
      />,
    );

    expect(screen.getByText(/4\/9 done/i)).toBeInTheDocument();
  });

  it("shows no progress figure before anyone has joined", () => {
    render(<LabTab base={BASE} exercises={[exercise()]} progress={[]} act={makeAct().act} />);

    expect(screen.queryByText(/done/i)).not.toBeInTheDocument();
  });

  it("will not create an exercise without a title and instructions", async () => {
    render(<LabTab base={BASE} exercises={[]} progress={[]} act={makeAct().act} />);

    await userEvent.type(screen.getByLabelText(/^title/i), "Summarise");

    expect(screen.getByRole("button", { name: /add exercise/i })).toBeDisabled();
  });

  it("sends the deep link for the surface the facilitator picked", async () => {
    render(<LabTab base={BASE} exercises={[]} progress={[]} act={makeAct().act} />);
    await userEvent.type(screen.getByLabelText(/^title/i), "Summarise");
    await userEvent.type(screen.getByLabelText(/instructions/i), "Paste a transcript.");
    await userEvent.click(screen.getByRole("button", { name: /notebooklm/i }));

    await userEvent.click(screen.getByRole("button", { name: /add exercise/i }));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    const body = JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body));
    expect(body.surface).toBe("notebooklm");
    expect(body.deep_link).toBe("https://notebooklm.google.com/");
  });

  it("sends no suggested prompt rather than an empty one", async () => {
    render(<LabTab base={BASE} exercises={[]} progress={[]} act={makeAct().act} />);
    await userEvent.type(screen.getByLabelText(/^title/i), "Summarise");
    await userEvent.type(screen.getByLabelText(/instructions/i), "Paste a transcript.");

    await userEvent.click(screen.getByRole("button", { name: /add exercise/i }));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body)).suggested_prompt).toBeNull();
  });
});

// --- opportunities and scoring ---------------------------------------------

function opportunity(overrides: Partial<Opportunity> = {}): Opportunity {
  return {
    id: "op1",
    title: "Automate invoice matching",
    summary: "Finance raised it twice.",
    score: null,
    score_source: null,
    voices: 3,
    contribution_count: 4,
    economics: null,
    priority_score: null,
    importance_score: null,
    explainer: null,
    created_at: "2026-08-01T00:00:00Z",
    ...overrides,
  } as Opportunity;
}

/** Enough of an economics block for the figures row to render. */
function economics() {
  return {
    cost_today: 62_400,
    cost_after: 24_960,
    annual_saving: 37_440,
    build_cost: 60_000,
    run_cost_per_year: 12_000,
    year_one_profit: -34_560,
    ongoing_annual_profit: 25_440,
    payback_months: 28.3,
    basis: "Placeholder model.",
    source: "ai" as const,
    assumptions: {
      people_affected: 5,
      hours_each_per_week: 4,
      hourly_cost: 60,
      automation_potential: 0.6,
      build_cost: 60_000,
      run_cost_ratio: 0.2,
    },
  };
}

describe("correcting a lab while the room is in it", () => {
  it("offers an edit on an exercise that is already running", () => {
    render(
      <LabTab
        base={BASE}
        exercises={[exercise({ is_active: true })]}
        progress={[]}
        act={makeAct().act}
      />,
    );

    expect(screen.getByRole("button", { name: /edit/i })).toBeInTheDocument();
  });

  it("sends the correction to the exercise rather than creating a second one", async () => {
    const { act, calls } = makeAct();
    render(
      <LabTab base={BASE} exercises={[exercise()]} progress={[]} act={act} />,
    );

    await userEvent.click(screen.getByRole("button", { name: /edit/i }));
    // The "new exercise" aside has a Title field too — scope to the row.
    const row = screen.getByRole("listitem");
    const title = within(row).getByLabelText(/title/i);
    await userEvent.clear(title);
    await userEvent.type(title, "Summarise a real contract");
    await userEvent.click(within(row).getByRole("button", { name: /save/i }));

    await waitFor(() => expect(calls.length).toBe(1));
    const url = String(vi.mocked(fetch).mock.calls[0][0]);
    expect(url).toContain("/exercises/e1");
    expect(vi.mocked(fetch).mock.calls[0][1]?.method).toBe("PUT");
    expect(JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body)).title).toBe(
      "Summarise a real contract",
    );
  });

  it("keeps the deep link pointing at the surface, not at whatever was typed", async () => {
    const { act } = makeAct();
    render(<LabTab base={BASE} exercises={[exercise()]} progress={[]} act={act} />);

    await userEvent.click(screen.getByRole("button", { name: /edit/i }));
    await userEvent.click(screen.getByRole("button", { name: /save/i }));

    const body = JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body));
    expect(body.deep_link).toBe("https://gemini.google.com/app");
  });

  it("closes the form without sending anything when cancelled", async () => {
    const { act, calls } = makeAct();
    render(<LabTab base={BASE} exercises={[exercise()]} progress={[]} act={act} />);

    await userEvent.click(screen.getByRole("button", { name: /edit/i }));
    await userEvent.click(screen.getByRole("button", { name: /cancel/i }));

    expect(calls.length).toBe(0);
    expect(screen.getByRole("button", { name: /edit/i })).toBeInTheDocument();
  });
});

describe("the ranked backlog", () => {
  it("explains itself when empty rather than looking broken", () => {
    render(<OpportunitiesTab base={BASE} opportunities={[]} act={makeAct().act} />);

    expect(screen.getByText(/no opportunities yet/i)).toBeInTheDocument();
  });

  it("numbers the backlog in the order the server ranked it", () => {
    render(
      <OpportunitiesTab
        base={BASE}
        opportunities={[
          opportunity({ id: "a", title: "First" }),
          opportunity({ id: "b", title: "Second" }),
        ]}
        act={makeAct().act}
      />,
    );

    expect(screen.getByText("01")).toBeInTheDocument();
    expect(screen.getByText("02")).toBeInTheDocument();
  });

  it("shows both scores, because they answer different questions", () => {
    // Importance is how much it matters; priority is what to do first. One
    // number printed twice would carry nothing the voice count does not.
    render(
      <OpportunitiesTab
        base={BASE}
        opportunities={[
          opportunity({
            priority_score: 62.4,
            importance_score: 81.9,
            economics: economics(),
          }),
        ]}
        act={makeAct().act}
      />,
    );

    expect(screen.getByText("62")).toBeInTheDocument();
    expect(screen.getByText("82")).toBeInTheDocument();
  });

  it("shows the explainer the facilitator reads out", () => {
    render(
      <OpportunitiesTab
        base={BASE}
        opportunities={[opportunity({ explainer: "5 people described this." })]}
        act={makeAct().act}
      />,
    );

    expect(screen.getByText(/5 people described this/i)).toBeInTheDocument();
  });

  it("shows no score at all for something nobody costed", () => {
    // Zero would read as "we looked at this and it is worthless".
    render(<OpportunitiesTab base={BASE} opportunities={[opportunity()]} act={makeAct().act} />);

    expect(screen.queryByText("Priority")).not.toBeInTheDocument();
    expect(screen.queryByText("Importance")).not.toBeInTheDocument();
  });

  it("says unscored rather than showing a zero", () => {
    // A zero is a score. "Nothing has been scored" is not the same claim.
    render(<OpportunitiesTab base={BASE} opportunities={[opportunity()]} act={makeAct().act} />);

    expect(screen.getByText(/unscored/i)).toBeInTheDocument();
    expect(screen.queryByText("0.0")).not.toBeInTheDocument();
  });

  it("shows where a score came from, so a ranking can be explained", () => {
    render(
      <OpportunitiesTab
        base={BASE}
        opportunities={[opportunity({ score: 4.2, score_source: "facilitator" })]}
        act={makeAct().act}
      />,
    );

    expect(screen.getByText(/4\.2 · facilitator/i)).toBeInTheDocument();
  });

  it("asks for all six dimensions when scoring", async () => {
    render(<OpportunitiesTab base={BASE} opportunities={[opportunity()]} act={makeAct().act} />);

    await userEvent.click(screen.getByRole("button", { name: /^score$/i }));

    for (const label of [
      "Business value",
      "Strategic alignment",
      "Technical feasibility",
      "Organizational readiness",
      "Risk",
      "Expected impact",
    ]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
  });

  it("submits every dimension, not only the ones that were touched", async () => {
    render(
      <OpportunitiesTab
        base={BASE}
        opportunities={[opportunity({ id: "opZ" })]}
        act={makeAct().act}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: /^score$/i }));

    await userEvent.click(screen.getByRole("button", { name: "Risk: 5" }));
    await userEvent.click(screen.getByRole("button", { name: /save score/i }));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(String(url)).toContain("/opportunities/opZ/scores");
    const body = JSON.parse(String(init?.body));
    expect(Object.keys(body.scores)).toHaveLength(6);
    expect(body.scores.risk).toBe(5);
    expect(body.scores.business_value).toBe(3); // untouched keeps the midpoint
  });

  it("adds an opportunity by hand, with no summary rather than an empty one", async () => {
    render(<OpportunitiesTab base={BASE} opportunities={[]} act={makeAct().act} />);
    await userEvent.type(screen.getByLabelText(/title/i), "  Automate quotes  ");

    await userEvent.click(screen.getByRole("button", { name: /add opportunity/i }));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body))).toEqual({
      title: "Automate quotes",
      summary: null,
    });
  });

  it("will not add one without a title", () => {
    render(<OpportunitiesTab base={BASE} opportunities={[]} act={makeAct().act} />);

    expect(screen.getByRole("button", { name: /add opportunity/i })).toBeDisabled();
  });
});
