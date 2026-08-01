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

  it("says so when nothing is open", async () => {
    mockRoutes([{ match: /session\/polls/, body: envelope([]) }]);

    render(<ParticipantPanel panel="polls" onClose={vi.fn()} />);

    expect(await screen.findByText(/no polls are open/i)).toBeInTheDocument();
  });
});

describe("asking a question", () => {
  it("confirms the question reached the facilitator", async () => {
    mockRoutes([{ match: /questions/, body: envelope({ id: "q1", status: "open" }) }]);

    render(<ParticipantPanel panel="ask" onClose={vi.fn()} />);
    await userEvent.type(screen.getByRole("textbox"), "What about data residency?");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));

    expect(await screen.findByText(/sent to the facilitator/i)).toBeInTheDocument();
  });

  it("will not send an empty question", async () => {
    mockRoutes([{ match: /questions/, body: envelope(null) }]);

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
