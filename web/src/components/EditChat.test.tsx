/**
 * The chat edit loop is asynchronous by design: the request is accepted, a job
 * runs the agent, and the UI has to hold its nerve until the job settles. These
 * cover the three outcomes that matter — applied, refused, and rejected input —
 * because a silent failure here looks to the organizer like the product ignoring
 * them.
 */

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EditChat } from "./EditChat";

const BASE = "/api/v1/workspaces/w/workshops/k";

type Route = { match: RegExp; body: unknown; status?: number };

function mockRoutes(routes: Route[]) {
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

const envelope = (data: unknown) => ({ success: true, data, error: null });

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("EditChat", () => {
  it("is disabled until a version exists to edit", async () => {
    mockRoutes([{ match: /edit-turns/, body: envelope([]) }]);

    render(<EditChat base={BASE} versionId={null} onNewVersion={vi.fn()} />);

    expect(await screen.findByPlaceholderText("Create a version first")).toBeDisabled();
  });

  it("applies a successful edit and hands back the new version", async () => {
    const onNewVersion = vi.fn();
    mockRoutes([
      { match: /edit-turns/, body: envelope([]) },
      { match: /\/edit$/, body: envelope({ job_id: "job-1" }), status: 202 },
      {
        match: /\/jobs\/job-1/,
        body: envelope({
          id: "job-1",
          kind: "edit",
          status: "succeeded",
          attempts: 1,
          result: { version_id: "v2" },
          error: null,
        }),
      },
    ]);

    render(<EditChat base={BASE} versionId="v1" onNewVersion={onNewVersion} />);
    await userEvent.type(
      await screen.findByPlaceholderText("What should change?"),
      "Shorten the headline",
    );
    await userEvent.click(screen.getByRole("button", { name: /send/i }));

    await waitFor(() => expect(onNewVersion).toHaveBeenCalledWith("v2"));
  });

  it("shows why an edit was refused instead of failing silently", async () => {
    mockRoutes([
      { match: /edit-turns/, body: envelope([]) },
      { match: /\/edit$/, body: envelope({ job_id: "job-2" }), status: 202 },
      {
        match: /\/jobs\/job-2/,
        body: envelope({
          id: "job-2",
          kind: "edit",
          status: "failed",
          attempts: 1,
          result: null,
          error: "Document loads an external script.",
        }),
      },
    ]);

    render(<EditChat base={BASE} versionId="v1" onNewVersion={vi.fn()} />);
    await userEvent.type(await screen.findByPlaceholderText("What should change?"), "Break it");
    await userEvent.click(screen.getByRole("button", { name: /send/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("external script");
  });

  it("will not send a blank instruction", async () => {
    mockRoutes([{ match: /edit-turns/, body: envelope([]) }]);

    render(<EditChat base={BASE} versionId="v1" onNewVersion={vi.fn()} />);
    await userEvent.type(await screen.findByPlaceholderText("What should change?"), "   ");

    expect(screen.getByRole("button", { name: /send/i })).toBeDisabled();
  });

  it("marks a turn that produced no version as not applied", async () => {
    mockRoutes([
      {
        match: /edit-turns/,
        body: envelope([
          {
            id: "t1",
            version_id: "v1",
            resulting_version_id: null,
            job_id: "job-x",
            instruction: "Do the impossible",
            created_at: "2026-08-01T00:00:00Z",
          },
        ]),
      },
    ]);

    render(<EditChat base={BASE} versionId="v1" onNewVersion={vi.fn()} />);

    expect(await screen.findByText("Do the impossible")).toBeInTheDocument();
    expect(screen.getByText("not applied")).toBeInTheDocument();
  });

  it("shows an applied turn as applied", async () => {
    mockRoutes([
      {
        match: /edit-turns/,
        body: envelope([
          {
            id: "t1",
            version_id: "v1",
            resulting_version_id: "v2",
            job_id: "job-x",
            instruction: "Shorten the headline",
            created_at: "2026-08-01T00:00:00Z",
          },
        ]),
      },
    ]);

    render(<EditChat base={BASE} versionId="v1" onNewVersion={vi.fn()} />);

    expect(await screen.findByText("applied")).toBeInTheDocument();
  });
});
