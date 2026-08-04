/**
 * Where a participant lands when the page loads.
 *
 * Found with forty people in the room: a reload — a phone waking up, a
 * dropped connection, the facilitator reopening a closed room — sent everyone
 * back to the "before we start" screen they had answered ten minutes earlier.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SessionPage from "./page";

const envelope = (data: unknown) => ({ success: true, data, error: null });

const PARTICIPANT = {
  id: "p-42",
  workshop_id: "wk1",
  name: "Dana",
  email: "dana@harborline.com",
  joined_at: "2026-08-01T00:00:00Z",
};

function mockRoutes(routes: { match: RegExp; body: unknown; status?: number }[]) {
  vi.mocked(fetch).mockImplementation((input) => {
    const url = String(input);
    const route = routes.find((r) => r.match.test(url));
    const status = route?.status ?? (route ? 200 : 404);
    return Promise.resolve({
      ok: status < 400,
      status,
      json: () =>
        Promise.resolve(
          route?.body ?? { success: false, data: null, error: { code: "x", message: "no" } },
        ),
    } as Response);
  });
}

const HAPPY = [
  { match: /api\/v1\/me/, body: envelope(PARTICIPANT) },
  { match: /pain-points\/mine/, body: envelope([]) },
  {
    match: /session\/content-url/,
    body: envelope({ url: "http://host/v/1?token=t", ordinal: 1, has_next: false }),
  },
];

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn());
  localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("arriving at the session", () => {
  it("shows the gate to someone who has not been through it", async () => {
    mockRoutes(HAPPY);

    render(<SessionPage />);

    expect(await screen.findByText(/what takes too long where you sit/i)).toBeInTheDocument();
  });

  it("goes straight into the workshop for someone who already has", async () => {
    localStorage.setItem(`tilicho-entered-${PARTICIPANT.id}`, "1");
    mockRoutes(HAPPY);

    render(<SessionPage />);

    expect(await screen.findByRole("button", { name: /vote/i })).toBeInTheDocument();
    expect(screen.queryByText(/what takes too long where you sit/i)).not.toBeInTheDocument();
  });

  it("remembers the moment they continue, not before", async () => {
    mockRoutes(HAPPY);
    render(<SessionPage />);
    await screen.findByText(/what takes too long where you sit/i);
    expect(localStorage.getItem(`tilicho-entered-${PARTICIPANT.id}`)).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: /skip for now/i }));

    await waitFor(() =>
      expect(localStorage.getItem(`tilicho-entered-${PARTICIPANT.id}`)).toBe("1"),
    );
  });

  it("keeps one person's place off another person's seat", async () => {
    // A shared tablet passed down a row must not drop the next person straight
    // into the workshop on someone else's say-so.
    localStorage.setItem("tilicho-entered-someone-else", "1");
    mockRoutes(HAPPY);

    render(<SessionPage />);

    expect(await screen.findByText(/what takes too long where you sit/i)).toBeInTheDocument();
  });

  it("shows the closed screen when the room has been shut", async () => {
    localStorage.setItem(`tilicho-entered-${PARTICIPANT.id}`, "1");
    mockRoutes([
      { match: /api\/v1\/me/, body: envelope(PARTICIPANT) },
      { match: /pain-points\/mine/, body: envelope([]) },
      {
        match: /session\/content-url/,
        status: 409,
        body: {
          success: false,
          data: null,
          error: { code: "workshop_not_open", message: "This workshop is not open right now" },
        },
      },
    ]);

    render(<SessionPage />);

    expect(await screen.findByText(/the workshop is closed/i)).toBeInTheDocument();
  });
});
