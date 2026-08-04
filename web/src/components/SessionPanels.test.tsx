/**
 * Participant panels.
 *
 * The rule with the most product weight here: poll counts must not be visible
 * before the facilitator reveals them. If the first answers are on screen while
 * people are still voting, the room anchors and the poll stops measuring
 * anything.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ParticipantPanel } from "./SessionPanels";

const envelope = (data: unknown) => ({ success: true, data, error: null });

function mockRoutes(routes: { match: RegExp; body: unknown; status?: number }[]) {
  vi.mocked(fetch).mockImplementation((input) => {
    const url = String(input);
    const route = routes.find((r) => r.match.test(url));
    if (!route) throw new Error(`unmocked request: ${url}`);
    const status = route.status ?? 200;
    return Promise.resolve({
      ok: status < 400,
      status,
      json: () => Promise.resolve(route.body),
    } as Response);
  });
}

const OPEN_POLL = {
  id: "p1",
  question: "Where would AI help most?",
  status: "open",
  created_at: "2026-08-01T00:00:00Z",
  options: [
    { id: "o1", label: "Finance" },
    { id: "o2", label: "Operations" },
  ],
};

const REVEALED_POLL = {
  ...OPEN_POLL,
  status: "revealed",
  options: [
    { id: "o1", label: "Finance", votes: 3 },
    { id: "o2", label: "Operations", votes: 1 },
  ],
};

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("polls", () => {
  it("shows no counts while a poll is open", async () => {
    mockRoutes([{ match: /session\/polls/, body: envelope([OPEN_POLL]) }]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);

    expect(await screen.findByText("Where would AI help most?")).toBeInTheDocument();
    // Percentages are the only place counts surface for a participant.
    expect(screen.queryByText(/%/)).not.toBeInTheDocument();
    expect(screen.getByText(/tap an option to vote/i)).toBeInTheDocument();
  });

  it("shows results once revealed", async () => {
    mockRoutes([{ match: /session\/polls/, body: envelope([REVEALED_POLL]) }]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);

    expect(await screen.findByText("75%")).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
  });

  it("cannot vote after reveal", async () => {
    mockRoutes([{ match: /session\/polls/, body: envelope([REVEALED_POLL]) }]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);

    const option = await screen.findByRole("button", { name: /Finance/ });
    expect(option).toBeDisabled();
  });

  it("records a vote and confirms which option was chosen", async () => {
    mockRoutes([
      { match: /session\/polls/, body: envelope([OPEN_POLL]) },
      { match: /polls\/p1\/vote/, body: envelope({ poll_id: "p1", option_id: "o2" }) },
    ]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: /Operations/ }));

    expect(await screen.findByText(/you chose operations/i)).toBeInTheDocument();
  });

  it("keeps the counts hidden even if the server sends them while voting is open", async () => {
    // Defence in depth: the API withholds votes until reveal, but a participant
    // must not be one API slip away from seeing the room's answers mid-vote.
    mockRoutes([
      {
        match: /session\/polls/,
        body: envelope([
          {
            ...OPEN_POLL,
            options: [
              { id: "o1", label: "Finance", votes: 3 },
              { id: "o2", label: "Operations", votes: 1 },
            ],
          },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);

    expect(await screen.findByText("Where would AI help most?")).toBeInTheDocument();
    expect(screen.queryByText(/%/)).not.toBeInTheDocument();
    expect(screen.queryByText("3")).not.toBeInTheDocument();
  });

  it("shows every open poll, not only the first", async () => {
    mockRoutes([
      {
        match: /session\/polls/,
        body: envelope([OPEN_POLL, { ...OPEN_POLL, id: "p2", question: "And after that?" }]),
      },
    ]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);

    expect(await screen.findByText("Where would AI help most?")).toBeInTheDocument();
    expect(screen.getByText("And after that?")).toBeInTheDocument();
  });

  it("changing your mind moves the confirmation to the new option", async () => {
    mockRoutes([
      { match: /session\/polls/, body: envelope([OPEN_POLL]) },
      { match: /polls\/p1\/vote/, body: envelope({ poll_id: "p1" }) },
    ]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: /Operations/ }));
    await screen.findByText(/you chose operations/i);

    await userEvent.click(screen.getByRole("button", { name: /Finance/ }));

    expect(await screen.findByText(/you chose finance/i)).toBeInTheDocument();
  });

  it("says so when the vote did not land, rather than claiming it did", async () => {
    mockRoutes([
      { match: /session\/polls/, body: envelope([OPEN_POLL]) },
      {
        match: /polls\/p1\/vote/,
        status: 409,
        body: { success: false, data: null, error: { code: "poll_closed", message: "Voting closed" } },
      },
    ]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: /Operations/ }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/voting closed/i);
    expect(screen.queryByText(/you chose/i)).not.toBeInTheDocument();
  });

  it("surfaces a failure to load rather than pretending nothing is open", async () => {
    mockRoutes([
      {
        match: /session\/polls/,
        status: 409,
        body: {
          success: false,
          data: null,
          error: { code: "workshop_not_open", message: "This workshop is not open right now" },
        },
      },
    ]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);

    expect(await screen.findByRole("alert")).toHaveTextContent(/not open right now/i);
    expect(screen.queryByText(/no polls are open/i)).not.toBeInTheDocument();
  });

  it("says so when nothing is open", async () => {
    mockRoutes([{ match: /session\/polls/, body: envelope([]) }]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);

    expect(await screen.findByText(/no polls are open/i)).toBeInTheDocument();
  });
});

const ASKED = [
  { id: "q1", text: "What about data residency?", status: "open", created_at: "2026-08-01T10:00:00Z" },
  { id: "q2", text: "Does it work offline?", status: "answered", created_at: "2026-08-01T10:01:00Z" },
];

/** The list is a GET on /session/questions; asking is a POST on /questions. */
function mockAsk(asked: unknown = ASKED, post: { body: unknown; status?: number } = { body: envelope({ id: "q3", status: "open" }) }) {
  mockRoutes([
    { match: /session\/questions/, body: envelope(asked) },
    { match: /questions/, body: post.body, status: post.status },
  ]);
}

describe("asking a question", () => {
  it("shows what the room has already asked", async () => {
    mockAsk();

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);

    expect(await screen.findByText("What about data residency?")).toBeInTheDocument();
    expect(screen.getByText("Does it work offline?")).toBeInTheDocument();
  });

  it("keeps them in the order they were asked", async () => {
    mockAsk();

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);

    await screen.findByText("What about data residency?");
    const items = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(items[0]).toContain("What about data residency?");
    expect(items[1]).toContain("Does it work offline?");
  });

  it("marks the ones already answered", async () => {
    mockAsk();

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);

    expect(await screen.findByText(/answered/i)).toBeInTheDocument();
  });

  it("says so when nobody has asked anything yet", async () => {
    mockAsk([]);

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);

    expect(await screen.findByText(/no questions yet/i)).toBeInTheDocument();
  });

  it("confirms the question reached the room", async () => {
    mockAsk();

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);
    await userEvent.type(screen.getByRole("textbox"), "What about data residency?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));

    expect(await screen.findByText("Asked")).toBeInTheDocument();
  });

  it("stays open so the asker watches their question land", async () => {
    // It used to close itself after 900ms, because there was nothing to look
    // at. Now the queue is on screen and closing would hide the answer.
    mockAsk();
    const onClose = vi.fn();

    render(<ParticipantPanel panel="ask" onClose={onClose} />);
    await userEvent.type(screen.getByRole("textbox"), "Anything?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));
    await screen.findByText("Asked");

    expect(onClose).not.toHaveBeenCalled();
  });

  it("trims the question before it is sent", async () => {
    mockAsk();

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);
    await userEvent.type(screen.getByRole("textbox"), "   Data residency?   ");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));

    await waitFor(() => expect(fetch).toHaveBeenCalled());
    const call = vi
      .mocked(fetch)
      .mock.calls.find((c) => /questions/.test(String(c[0])) && c[1]?.method === "POST")!;
    expect(JSON.parse(String(call[1]?.body))).toEqual({ text: "Data residency?" });
  });

  it("stays disabled for whitespace alone", async () => {
    mockAsk();

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);
    await userEvent.type(screen.getByRole("textbox"), "    ");

    expect(screen.getByRole("button", { name: /send/i })).toBeDisabled();
  });

  it("says so when it did not send, and keeps what was typed", async () => {
    mockAsk(ASKED, {
      status: 500,
      body: { success: false, data: null, error: { code: "oops", message: "Could not send" } },
    });

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);
    await userEvent.type(screen.getByRole("textbox"), "What about data residency?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not send/i);
    expect(screen.getByRole("textbox")).toHaveValue("What about data residency?");
  });

  it("will not send an empty question", async () => {
    mockAsk();

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);

    expect(screen.getByRole("button", { name: /send/i })).toBeDisabled();
  });
});

describe("the AI lab", () => {
  it("links out to Google rather than proxying anything", async () => {
    mockRoutes([
      {
        match: /session\/exercises/,
        body: envelope([
          {
            id: "e1",
            title: "Build a summariser",
            instructions: "Paste a transcript.",
            surface: "gemini",
            deep_link: "https://gemini.google.com/app",
            suggested_prompt: "Summarise the decisions.",
            is_active: true,
          },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="lab" onClose={vi.fn()} />);

    const link = await screen.findByRole("link", { name: /open gemini/i });
    expect(link).toHaveAttribute("href", "https://gemini.google.com/app");
    // New tab, and no referrer or opener handed to Google's page.
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
  });


  it("shows the suggested prompt when the facilitator wrote one", async () => {
    mockRoutes([
      {
        match: /session\/exercises/,
        body: envelope([
          {
            id: "e1",
            title: "Summarise a meeting",
            instructions: "Paste a transcript.",
            surface: "gemini",
            deep_link: "https://gemini.google.com/app",
            suggested_prompt: "List the decisions and their owners.",
            is_active: true,
            created_at: "2026-08-01T00:00:00Z",
          },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="lab" onClose={vi.fn()} />);

    expect(await screen.findByText(/list the decisions and their owners/i)).toBeInTheDocument();
  });

  it("names the surface on the button, so nobody opens the wrong product", async () => {
    mockRoutes([
      {
        match: /session\/exercises/,
        body: envelope([
          {
            id: "e1",
            title: "Ground a claim",
            instructions: "Upload the report.",
            surface: "notebooklm",
            deep_link: "https://notebooklm.google.com/",
            suggested_prompt: null,
            is_active: true,
            created_at: "2026-08-01T00:00:00Z",
          },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="lab" onClose={vi.fn()} />);

    const link = await screen.findByRole("link", { name: /open notebooklm/i });
    expect(link).toHaveAttribute("href", "https://notebooklm.google.com/");
  });

  it("opens Google in a new tab, and without leaking the referrer", async () => {
    mockRoutes([
      {
        match: /session\/exercises/,
        body: envelope([
          {
            id: "e1",
            title: "Summarise",
            instructions: "Paste.",
            surface: "gemini",
            deep_link: "https://gemini.google.com/app",
            suggested_prompt: null,
            is_active: true,
            created_at: "2026-08-01T00:00:00Z",
          },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="lab" onClose={vi.fn()} />);

    const link = await screen.findByRole("link", { name: /open gemini/i });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toMatch(/noreferrer/);
  });

  it("will not save a reflection missing what you tried or noticed", async () => {
    mockRoutes([
      {
        match: /session\/exercises/,
        body: envelope([
          {
            id: "e1",
            title: "Summarise",
            instructions: "Paste.",
            surface: "gemini",
            deep_link: "https://gemini.google.com/app",
            suggested_prompt: null,
            is_active: true,
            created_at: "2026-08-01T00:00:00Z",
          },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="lab" onClose={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: /record what you found/i }));
    await userEvent.type(screen.getByLabelText(/what you tried/i), "Pasted a transcript");

    expect(screen.getByRole("button", { name: /save/i })).toBeDisabled();
  });

  it("sends the reflection trimmed, with the optional field omitted", async () => {
    mockRoutes([
      {
        match: /session\/exercises\/e1\/reflection/,
        body: envelope({ id: "r1" }),
      },
      {
        match: /session\/exercises/,
        body: envelope([
          {
            id: "e1",
            title: "Summarise",
            instructions: "Paste.",
            surface: "gemini",
            deep_link: "https://gemini.google.com/app",
            suggested_prompt: null,
            is_active: true,
            created_at: "2026-08-01T00:00:00Z",
          },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="lab" onClose={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: /record what you found/i }));
    await userEvent.type(screen.getByLabelText(/what you tried/i), "  Pasted a transcript  ");
    await userEvent.type(screen.getByLabelText(/what you noticed/i), "  Missed the dates  ");
    await userEvent.click(screen.getByRole("button", { name: /save/i }));

    await waitFor(() =>
      expect(
        vi.mocked(fetch).mock.calls.some((c) => /reflection/.test(String(c[0]))),
      ).toBe(true),
    );
    const call = vi.mocked(fetch).mock.calls.find((c) => /reflection/.test(String(c[0])))!;
    expect(JSON.parse(String(call[1]?.body))).toEqual({
      what_i_tried: "Pasted a transcript",
      what_i_noticed: "Missed the dates",
      where_it_applies: null,
    });
  });


  it("says so when no exercise is running", async () => {
    mockRoutes([{ match: /session\/exercises/, body: envelope([]) }]);

    render(<ParticipantPanel panel="lab" onClose={vi.fn()} />);

    expect(await screen.findByText(/no exercise is running/i)).toBeInTheDocument();
  });
});

describe("scoring", () => {
  const OPPORTUNITY = { id: "op1", title: "Automate quoting", summary: "Four days." };

  it("asks for all six dimensions", async () => {
    mockRoutes([{ match: /session\/opportunities/, body: envelope([OPPORTUNITY]) }]);

    render(<ParticipantPanel panel="score" onClose={vi.fn()} />);

    expect(await screen.findByText("Automate quoting")).toBeInTheDocument();
    for (const dimension of [
      "Business value",
      "Strategic alignment",
      "Technical feasibility",
      "Organizational readiness",
      "Risk",
      "Expected impact",
    ]) {
      expect(screen.getByText(dimension)).toBeInTheDocument();
    }
  });

  it("moves on after submitting and finishes the list", async () => {
    mockRoutes([
      { match: /session\/opportunities$/, body: envelope([OPPORTUNITY]) },
      { match: /opportunities\/op1\/scores/, body: envelope({ opportunity_id: "op1" }) },
    ]);

    render(<ParticipantPanel panel="score" onClose={vi.fn()} />);
    await userEvent.click(await screen.findByRole("button", { name: /finish/i }));

    expect(await screen.findByText(/that's all of them/i)).toBeInTheDocument();
  });


  it("counts the way through the list, so the end is in sight", async () => {
    mockRoutes([
      {
        match: /session\/opportunities/,
        body: envelope([
          { id: "op1", title: "First", summary: null, score: null, score_source: null,
            created_at: "2026-08-01T00:00:00Z" },
          { id: "op2", title: "Second", summary: null, score: null, score_source: null,
            created_at: "2026-08-01T00:00:00Z" },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="score" onClose={vi.fn()} />);

    expect(await screen.findByText("1 of 2")).toBeInTheDocument();
  });

  it("submits all six dimensions even when only one was touched", async () => {
    mockRoutes([
      { match: /opportunities\/op1\/scores/, body: envelope({ ok: true }) },
      {
        match: /session\/opportunities/,
        body: envelope([
          { id: "op1", title: "Automate invoice matching", summary: null, score: null,
            score_source: null, created_at: "2026-08-01T00:00:00Z" },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="score" onClose={vi.fn()} />);
    await screen.findByText("Automate invoice matching");
    await userEvent.click(screen.getByRole("button", { name: "Risk: 5" }));
    await userEvent.click(screen.getByRole("button", { name: /finish|next opportunity/i }));

    await waitFor(() =>
      expect(vi.mocked(fetch).mock.calls.some((c) => /scores/.test(String(c[0])))).toBe(true),
    );
    const call = vi.mocked(fetch).mock.calls.find((c) => /scores/.test(String(c[0])))!;
    const body = JSON.parse(String(call[1]?.body));
    expect(Object.keys(body.scores)).toHaveLength(6);
    expect(body.scores.risk).toBe(5);
    expect(body.scores.business_value).toBe(3);
  });

  it("says so when the scores did not save, and stays on the same one", async () => {
    mockRoutes([
      {
        match: /opportunities\/op1\/scores/,
        status: 500,
        body: { success: false, data: null, error: { code: "x", message: "Could not save" } },
      },
      {
        match: /session\/opportunities/,
        body: envelope([
          { id: "op1", title: "Automate invoice matching", summary: null, score: null,
            score_source: null, created_at: "2026-08-01T00:00:00Z" },
        ]),
      },
    ]);

    render(<ParticipantPanel panel="score" onClose={vi.fn()} />);
    await screen.findByText("Automate invoice matching");
    await userEvent.click(screen.getByRole("button", { name: /finish|next opportunity/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not save/i);
    expect(screen.getByText("Automate invoice matching")).toBeInTheDocument();
  });


  it("says so when there is nothing to score", async () => {
    mockRoutes([{ match: /session\/opportunities/, body: envelope([]) }]);

    render(<ParticipantPanel panel="score" onClose={vi.fn()} />);

    expect(await screen.findByText(/nothing to score yet/i)).toBeInTheDocument();
  });
});

describe("the panel shell", () => {
  it("closes on Escape", async () => {
    const onClose = vi.fn();
    mockRoutes([{ match: /session\/polls/, body: envelope([]) }]);

    render(<ParticipantPanel panel="polls" onClose={onClose} />);
    await userEvent.keyboard("{Escape}");

    await waitFor(() => expect(onClose).toHaveBeenCalled());
  });
});

describe("the room keeps up without anyone refreshing", () => {
  // The panels used to load once, when opened, and never again. A question
  // asked while someone had the Ask panel open never appeared for them; a
  // question the facilitator answered stayed marked open on every phone in
  // the room. The server was publishing all of it — nothing was listening.
  const LATER = [
    ...ASKED,
    { id: "q3", text: "Who owns invoice matching?", status: "open", created_at: "2026-08-01T10:02:00Z" },
  ];

  function twoLoads(first: unknown, second: unknown) {
    let call = 0;
    vi.mocked(fetch).mockImplementation((input) => {
      const url = String(input);
      const isList = /session\/questions/.test(url);
      const data = isList ? (call++ === 0 ? first : second) : { id: "q9", status: "open" };
      return Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(envelope(data)),
      } as Response);
    });
  }

  it("re-reads the questions when the room changes", async () => {
    twoLoads(ASKED, LATER);
    const { rerender } = render(
      <ParticipantPanel panel="ask" onClose={vi.fn()} revision={0} />,
    );
    await screen.findByText("What about data residency?");

    // A new event arrived on the participant stream.
    rerender(<ParticipantPanel panel="ask" onClose={vi.fn()} revision={1} />);

    expect(await screen.findByText("Who owns invoice matching?")).toBeInTheDocument();
  });

  it("does not re-read when nothing has happened", async () => {
    twoLoads(ASKED, LATER);
    const { rerender } = render(
      <ParticipantPanel panel="ask" onClose={vi.fn()} revision={3} />,
    );
    await screen.findByText("What about data residency?");
    const before = vi.mocked(fetch).mock.calls.length;

    rerender(<ParticipantPanel panel="ask" onClose={vi.fn()} revision={3} />);

    expect(vi.mocked(fetch).mock.calls.length).toBe(before);
  });

  it("re-reads the polls when one is released", async () => {
    let call = 0;
    vi.mocked(fetch).mockImplementation(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(envelope(call++ === 0 ? [] : [OPEN_POLL])),
      } as Response),
    );
    const { rerender } = render(
      <ParticipantPanel panel="polls" onClose={vi.fn()} revision={0} />,
    );
    await screen.findByText(/no polls are open/i);

    rerender(<ParticipantPanel panel="polls" onClose={vi.fn()} revision={1} />);

    expect(await screen.findByText("Where would AI help most?")).toBeInTheDocument();
  });

  it("re-reads the lab when the organizer corrects it", async () => {
    let call = 0;
    const before = [{ id: "x1", title: "Old title", instructions: "i", surface: "gemini", deep_link: "https://gemini.google.com/app", suggested_prompt: null, is_active: true }];
    const after = [{ ...before[0], title: "Corrected title" }];
    vi.mocked(fetch).mockImplementation(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        json: () => Promise.resolve(envelope(call++ === 0 ? before : after)),
      } as Response),
    );
    const { rerender } = render(
      <ParticipantPanel panel="lab" onClose={vi.fn()} revision={0} />,
    );
    await screen.findByText("Old title");

    rerender(<ParticipantPanel panel="lab" onClose={vi.fn()} revision={1} />);

    expect(await screen.findByText("Corrected title")).toBeInTheDocument();
  });
});
