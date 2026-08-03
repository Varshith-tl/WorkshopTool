/**
 * The rail beside the document while presenting.
 *
 * Same actions as the run console, different job. The thing worth testing is
 * what is different: a poll written here launches in the same press, and open
 * questions never sit below answered ones.
 */

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RailLab, RailPolls, RailQuestions } from "./PresenterRail";
import type { Exercise, Poll, Question } from "@/lib/api";

const BASE = "/api/v1/workspaces/ws1/workshops/wk1";

function makeAct() {
  return async (fn: () => Promise<unknown>) => fn();
}

function respond(bodies: unknown[]) {
  let call = 0;
  vi.mocked(fetch).mockImplementation(() => {
    const data = bodies[Math.min(call, bodies.length - 1)];
    call += 1;
    return Promise.resolve({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ success: true, data, error: null }),
    } as Response);
  });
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

function exercise(overrides: Partial<Exercise> = {}): Exercise {
  return {
    id: "e1",
    title: "Summarise a meeting",
    instructions: "Paste a transcript.",
    surface: "gemini",
    deep_link: "https://gemini.google.com/app",
    suggested_prompt: null,
    is_active: false,
    created_at: "2026-08-01T00:00:00Z",
    ...overrides,
  } as Exercise;
}

beforeEach(() => vi.stubGlobal("fetch", vi.fn()));
afterEach(() => vi.unstubAllGlobals());

describe("questions on the rail", () => {
  it("says so when nothing has been asked", () => {
    render(<RailQuestions base={BASE} questions={[]} act={makeAct()} />);

    expect(screen.getByText(/nothing asked yet/i)).toBeInTheDocument();
  });

  it("puts what still needs answering above what does not", () => {
    render(
      <RailQuestions
        base={BASE}
        questions={[
          question({ id: "old", text: "Already handled", status: "answered" }),
          question({ id: "new", text: "Still waiting" }),
        ]}
        act={makeAct()}
      />,
    );

    // The open one is in the main list; the handled one is folded away.
    expect(screen.getByText("Still waiting")).toBeInTheDocument();
    expect(screen.getByText(/1 dealt with/i)).toBeInTheDocument();
  });

  it("marks one answered without leaving the rail", async () => {
    respond([{ id: "q1", status: "answered" }]);
    render(<RailQuestions base={BASE} questions={[question()]} act={makeAct()} />);

    await userEvent.click(screen.getByRole("button", { name: /answered/i }));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(String(url)).toContain("/questions/q1/status");
    expect(JSON.parse(String(init?.body))).toEqual({ status: "answered" });
  });
});

describe("polls on the rail", () => {
  it("shows the counts while the poll is open, so the room can be read", () => {
    render(
      <RailPolls
        base={BASE}
        polls={[
          poll({
            status: "open",
            options: [
              { id: "o1", label: "Finance", votes: 7 },
              { id: "o2", label: "Operations", votes: 3 },
            ],
          }),
        ]}
        act={makeAct()}
      />,
    );

    expect(screen.getByText("7 · 70%")).toBeInTheDocument();
    expect(screen.getByText("3 · 30%")).toBeInTheDocument();
  });

  it("offers the one control that state deserves", () => {
    const { rerender } = render(
      <RailPolls base={BASE} polls={[poll()]} act={makeAct()} />,
    );
    expect(screen.getByRole("button", { name: /^launch$/i })).toBeInTheDocument();

    rerender(<RailPolls base={BASE} polls={[poll({ status: "open" })]} act={makeAct()} />);
    expect(screen.getByRole("button", { name: /^reveal$/i })).toBeInTheDocument();

    rerender(<RailPolls base={BASE} polls={[poll({ status: "revealed" })]} act={makeAct()} />);
    expect(screen.queryByRole("button", { name: /^launch$|^reveal$/i })).not.toBeInTheDocument();
  });

  it("creates and launches in one press", async () => {
    // The difference from the console. Nobody writes a poll mid-session and
    // then leaves it sitting in draft.
    respond([{ id: "new-poll", options: [] }, {}]);
    render(<RailPolls base={BASE} polls={[]} act={makeAct()} />);
    await userEvent.type(screen.getByLabelText(/poll question/i), "Ready to move on?");
    await userEvent.type(screen.getByLabelText(/poll options/i), "Yes\nFive more minutes");

    await userEvent.click(screen.getByRole("button", { name: /create and launch/i }));

    await waitFor(() => expect(vi.mocked(fetch).mock.calls).toHaveLength(2));
    expect(String(vi.mocked(fetch).mock.calls[0][0])).toContain("/polls");
    expect(String(vi.mocked(fetch).mock.calls[1][0])).toContain("/polls/new-poll/launch");
  });

  it("will not launch a poll with one option", async () => {
    render(<RailPolls base={BASE} polls={[]} act={makeAct()} />);

    await userEvent.type(screen.getByLabelText(/poll question/i), "Ready?");
    await userEvent.type(screen.getByLabelText(/poll options/i), "Only one");

    expect(screen.getByRole("button", { name: /create and launch/i })).toBeDisabled();
  });

  it("clears the form so the next question starts empty", async () => {
    respond([{ id: "new-poll", options: [] }, {}]);
    render(<RailPolls base={BASE} polls={[]} act={makeAct()} />);
    await userEvent.type(screen.getByLabelText(/poll question/i), "Ready?");
    await userEvent.type(screen.getByLabelText(/poll options/i), "Yes\nNo");

    await userEvent.click(screen.getByRole("button", { name: /create and launch/i }));

    await waitFor(() => expect(screen.getByLabelText(/poll question/i)).toHaveValue(""));
  });
});

describe("the lab on the rail", () => {
  it("starts and stops the exercise the button belongs to", async () => {
    respond([{}]);
    render(
      <RailLab base={BASE} exercises={[exercise({ id: "eA" })]} act={makeAct()} />,
    );

    await userEvent.click(screen.getByRole("button", { name: /^start$/i }));

    expect(String(vi.mocked(fetch).mock.calls[0][0])).toContain("/exercises/eA/activate");
  });

  it("shows a running exercise as running", () => {
    render(
      <RailLab base={BASE} exercises={[exercise({ is_active: true })]} act={makeAct()} />,
    );

    expect(screen.getByRole("button", { name: /live · stop/i })).toBeInTheDocument();
  });

  it("creates and starts in one press, with the surface's own link", async () => {
    respond([{ id: "new-ex" }, {}]);
    render(<RailLab base={BASE} exercises={[]} act={makeAct()} />);
    await userEvent.type(screen.getByLabelText(/exercise title/i), "Ground a claim");
    await userEvent.type(screen.getByLabelText(/exercise instructions/i), "Upload the report.");
    await userEvent.click(screen.getByRole("button", { name: /notebooklm/i }));

    await userEvent.click(screen.getByRole("button", { name: /create and start/i }));

    await waitFor(() => expect(vi.mocked(fetch).mock.calls).toHaveLength(2));
    const body = JSON.parse(String(vi.mocked(fetch).mock.calls[0][1]?.body));
    expect(body.surface).toBe("notebooklm");
    expect(body.deep_link).toBe("https://notebooklm.google.com/");
    expect(String(vi.mocked(fetch).mock.calls[1][0])).toContain("/exercises/new-ex/activate");
  });

  it("will not start one without both fields", async () => {
    render(<RailLab base={BASE} exercises={[]} act={makeAct()} />);

    await userEvent.type(screen.getByLabelText(/exercise title/i), "Ground a claim");

    expect(screen.getByRole("button", { name: /create and start/i })).toBeDisabled();
  });

  it("says so when it could not start, rather than clearing the form", async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      status: 500,
      json: () =>
        Promise.resolve({ success: false, data: null, error: { code: "x", message: "no" } }),
    } as Response);
    render(<RailLab base={BASE} exercises={[]} act={makeAct()} />);
    await userEvent.type(screen.getByLabelText(/exercise title/i), "Ground a claim");
    await userEvent.type(screen.getByLabelText(/exercise instructions/i), "Upload it.");

    await userEvent.click(screen.getByRole("button", { name: /create and start/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not start/i);
    expect(screen.getByLabelText(/exercise title/i)).toHaveValue("Ground a claim");
  });
});

describe("the rail does not leak one poll's controls into another", () => {
  it("launches the poll its own row belongs to", async () => {
    respond([{}]);
    render(
      <RailPolls
        base={BASE}
        polls={[poll({ id: "pA" }), poll({ id: "pB", question: "Second?" })]}
        act={makeAct()}
      />,
    );

    const second = screen.getByText("Second?").closest("li")!;
    await userEvent.click(within(second).getByRole("button", { name: /^launch$/i }));

    expect(String(vi.mocked(fetch).mock.calls[0][0])).toContain("/polls/pB/launch");
  });
});
